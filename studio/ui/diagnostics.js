"use strict";
// What every part of ReverseForge did, and what went wrong. The logs stay on this computer; a package leaves only as a ZIP that the person made and looked at.
const PART_OF = { window: "Janela", engine: "Motor", worker: "Worker e tarefas", tools: "Ferramentas", agents: "Agentes de IA", mcp: "Ferramentas dos agentes (MCP)", games: "Jogos", workshop: "Mods & jogos", builds: "Builds", drive: "Google Drive", cloud: "Google Cloud", network: "Internet", hardware: "Hardware", setup: "Instalação" };
const LEVEL_OF = { ERROR: ["Erro", "red", "circle-alert"], WARNING: ["Aviso", "amber", "circle-alert"], INFO: ["Informação", "", "info"], DEBUG: ["Detalhe", "", "info"], TRACE: ["Rastro", "", "info"] };
const EVENT_OF = { start: "Começou", end: "Terminou", fault: "Falha não tratada", page: "Falha na tela", "job.start": "Tarefa começou", "job.end": "Tarefa terminou", "answer.start": "Agente começou a responder", "answer.end": "Agente terminou", "answer.retry": "O provedor pediu para tentar de novo", request: "Pedido pela internet", research: "Pesquisa", "research.read": "Leitura de uma página", index: "Índice do projeto", tool: "Agente usou uma ferramenta", "tool.refused": "Pedido de um agente recusado", "game.index": "Índice do jogo", gcloud: "Comando do Google Cloud", sample: "Medição do computador", "disk.low": "Pouco espaço no disco", "memory.full": "Memória RAM quase cheia", "gpu.memory.full": "VRAM quase cheia", settings: "Configuração do registro", "crash.noticed": "Encerramento inesperado", "package.prepared": "Pacote preparado", "package.saved": "Pacote salvo", "engine.start": "Motor iniciado", "engine.end": "Motor encerrado", "engine.lost": "O motor parou sozinho", "engine.silent": "O motor não respondeu", "engine.killed": "Motor encerrado à força", "rescue.saved": "Pacote de recuperação salvo" };
// What takes long has a row when it begins and one when it ends.
for (const [k, v] of Object.entries({ "gpu.test": "Teste da GPU", "hardware.record": "Gravação de tempos de quadro", "drive.connect": "Conexão com o Google Drive", "drive.send": "Envio ao Google Drive", "drive.fetch": "Volta de arquivos do Google Drive", "workshop.download": "Download de um mod", "workshop.export": "Cópia da biblioteca de mods", "workshop.import": "Leitura de uma biblioteca de mods", "workshop.install": "Instalação de um mod no jogo", "workshop.undo": "Retirada de um mod do jogo" })) { EVENT_OF[k + ".start"] = v + ": começou"; EVENT_OF[k] = v; }
const WHY_OF = { computer_off: "O computador foi desligado ou reiniciado durante a execução.", fault: "O programa terminou por uma falha.", unknown: "O processo terminou sem registrar o motivo." };
const FACT_OF = { page: "Tela", state: "Estado", status: "Estado", type: "Tipo", location: "Onde", attempt: "Tentativa", files: "Arquivos", version: "Versão", host: "Servidor", method: "Pedido", bytes: "Bytes", account: "Conta", model: "Modelo", mode: "Modo", code: "Código", tokens: "Tokens", tools: "Ferramentas usadas" };
const PERIODS = [[1, "Última hora"], [24, "Últimas 24 horas"], [168, "Últimos 7 dias"], [720, "Últimos 30 dias"]];
const took = ms => ms < 1000 ? `${num(ms, 0)} ms` : ms < 60000 ? `${num(ms / 1000)} s` : `${num(ms / 60000)} min`;
const stampOf = t => new Date(t * 1000).toLocaleString("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });
for (const [k, t] of Object.entries(WORK_STEP)) EVENT_OF["work." + k] = "Oficina: " + t[0].toLowerCase() + t.slice(1); Object.assign(EVENT_OF, { "work.carry": "Oficina: execução do plano", "work.stopped": "Oficina: trabalho interrompido", "package.open": "Abrir pacote 7z ou RAR" });
const eventOf = r => EVENT_OF[r.e] || r.e;
const rowText = r => [stampOf(r.t), LEVEL_OF[r.l][0], `${r.p}/${r.e}`, r.text, r.error && `${r.error.type}: ${r.error.text}`, r.ms != null && took(r.ms), r.op && "op=" + r.op, r.task && "tarefa=" + r.task].filter(Boolean).join(" · ");
const copyText = async text => { try { await navigator.clipboard.writeText(text); toast("Copiado."); } catch { toast("Não foi possível copiar.", true); } };

function logRow(r, onclick) {
  const [name, color, ic] = LEVEL_OF[r.l], i = h("span.job-icon", { class: color }, icon(ic)), p = r.project && project(r.project);
  return h("button.job", { type: "button", data: { key: r.ref || "" }, onclick }, i, h("div", {}, h("div.job-title", {}, eventOf(r), r.error && r.error.text ? ": " + r.error.text : r.text && !["crash.noticed", "page"].includes(r.e) ? ": " + r.text : ""), h("div.job-meta", {}, [PART_OF[r.p] || r.p, p && p.title, r.task].filter(Boolean).join(" · "))), h("div.status", {}, r.ms >= 100 && h("b", {}, took(r.ms)), h("span", { class: color }, name), h("br"), stampOf(r.t)));
}
function rowDrawer(ref) {
  const d = drawer("Registro", "O que aconteceu e o que veio antes");
  rf.call("diagnostics.around", { ref }).then(({ row: r, before }) => {
    const e = r.error || {}, p = r.project && project(r.project), all = () => [rowText(r), e.stack, "Antes:", ...before.map(rowText)].filter(Boolean).join("\n");
    d.head.replaceChildren(h("h2", {}, eventOf(r)), h("p", {}, stampOf(r.t)));
    d.body.replaceChildren(h("div.pad", {}, h("div.card-row", {}, tag(...LEVEL_OF[r.l].slice(0, 2)), tag(PART_OF[r.p] || r.p)), e.text && h("p", {}, e.text), r.text && r.e !== "page" && h("p.note", {}, r.text),
      ...[["Projeto", p && p.title], ["Tarefa", r.task], ["Duração", r.ms != null && took(r.ms)], ["Operação", r.op], ["Tipo do erro", e.type], ...Object.entries(r.data || {}).map(([k, v]) => [FACT_OF[k] || k, typeof v === "object" ? JSON.stringify(v) : String(v)])].filter(([, v]) => v).map(([k, v]) => pair(k, v)),
      e.stack && [h("h3", {}, "Stack trace"), h("pre.log", { tabindex: 0 }, e.stack)], h("h3", {}, "Etapas antes"), before.length ? h("pre.log", { tabindex: 0 }, before.slice(-40).map(rowText).join("\n")) : h("p.note", {}, "Nada foi registrado antes."),
      h("div.actions", {}, button(["ERROR", "WARNING", "FATAL"].includes(r.l) ? "Exportar este erro" : "Exportar este registro", "download", () => { d.close(); packageDialog(ref, p && p.state === "ok" && p.id, !["ERROR", "WARNING", "FATAL"].includes(r.l)); }, "primary"), button("Copiar", "copy", () => copyText(all())))));
  }, e => d.body.replaceChildren(problem(e)));
}
function crashDrawer(id) {
  const d = drawer("Encerramento inesperado", "O que foi recuperado do registro anterior");
  rf.call("diagnostics.crash", { crash: id }).then(r => { const last = r.rows.slice(-40).map(rowText).join("\n"), end = r.fault || r.stderr;
    d.body.replaceChildren(h("div.pad", {}, h("p", {}, WHY_OF[r.why]), pair("Parte", PART_OF[r.part] || r.part), pair("Começou", stampOf(r.started)), pair("Último registro", stampOf(r.last)), end && [h("h3", {}, "O que escreveu ao terminar"), h("pre.log", { tabindex: 0 }, end)], h("h3", {}, "Últimas etapas"), h("pre.log", { tabindex: 0 }, last), h("div.actions", {}, button("Exportar pacote", "download", () => { d.close(); packageDialog(); }, "primary"), button("Copiar", "copy", () => copyText([WHY_OF[r.why], end, last].filter(Boolean).join("\n"))))));
  }, e => d.body.replaceChildren(problem(e)));
}
// First the parts are made and shown. The ZIP holds exactly the bytes that were shown.
function packageDialog(ref, whole, calm) {
  const on = new Set(), list = h("div.send-list"), view = h("pre.log", { tabindex: 0, "aria-label": "Conteúdo da parte" }), period = choose("dg-hours", PERIODS, 24), whose = choose("dg-project", [["", "Todos os projetos"], ...(S.projects || []).filter(x => x.state === "ok").map(x => [x.id, x.title])], whole || ""), body = h("div", {}, waiting()), foot = h("p.note", {}); let pack = null, turn = 0;
  const save = button("Escolher pasta e salvar", "download", async e => { const [folder] = await rf.pick("folder"); if (!folder) return; const r = await busy(e.currentTarget, () => rf.change("diagnostics.save", { pack: pack.id, parts: [...on], folder })); if (r) { m.close(); toast(`${r.name} salvo. Nada foi enviado.`); } else prepare(); }, "primary");
  const show = async name => { try { const r = await rf.call("diagnostics.look", { pack: pack.id, part: name }); view.textContent = r.text + (r.next ? `\n\n… mais ${num(r.chars - r.next)} letras no arquivo` : ""); view.scrollTop = 0; $$("button", list).forEach(b => b.setAttribute("aria-pressed", String(b.dataset.key === name))); } catch (e) { oops(e); } };
  const fit = () => { const v = pack.files.filter(f => on.has(f.name)); foot.textContent = `${plural(v.length, "parte", "partes")} · ${bytes(v.reduce((n, f) => n + f.size, 0))} antes de compactar`; };
  const prepare = async () => {
    const mine = ++turn; save.disabled = true; body.replaceChildren(waiting());
    try { const r = await rf.change("diagnostics.prepare", { hours: Number(period.value), ...(ref ? { ref } : {}), ...(whose.value ? { project: whose.value } : {}) }); if (mine !== turn) return; pack = r; } catch (e) { if (mine === turn) body.replaceChildren(problem(e)); return; }
    on.clear(); pack.files.forEach(f => f.on && on.add(f.name)); body.replaceChildren(list, view, foot); save.disabled = false;
    list.replaceChildren(...pack.files.map((f, i) => h("div.store-row", {}, h("label.check-row", { htmlFor: "dg-" + i }, h("input", { type: "checkbox", id: "dg-" + i, checked: on.has(f.name), disabled: f.always, onchange: e => { e.target.checked ? on.add(f.name) : on.delete(f.name); fit(); } }), h("span", {}, f.name, h("small", {}, `${f.about} · ${bytes(f.size)}${f.cut ? " · só o final" : ""}`))), button("Ver", "search", () => show(f.name), "small", { data: { key: f.name }, "aria-label": "Ver " + f.name })))); fit(); show("SUMMARY.md");
  };
  period.onchange = whose.onchange = prepare;
  const m = modal("wide diag", close => [h("h2", {}, ref ? calm ? "Exportar este registro" : "Exportar este erro" : "Exportar diagnóstico"), h("p", {}, "Confira cada parte antes. Senhas, chaves e o seu nome de usuário são ocultados por regras, que podem falhar. O ZIP fica na pasta que você escolher, e nada é enviado."), h("div.half.tight", {}, field("dg-hours", "Período", period), field("dg-project", "Projeto", whose)), body, h("div.dialog-actions", {}, button("Fechar", null, () => close()), save)]); prepare();
}
Pages.diagnostics = { title: "Diagnóstico", mount() {
  let least = "INFO", rows = null, next = null, more = false, view = null, turn = 0, at = 0, op = null, bad = null;
  const text = h("input", { type: "search", id: "dg-text", placeholder: "Texto, evento ou tarefa", "aria-label": "Procurar nos registros" }), part = choose("dg-part", [["", "Todas as partes"], ...Object.entries(PART_OF)]), mine = h("select", { id: "dg-mine", "aria-label": "Projeto" }), time = choose("dg-time", PERIODS, 24), chips = h("div.chips"), list = h("div.rows", {}, waiting(6)), older = button("Mais antigos", "clock", e => busy(e.currentTarget, () => load(true)), "small"), dead = h("div"), side = h("div.stack"), only = h("div"); let timer;
  part.setAttribute("aria-label", "Parte"); time.setAttribute("aria-label", "Período");
  const load = async again => {
    const my = ++turn; at = Date.now(); if (!again) more = false;
    try { const r = await rf.call("diagnostics.search", { level: op ? "TRACE" : least, limit: 60, ...(op ? { op } : { hours: Number(time.value) }), ...(part.value ? { part: part.value } : {}), ...(mine.value ? { project: mine.value } : {}), ...(text.value.trim() ? { text: text.value.trim() } : {}), ...(again ? { before: next } : {}) }); if (my !== turn) return; bad = null; rows = again ? [...rows, ...r.rows] : r.rows; next = r.next; more = !!again; } catch (e) { if (my !== turn) return; if (e.code === "offline") return; bad = e; }
    draw();
  };
  const facts = async () => { try { view = await rf.call("diagnostics.overview", { hours: Number(time.value) }); drawSide(); } catch { /* the banner says it */ } };
  const all = () => { load(); facts(); };
  const draw = () => { older.hidden = !next || !!bad; live(list, [rows, bad && bad.message, (S.projects || []).map(p => p.title)], () => bad ? problem(bad) : rows.length ? rows.map(r => logRow(r, () => rowDrawer(r.ref))) : empty("circle-check", "Nada registrado", least === "INFO" ? "Não há registros com estes filtros." : "Nenhum problema com estes filtros.")); live(only, op, v => v ? h("p.note", {}, "Só uma operação. ", button("Ver tudo", "x", () => { op = null; load(); }, "small")) : []); };
  const levels = () => chips.replaceChildren(...[["INFO", "Tudo"], ["WARNING", "Avisos e erros"], ["ERROR", "Só erros"], ["TRACE", "Com detalhes"]].map(([v, t]) => h("button.chip", { type: "button", "aria-pressed": String(least === v), onclick: () => { least = v; op = null; levels(); load(); } }, t)));
  const change = (params, said) => async e => { if (await busy(e.target, () => rf.change("diagnostics.change", params(e)))) toast(said); all(); };
  const drawSide = () => {
    const v = view, fresh = v.crashes.filter(c => !c.seen), s = v.settings;
    App.dead(fresh.length); live(dead, v.crashes, () => fresh.length ? card("Encerramentos inesperados", button("Já vi", "check", async e => { if (await busy(e.currentTarget, () => rf.change("diagnostics.seen"))) facts(); }, "small"), h("div.pad", {}, fresh.slice(0, 5).map(c => h("div.store-row", {}, h("div", {}, h("b", {}, PART_OF[c.part] || c.part), " ", tag(stampOf(c.last), "amber"), h("small", {}, WHY_OF[c.why] + (c.step ? ` Última etapa: ${c.step.replace(/^[a-z.]+/, x => EVENT_OF[x] || x)}` : ""))), button("Ver relatório", "file", () => crashDrawer(c.id), "small"))))) : []);
    live(side, [v.summary, v.bytes, s, v.crashes.length], () => {
      const errors = v.summary.errors, limit = choose("dg-limit", [10, 25, 50, 100, 250, 500, 1000].concat(s.limit_mb).filter((x, i, a) => a.indexOf(x) === i).sort((a, b) => a - b).map(x => [x, `${x} MB`]), s.limit_mb), detail = choose("dg-detail", [["", "Desligado"], ["DEBUG", "Detalhado"], ["TRACE", "Completo"]], s.level || "");
      limit.onchange = change(e => ({ limit_mb: Number(e.target.value) }), "Limite mudado."); detail.onchange = change(e => e.target.value ? { level: e.target.value, minutes: 30 } : { level: "INFO" }, "Registro mudado.");
      return [card("Problemas do período", errors.length > 0 && tag(plural(errors.length, "tipo", "tipos"), errors.some(x => x.level === "ERROR") ? "red" : "amber"), errors.length ? h("div.rows", {}, errors.slice(0, 6).map(x => logRow({ t: x.last, l: x.level, p: x.part, e: x.event, error: { text: x.text }, task: `${plural(x.count, "vez", "vezes")}` }, () => rowDrawer(x.ref)))) : empty("circle-check", "Nenhum problema", "Nada falhou neste período.")),
        card("Registro", null, h("div.pad", {}, pair("Em uso", `${bytes(v.bytes)} em ${plural(v.files, "arquivo", "arquivos")}`), pair("Encerramentos inesperados", num(v.crashes.length)), field("dg-limit", "Espaço máximo", limit), field("dg-detail", "Diagnóstico detalhado", detail), h("p.note", {}, s.level ? `Ligado até ${stampOf(s.until)}. Depois volta ao normal sozinho.` : "Ligado, grava cada passo por 30 minutos e desliga sozinho."), h("p.note", {}, "Mensagens, arquivos e chaves não são gravados."))),
        v.summary.slow.length > 0 && card("Mais demorados", null, h("div.pad", {}, v.summary.slow.slice(0, 6).map(x => pair(`${EVENT_OF[x.event] || x.event} (${num(x.count)}×)`, `até ${took(x.max_ms)}`))))];
    });
  };
  text.oninput = () => { clearTimeout(timer); timer = setTimeout(() => load(), 300); }; part.onchange = mine.onchange = () => load(); time.onchange = all; levels();
  if (App.find) { text.value = App.find; App.find = null; time.value = "720"; } if (App.op) { op = App.op; App.op = null; } all();
  return { el: h("div.diag", {}, heading("Diagnóstico", "O que cada parte do ReverseForge fez, quanto demorou e o que deu errado. Tudo fica neste computador.", button("Exportar pacote", "download", () => packageDialog(), "primary"), button("Abrir pasta", "folder-open", e => busy(e.currentTarget, () => rf.call("diagnostics.open")))), dead, h("div.cols", {}, card("Registros", older, h("div.pad", {}, h("div.tools", {}, h("div.search", {}, text), part, mine, time), chips, only), list), side)), refresh() {
    const was = mine.value; live(mine, (S.projects || []).map(p => [p.id, p.title]), v => [h("option", { value: "" }, "Todos os projetos"), v.map(([i, t]) => h("option", { value: i }, t))]); mine.value = was || "";
    if (rows && !more && !$("dialog") && Date.now() - at > 5000) all();
  } };
} };
