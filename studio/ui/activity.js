"use strict";
// What works now and what waits for the person, on every page: a button at the top while something works, a line below it when a decision is needed, and a list with both.
// Only facts: what runs, since when, and a count where there is one. No percentage without a total, no model is asked, and an old result is never shown as a new one.
const clockOf = s => { s = Math.max(0, Math.floor(s)); const m = Math.floor(s / 60), two = n => String(n).padStart(2, "0"); return m >= 60 ? `${Math.floor(m / 60)}:${two(m % 60)}:${two(s % 60)}` : `${m}:${two(s % 60)}`; };
const timeOf = t => new Date(t).toLocaleTimeString("pt-BR");
const TEAM_DOES = { plan: "planejando", build: "escrevendo", review: "revisando", check: "validando", tests: "rodando os testes", compile: "compilando" };
const TEAM_ASKS = { asks: "o agente fez uma pergunta", permission: "você decide se os testes que o agente escreveu podem rodar", evidence: "falta algo que só você pode conferir ou liberar", consent: "falta a sua permissão para enviar o projeto", plan_ready: "o plano espera a sua decisão", ready: "o resultado espera a sua decisão", interrupted: "foi interrompida" };
const Act = (() => {
  const own = new Map(), hidden = new Set(); let n = 0, rows = [], past = [], list = null, asking = false;
  const title = id => { const p = project(id); return p ? p.title : ""; }, quoted = t => t ? ` “${t.length > 60 ? t.slice(0, 59) + "…" : t}”` : "";
  const open = (r, page) => { if (r.project && project(r.project)) S.current = r.project; App.go(page); };
  // One row as the person reads it: [title, what it does, where it is opened].
  function words(r) {
    const quiet = r.state === "working" && r.retry ? ", tentando falar de novo com o serviço" : r.state === "working" && r.quiet >= 60 ? `, sem novidade há ${clockOf(r.quiet)}` : "", who = r.provider ? PROVIDERS[r.provider] + " " : "";
    if (r.kind === "own") return [r.label, r.step || "em andamento", null];
    if (r.kind === "job") return [(TYPES[r.type] || [r.type])[0], r.queued ? "na fila, esperando um worker" : "em execução", () => openJob(r.project, r.id)];
    if (r.kind === "worker") return ["Worker de " + title(r.project), `não iniciou. ${plural(r.count, "tarefa espera", "tarefas esperam")} na fila, e nada foi perdido`, () => open(r, "workers")];
    if (r.kind === "team") return ["Equipe" + quoted(r.title), r.state === "waits" ? TEAM_ASKS[r.reason] || "parou e espera você" : who + (TEAM_DOES[r.what] || "trabalhando") + `, rodada ${r.round}` + quiet, () => { App.team = r.id; open(r, "develop"); }];
    if (r.kind === "chat") return ["Conversa" + quoted(r.title), r.state === "waits" ? "o agente pediu uma permissão" : who + "respondendo" + quiet, () => { if (project(r.project)) S.current = r.project; openTeamChat(r.id, r.project); }];
    if (r.kind === "work") return ["Trabalho" + quoted(r.title), r.what === "carry" ? r.jobs ? `esperando ${plural(r.jobs, "tarefa", "tarefas")} do plano` : "executando o plano" : (WORK_STEP[r.what] || "trabalhando").toLowerCase(), () => open(r, "mods")];
    if (r.kind === "textures") return ["Pasta de texturas", r.what === "names" ? "procurando texturas" : "lendo as texturas", () => open(r, "textures")];
    if (r.kind === "index") return ["Índice do jogo", "lendo os arquivos", () => open(r, "mods")];
    if (r.kind === "drive") return ["Google Drive", { connect: "conectando", send: "enviando", fetch: "baixando" }[r.what] || "trabalhando", () => open(r, "storage")];
    if (r.kind === "backup") return ["Backup", { plan: "olhando o que mudou", save: r.by === "engine" ? "guardando o projeto sozinho" : "guardando o projeto", check: "conferindo uma versão", restore: "restaurando um projeto" }[r.what] || "trabalhando", () => open(r, "storage")];
    if (r.kind === "download") return ["Mod" + quoted(r.title), "baixando", () => open(r, "mods")];
    if (r.kind === "capture") return ["Tempos de quadro de " + (r.title || "um programa"), r.state === "stopping" ? "terminando" : r.what === "wait" ? "esperando para começar" : r.what === "read" ? "lendo a gravação" : "gravando", () => open(r, "graphics")];
    if (r.kind === "login") return [`Login do ${PROVIDERS[r.provider]}`, "espera você terminar no navegador", () => App.go("accounts")];
    if (r.kind === "setup") return ["Ferramentas deste computador", "instalando", () => App.go("settings")];
    return [r.title || r.kind, "em andamento", null];
  }
  const count = r => r.total ? r.unit === "bytes" ? `${bytes(r.done || 0)} de ${bytes(r.total)}` : r.unit === "seconds" ? `${num(r.done || 0)} de ${num(r.total)} s` : `${num(r.done || 0)} de ${num(r.total)}` : r.done ? r.unit === "bytes" ? bytes(r.done) : num(r.done) : "";
  const keyOf = r => [r.kind, r.project, r.id, r.reason, r.kind === "team" ? r.round : ""].join("|");
  function all() {
    const jobs = (S.jobs && S.jobs.jobs || []), out = rows.slice(), stuck = {};
    for (const j of jobs) if (["running", "cancelling"].includes(j.state)) out.push({ kind: "job", state: "working", id: j.job_id, project: j.project, type: j.type, done: j.progress && j.progress.done, total: j.progress && j.progress.total, since: j.started || null });
      else if (j.state === "queued" && j.worker_failed) (stuck[j.project] = stuck[j.project] || { kind: "worker", state: "waits", id: j.project, project: j.project, reason: j.worker_failed, count: 0 }).count++;
      else if (j.state === "queued" && !j.worker_running && j.mode !== "cloud") out.push({ kind: "job", state: "idle", queued: true, id: j.job_id, project: j.project, type: j.type });
    for (const [id, o] of own) out.push({ kind: "own", state: "working", id, label: o.label, step: o.step, since: o.since / 1000 });
    return [...Object.values(stuck), ...out];
  }
  const running = r => r.state === "working" || r.state === "stopping";
  // The person can answer at once where one word is enough. Everything else is decided on its page, with what it is about.
  function answers(r, small) {
    const [, , go] = words(r), more = small ? "small" : "";
    if (r.kind === "worker") return [button("Tentar de novo", "play", e => startWorker(r.project, e.currentTarget), more), button("Ver o motivo", "activity", () => { if (project(r.project)) S.current = r.project; App.go("workers"); }, more)];
    if (r.kind === "team" && r.reason === "permission") return [button("Ver e decidir", "search", go, more + " primary"), button("Permitir estes testes", "check", e => proveTeam(e.currentTarget, r.project, r.id, "once"), more, { title: r.command || "" }), button("Não rodar", null, e => proveTeam(e.currentTarget, r.project, r.id, "never"), more)];
    return go ? [button(r.reason === "asks" ? "Responder" : "Abrir", "arrow-right", go, more)] : [];
  }
  const here = r => r.kind === "team" && r.project === S.current && (App.name === "develop" && App.team === r.id || App.name === "teams") || r.kind === "chat" && App.name === "chat" || r.kind === "login" && App.name === "accounts" || r.kind === "worker" && App.name === "workers";
  function draw() {
    const v = all(), busyNow = v.filter(running).filter(r => r.kind !== "own" || Date.now() / 1000 - r.since > 0.35), waits = v.filter(r => r.state === "waits" && !hidden.has(keyOf(r)) && !here(r)), pill = $("#working"), line = $("#needs"); if (!pill || !line) return;
    pill.hidden = !busyNow.length;
    if (busyNow.length) { const r = busyNow[0], [a, b] = words(r); live($(".text", pill), [a, b, count(r), busyNow.length], () => [`${a}: ${b}`, count(r) && ` · ${count(r)}`, busyNow.length > 1 && ` · mais ${busyNow.length - 1}`]); $(".time", pill).textContent = r.since ? clockOf(Date.now() / 1000 - r.since) : ""; pill.setAttribute("aria-label", `${plural(busyNow.length, "atividade", "atividades")} em andamento: ${a}, ${b}. Abrir a lista`); pill.title = `${a}: ${b}`; }
    line.hidden = !waits.length;
    live(line, [waits.length, waits[0] && [keyOf(waits[0]), words(waits[0]).slice(0, 2), title(waits[0].project)]], () => { if (!waits.length) return []; const r = waits[0], [a, b] = words(r); return [icon("circle-alert"), h("span", {}, h("b", {}, a), ": " + b + ".", r.project && project(r.project) && r.kind !== "worker" && h("small", {}, " " + title(r.project))), h("div.actions", {}, answers(r, true), waits.length > 1 && button(`Mais ${waits.length - 1}`, "list-checks", openList, "small"), button("", "x", () => { hidden.add(keyOf(r)); draw(); }, "ghost small icon-only", { "aria-label": "Esconder este aviso até algo mudar", title: "Esconder até algo mudar" }))]; });
    if (list && list.el.isConnected) fill(list.body, v);
  }
  function fill(body, v) {
    const waits = v.filter(r => r.state === "waits"), work = v.filter(running), idle = v.filter(r => r.state === "idle");
    live(body, [waits, work.map(r => [r.id, words(r).slice(0, 2), count(r), r.state]), idle.length, past.length], () => {
      const row = (r, dot) => { const [a, b, go] = words(r); return h("li", {}, h("span.dot", { class: dot }), h("div", {}, a, h("small", {}, b + (r.state === "stopping" ? ", parando" : "") + (r.project && project(r.project) ? " · " + title(r.project) : "")), r.kind === "worker" && h("small.mono", {}, r.reason), count(r) && h("small", {}, count(r)), r.waited > 0 && h("small", {}, `esperou você por ${clockOf(r.waited)}`), r.total && bar("", "", r.done / r.total)), h("div.actions", {}, running(r) && r.since && h("small.time", { data: { since: r.since } }), r.state === "waits" ? answers(r, true) : go && button("Abrir", null, go, "small", { "aria-label": "Abrir " + a }))); };
      return [h("h3", {}, "Esperam você"), waits.length ? h("ul.steps", {}, waits.map(r => row(r, "amber"))) : h("p.note", {}, "Nada espera você agora."),
        h("h3", {}, "Em andamento"), work.length ? h("ul.steps", {}, work.map(r => row(r, ""))) : h("p.note", {}, "Nada está trabalhando agora."),
        idle.length > 0 && [h("h3", {}, "Na fila, sem worker"), h("ul.steps", {}, idle.slice(0, 20).map(r => row(r, "off")))],
        h("h3", {}, "Terminaram nesta janela"), past.length ? h("ul.steps", {}, past.slice(0, 30).map(p => h("li", {}, h("span.dot", { class: p.ok ? "" : "red" }), h("div", {}, p.label, h("small", {}, `${p.ok ? "Terminou" : "Falhou"} às ${timeOf(p.at)}, em ${p.ms < 1000 ? "menos de 1 s" : clockOf(p.ms / 1000)}`), p.text && h("small", {}, p.text)), h("span")))) : h("p.note", {}, "Nada ainda.")];
    });
    $$("[data-since]", body).forEach(x => { x.textContent = clockOf(Date.now() / 1000 - Number(x.dataset.since)); });
  }
  function openList() { const d = list = drawer("Atividades", "O que trabalha agora e o que espera você, em todos os projetos."); d.body.classList.add("pad"); d.body.replaceChildren(); d.body._was = null; d.el.addEventListener("click", e => { if (e.target.closest("button") && !e.target.closest("[aria-label=Fechar]")) setTimeout(() => { if (App.name !== here.last) d.close(); }, 0); }); here.last = App.name; fill(d.body, all()); }
  // An operation of this window. It is seen at once, and its end with the time that it took.
  function begin(label) {
    const id = "o" + ++n, o = { label: label || "Operação", step: null, since: Date.now() }; own.set(id, o); setTimeout(draw, 400);
    return { step(t) { o.step = t; draw(); }, end(ok = true, text = "") { if (!own.delete(id)) return 0; const ms = Date.now() - o.since; if (ms >= 1000 || !ok) past = [{ label: o.label, ok, text, at: Date.now(), ms }, ...past].slice(0, 60); draw(); return ms; } };
  }
  async function look() { if (asking) return; asking = true; try { const r = await rf.call("activity.now"); rows = r && Array.isArray(r.rows) ? r.rows : []; const now = new Set(all().map(keyOf)); for (const k of hidden) if (!now.has(k)) hidden.delete(k); } catch { rows = []; } finally { asking = false; } draw(); }
  setInterval(() => { if (!document.hidden && (own.size || all().some(running))) draw(); }, 1000);
  return { begin, look, draw, openList, all, works: () => own.size > 0 || all().some(running) };
})();
