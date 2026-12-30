"use strict";
// What works now, what waits for the person and what ended, on every page: a bell that is always there, a button while something works, a line when a decision is needed, and a list with all of it.
// Only facts: what runs, since when, and a count where there is one. No percentage without a total, no model is asked, and an old result is never shown as a new one.
const clockOf = s => { s = Math.max(0, Math.floor(s)); const m = Math.floor(s / 60), two = n => String(n).padStart(2, "0"); return m >= 60 ? `${Math.floor(m / 60)}:${two(m % 60)}:${two(s % 60)}` : `${m}:${two(s % 60)}`; };
const timeOf = t => new Date(t).toLocaleTimeString("pt-BR");
const TEAM_DOES = { plan: "planejando", build: "escrevendo", review: "revisando", check: "validando", tests: "rodando os testes", compile: "compilando" };
const TEAM_ASKS = { asks: "o agente fez uma pergunta", permission: "você decide se os testes que o agente escreveu podem rodar", evidence: "falta algo que só você pode conferir ou liberar", consent: "falta a sua permissão para enviar o projeto", plan_ready: "o plano espera a sua decisão", ready: "o resultado espera a sua decisão", interrupted: "foi interrompida" };
// How each kind of work ended, as the person reads it. The engine keeps codes and numbers, never sentences.
const NOTICE_LEVEL = { ok: ["Sucesso", "circle-check", "teal"], info: ["Informação", "info", ""], warning: ["Alerta", "circle-alert", "amber"], error: ["Erro", "circle-alert", "red"] };
const LESS_OF = { part: (a, b) => `Terminou com ${num(+a)} de ${num(+b)} funções. O resultado vale, mas não é o programa inteiro.`, limit: () => "Terminou no limite de funções escolhido. O programa tem mais.", failed: n => `Terminou, mas ${plural(+n, "arquivo não pôde ser feito", "arquivos não puderam ser feitos")}.` };
const NOTICE_SAYS = {
  own: x => [x.what, x.title === "verdict" ? "A operação terminou. Resultado: " + { ok: "aprovado", info: "sem conclusão", warning: "com ressalvas", error: "reprovado" }[x.level] : x.level === "ok" ? "Terminou" : "Falhou"],
  job: x => { const [code, ...n] = (x.text || "").split(" "), less = x.level === "warning" && LESS_OF[code]; return [(TYPES[x.what] || [x.what])[0] + (x.title ? ": " + x.title : ""), less ? less(...n) : { ok: "Tarefa concluída", info: "Tarefa cancelada", warning: "Tarefa concluída com ressalvas", error: "A tarefa falhou" }[x.level], !!less]; },
  team: x => ["Equipe", { ready: "O resultado ficou pronto", plan_ready: "O plano ficou pronto" }[x.what] || (x.level === "error" ? "O trabalho parou por um erro" : TEAM_WHY[x.what] || "Parou")],
  chat: x => ["Conversa", { done: "O agente respondeu", stopped: "Você parou a resposta", failed: "A resposta falhou" }[x.what] || "A resposta parou: " + ((CHAT_STATES[x.what] || [x.what])[0]).toLowerCase()],
  work: x => ["Trabalho", x.level === "ok" ? x.what === "carry" ? "O plano foi até onde podia ir sozinho" : "A preparação terminou" : x.level === "info" ? "Você parou" : "Parou por um erro"],
  index: x => ["Índice do jogo", x.level === "ok" ? "Os arquivos foram lidos" : "A leitura falhou"],
  textures: x => ["Pasta de texturas", x.what === "export" ? x.level === "ok" ? "A cópia terminou" : "A cópia falhou" : x.level === "ok" ? "As texturas foram lidas" : "A leitura falhou"],
  drive: x => ["Google Drive", { connect: "Conexão", send: "Envio", fetch: "Recebimento" }[x.what] || "Operação no Drive"], backup: x => ["Backup", { plan: "Comparação com a cópia", save: "Cópia do projeto", check: "Conferência de uma versão", restore: "Restauração de um projeto" }[x.what] || "Operação no backup"],
  download: () => ["Mod", "Operação com o mod"], update: x => ["Atualização do Studio", x.level === "ok" ? "O instalador foi baixado e conferido. Nada foi instalado" : "Download do instalador"], capture: () => ["Tempos de quadro", "Gravação"], login: x => ["Login do " + (PROVIDERS[x.title] || x.title), { done: "Concluído", cancelled: "Cancelado" }[x.what] || "Não terminou"], setup: x => ["Ferramentas deste computador", { ok: "Tudo terminou e foi verificado", info: "Você parou. O que já foi baixado continua guardado", warning: "Foi interrompido. Tente de novo: continua de onde parou" }[x.level] || "Algo falhou. O registro está em Configurações, em Preparar este computador"],
};
const RAN = ["drive", "backup", "download", "capture", "update"], RAN_AS = { ok: "terminou", info: "você parou", warning: "terminou com ressalvas", error: "falhou" }, ENDS_AT = { team: "teams", work: "mods", index: "mods", textures: "textures", drive: "storage", backup: "storage", download: "mods", capture: "graphics", login: "accounts", setup: "settings", update: "settings" };
const Act = (() => {
  const own = new Map(), hidden = new Set(); let n = 0, rows = [], past = [], lost = [], news = { unread: 0, level: null }, list = null, asking = false; const look_at = { which: "", text: "" };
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
    if (r.kind === "update") return ["Atualização do Studio", "baixando o instalador", () => updateDialog()];
    if (r.kind === "download") return ["Mod" + quoted(r.title), "baixando", () => open(r, "mods")];
    if (r.kind === "capture") return ["Tempos de quadro de " + (r.title || "um programa"), r.state === "stopping" ? "terminando" : r.what === "wait" ? "esperando para começar" : r.what === "read" ? "lendo a gravação" : "gravando", () => open(r, "graphics")];
    if (r.kind === "login") return [`Login do ${PROVIDERS[r.provider]}`, "espera você terminar no navegador", () => App.go("accounts")];
    if (r.kind === "setup") return ["Ferramentas deste computador", "trabalhando", () => setupRun()];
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
    const v = all(), busyNow = v.filter(running).filter(r => r.kind !== "own" || Date.now() / 1000 - r.since > 0.35), waits = v.filter(r => r.state === "waits" && !hidden.has(keyOf(r)) && !here(r)), pill = $("#working"), line = $("#needs"), bell = $("#alerts"); if (!pill || !line || !bell) return;
    const unread = news.unread + lost.filter(x => !x.read).length, worst = lost.some(x => !x.read && x.level === "error") ? "error" : news.level, wait = v.filter(r => r.state === "waits").length; live(bell, [unread, worst, busyNow.length], () => [icon("bell"), busyNow.length > 0 && h("b.runs", {}, String(busyNow.length)), unread > 0 && h("b.new", { data: { level: worst || "" } }, unread > 99 ? "99+" : String(unread))]);
    const say = ["Atividades", busyNow.length && `${busyNow.length} em andamento`, wait && plural(wait, "espera você", "esperam você"), unread ? plural(unread, "aviso não lido", "avisos não lidos") : "nenhum aviso novo"].filter(Boolean); bell.setAttribute("aria-label", say.join(", ")); bell.title = say.join(" · ");
    pill.hidden = !busyNow.length;
    if (busyNow.length) { const r = busyNow[0], [a, b] = words(r); live($(".text", pill), [a, b, count(r), busyNow.length], () => [`${a}: ${b}`, count(r) && ` · ${count(r)}`, busyNow.length > 1 && ` · mais ${busyNow.length - 1}`]); $(".time", pill).textContent = r.since ? clockOf(Date.now() / 1000 - r.since) : ""; pill.setAttribute("aria-label", `${plural(busyNow.length, "atividade", "atividades")} em andamento: ${a}, ${b}. Abrir a lista`); pill.title = `${a}: ${b}`; }
    else { live($(".text", pill), [], () => []); $(".time", pill).textContent = ""; pill.removeAttribute("aria-label"); pill.removeAttribute("title"); }  // nothing that is over stays in the page
    line.hidden = !waits.length;
    live(line, [waits.length, waits[0] && [keyOf(waits[0]), words(waits[0]).slice(0, 2), title(waits[0].project)]], () => { if (!waits.length) return []; const r = waits[0], [a, b] = words(r); return [icon("circle-alert"), h("span", {}, h("b", {}, a), ": " + b + ".", r.project && project(r.project) && r.kind !== "worker" && h("small", {}, " " + title(r.project))), h("div.actions", {}, answers(r, true), waits.length > 1 && button(`Mais ${waits.length - 1}`, "list-checks", openList, "small"), button("", "x", () => { hidden.add(keyOf(r)); draw(); }, "ghost small icon-only", { "aria-label": "Esconder este aviso até algo mudar", title: "Esconder até algo mudar" }))]; });
    if (list && list.el.isConnected) fill(list.now, v);
  }
  function fill(body, v) {
    const waits = v.filter(r => r.state === "waits"), work = v.filter(running), idle = v.filter(r => r.state === "idle");
    live(body, [waits, work.map(r => [r.id, words(r).slice(0, 2), count(r), r.state, r.left]), idle.length], () => {
      const row = (r, dot) => { const [a, b, go] = words(r); return h("li", {}, h("span.dot", { class: dot }), h("div", {}, a, h("small", {}, b + (r.state === "stopping" ? ", parando" : "") + (r.project && project(r.project) ? " · " + title(r.project) : "")), r.kind === "worker" && h("small.mono", {}, r.reason), (count(r) || r.left) && h("small", {}, [count(r), r.left && "faltam cerca de " + clockOf(r.left)].filter(Boolean).join(" · ")), running(r) && r.since && h("small", {}, "desde " + timeOf(r.since * 1000)), r.waited > 0 && h("small", {}, `esperou você por ${clockOf(r.waited)}`), r.total && bar("", "", r.done / r.total)), h("div.actions", {}, running(r) && r.since && h("small.time", { data: { since: r.since } }), r.state === "waits" ? answers(r, true) : go && button("Abrir", null, go, "small", { "aria-label": "Abrir " + a }))); };
      return [h("h3", {}, "Esperam você"), waits.length ? h("ul.steps", {}, waits.map(r => row(r, "amber"))) : h("p.note", {}, "Nada espera você agora."),
        h("h3", {}, "Em andamento"), work.length ? h("ul.steps", {}, work.map(r => row(r, ""))) : h("p.note", {}, "Nada está trabalhando agora."),
        idle.length > 0 && [h("h3", {}, "Na fila, sem worker"), h("ul.steps", {}, idle.slice(0, 20).map(r => row(r, "off")))]
      ];
    });
    $$("[data-since]", body).forEach(x => { x.textContent = clockOf(Date.now() / 1000 - Number(x.dataset.since)); });
  }
  // ---- what ended, from the list that the engine keeps. A row that it could not keep stays here while the window is open.
  const WHICH = { "": ["Tudo", () => true], unread: ["Não lidos", x => !x.read], error: ["Erros", x => x.level === "error"], warning: ["Alertas", x => x.level === "warning"], ok: ["Sucessos", x => x.level === "ok"] };
  function told(x) {
    let [a, b, done] = (NOTICE_SAYS[x.kind] || (() => [x.what || x.kind, ""]))(x); if (["team", "chat", "work", "download", "capture"].includes(x.kind)) a += quoted(x.title); if (RAN.includes(x.kind)) b += ": " + RAN_AS[x.level];
    const e = x.text && !done ? explain({ message: x.text }) : null; return { a, b, why: !e ? "" : e.text === CODES.internal ? x.text : e.text };
  }
  // The way to the thing itself: the job or the conversation opens over this list, and to close it comes back here. Anything else is a page, and the bell comes back.
  function way(x) {
    if (x.gone) return null; const here = () => { if (x.project && project(x.project)) S.current = x.project; };
    if (x.kind === "job") return () => openJob(x.project, x.ref); if (x.kind === "chat") return () => { here(); openTeamChat(x.ref, x.project); }; if (x.kind === "team") return () => { here(); App.team = x.ref; App.go("develop"); };
    const page = x.kind === "own" ? x.ref : ENDS_AT[x.kind]; return Pages[page] ? () => { here(); App.go(page); } : null;
  }
  const change = async (m, p) => { try { await rf.change(m, p); } catch (e) { oops(e); } await look(); await read(); };
  async function read() { try { const r = await rf.call("notices.list"); past = Array.isArray(r && r.rows) ? r.rows : []; if (list) list.failed = null; } catch (e) { if (list) list.failed = e; } if (list && list.el.isConnected) history(); }
  function history() {
    const all = [...lost, ...past].sort((a, b) => b.at - a.at), word = look_at.text.trim().toLowerCase(), v = all.filter(WHICH[look_at.which][1]).filter(x => { if (!word) return true; const t = told(x); return [t.a, t.b, t.why, title(x.project)].join(" ").toLowerCase().includes(word); }), { chips, rows: box, acts } = list;
    live(chips, [look_at.which, all.map(x => [x.level, x.read])], () => Object.entries(WHICH).map(([k, [name, f]]) => h("button.chip", { type: "button", "aria-pressed": String(look_at.which === k), data: { key: "w" + k }, onclick: () => { look_at.which = k; history(); } }, name, " ", h("b", {}, String(all.filter(f).length)))));
    live(acts, [all.length, all.some(x => !x.read)], () => all.length ? [button("Marcar tudo como lido", "check", () => { lost.forEach(x => { x.read = true; }); change("notices.read", {}); }, "small", { disabled: !all.some(x => !x.read) }), button("Limpar histórico", "trash-2", clear, "small")] : []);
    live(box, [v, look_at, list.failed && list.failed.message, all.length], () => [list.failed && problem(list.failed), !v.length ? h("p.note", {}, all.length ? "Nada aqui com este filtro." : "Nada terminou ainda. O que terminar fica aqui, também depois de fechar o Studio.") : h("ul.steps.past", {}, v.map(x => {
      const t = told(x), go = way(x), [level, ic, tone] = NOTICE_LEVEL[x.level], i = icon(ic); if (tone) i.classList.add(tone); i.setAttribute("aria-hidden", "true"); const long = x.since ? x.at - x.since : null, seen = () => { if (!x.read) { x.read = true; if (x.local) draw(); else change("notices.read", { ids: [x.id] }); } };
      return h("li", { class: x.read ? "" : "new", data: { notice: x.id } }, i, h("div", {}, h("b", {}, t.a), x.count > 1 && tag(`${x.count} vezes`), h("small", {}, h("span", { class: tone }, level), " · " + t.b + (/[.!?]$/.test(t.b) ? "" : ".")), t.why && h("small.why", {}, t.why),
        h("small", {}, [x.project && title(x.project), x.count > 1 ? "a última em " + stampOf(x.at) : stampOf(x.at), long != null && (long < 1 ? "menos de 1 s" : "durou " + clockOf(long))].filter(Boolean).join(" · ")), x.gone && h("small.amber", {}, x.gone === "project" ? "O projeto não está mais aberto no Studio. Abra a pasta dele para ver o resultado." : "Isto foi excluído depois. Só o aviso ficou.")),
      h("div.actions", {}, go && button("Abrir", null, () => { seen(); go(); }, "small", { "aria-label": "Abrir " + t.a, data: { key: "g" + x.id } }), !x.read && button("", "check", seen, "ghost small icon-only", { "aria-label": "Marcar como lido: " + t.a, title: "Marcar como lido", data: { key: "r" + x.id } }), button("", "x", () => { if (x.local) { lost = lost.filter(y => y !== x); history(); draw(); } else change("notices.remove", { ids: [x.id] }); }, "ghost small icon-only", { "aria-label": "Tirar do histórico: " + t.a, title: "Tirar do histórico", data: { key: "x" + x.id } })));
    }))]);
  }
  async function clear() {
    const before = Math.max(0, ...past.map(x => x.at)); if (!await ask("Limpar o histórico?", "Só os avisos saem desta lista. Nenhuma tarefa, resultado ou conversa é excluída, e o que está em andamento ou espera você continua.", "Limpar histórico", true)) return; lost = []; await change("notices.remove", { before });
  }
  function openList() {
    if (list && list.el.isConnected) return; const d = list = drawer("Atividades", "O que trabalha agora, o que espera você e o que já terminou, em todos os projetos."), from = App.name;
    const find = h("input", { type: "search", id: "act-find", value: look_at.text, placeholder: "Procurar no histórico", "aria-label": "Procurar no histórico", oninput: () => { look_at.text = find.value; history(); } }); Object.assign(d, { now: h("div"), chips: h("div.chips", { role: "group", "aria-label": "Filtrar o histórico" }), rows: h("div", {}, waiting(2)), acts: h("div.actions") });
    d.body.classList.add("pad"); d.body.replaceChildren(d.now, h("h3", {}, "Histórico"), d.acts, find, d.chips, d.rows); d.el.addEventListener("click", e => { if (e.target.closest("button") && !e.target.closest("[aria-label=Fechar]")) setTimeout(() => { if (App.name !== from) d.close(); }, 0); }); fill(d.now, all()); read();
  }
  // An operation of this window. It is seen at once, and its end with the time that it took.
  // found(): what it found out, when to end well is not yet a good result, for example a test that said no.
  function begin(label) {
    const id = "o" + ++n, page = App.name, pid = S.current, o = { label: (label || "").replace(/\s+/g, " ").trim().slice(0, 200) || `Ação em ${Pages[page] ? Pages[page].title : "Studio"}`, step: null, since: Date.now() }; let verdict = null; own.set(id, o); setTimeout(draw, 400);
    return { step(t) { o.step = t; draw(); }, found(level, text = "") { verdict = [level, text]; }, end(ok = true, text = "") {
      if (!own.delete(id)) return 0; const ms = Date.now() - o.since, [level, why] = ok ? verdict || ["ok", text] : ["error", text]; draw(); if (ms < 1000 && level !== "error" && !verdict) return ms;
      const row = { label: o.label, level, ms, ...(why ? { text: why } : {}), verdict: ok && !!verdict, ...(page ? { page } : {}), ...(pid ? { project: pid } : {}) };
      rf.change("notices.add", row).then(r => { if (!r || !r.id) throw new Error("not kept"); look(); }).catch(() => { lost = [{ id: "L" + n + id, local: true, kind: "own", level, what: o.label, title: row.verdict ? "verdict" : null, text: why || null, project: pid, ref: page, at: Date.now() / 1000, since: o.since / 1000, count: 1, read: level === "ok", gone: null }, ...lost].slice(0, 60); draw(); if (list && list.el.isConnected) history(); }); return ms;
    } };
  }
  async function look() { if (asking) return; asking = true; try { const r = await rf.call("activity.now"); rows = r && Array.isArray(r.rows) ? r.rows : []; const was = JSON.stringify(news); news = r && r.notices || { unread: 0, level: null }; if (list && list.el.isConnected && JSON.stringify(news) !== was) read(); const now = new Set(all().map(keyOf)); for (const k of hidden) if (!now.has(k)) hidden.delete(k); } catch { rows = []; } finally { asking = false; } draw(); }
  setInterval(() => { if (!document.hidden && (own.size || all().some(running))) draw(); }, 1000);
  return { begin, look, draw, openList, all, works: () => own.size > 0 || all().some(running) };
})();
