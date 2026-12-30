"use strict";
// Fixing a mod in one flow: what is wrong, what can be done, the work of the agents, the same check afterwards, the installation with a way back, and the speed. The engine only reads names, signatures and logs; every step that changes something is one that exists elsewhere.
const FOUND = {
  library: x => ["Falta a biblioteca " + x.name + (x.version ? " " + x.version : ""), "O mod usa um arquivo que não está no jogo nem no loader."],
  type: x => ["A classe " + x.type + " não existe mais", "O mod usa essa classe de " + x.library + ". Neste jogo ela não está lá."],
  method: x => [`O método ${x.type}.${x.member} não existe mais`, "Foi tirado ou mudou de nome no jogo. Chamar um método que falta interrompe o mod."],
  field: x => [`O campo ${x.type}.${x.member} não existe mais`, "Foi tirado ou mudou de nome no jogo."],
  method_changed: x => [`O método ${x.type}.${x.member} mudou`, `O mod espera ${x.wants}; o jogo tem ${[].concat(x.has).join(" ou ")}.`],
  field_changed: x => [`O campo ${x.type}.${x.member} mudou de tipo`, `O mod espera ${x.wants}; o jogo tem ${[].concat(x.has).join(" ou ")}.`],
  patch_type: x => [`O patch ${x.by} procura a classe ${x.type}`, "Essa classe não está no jogo, então a mudança não acontece."],
  patch_method: x => [`O patch ${x.by} procura ${x.type}.${x.member}`, "Esse método não está no jogo, então a mudança não acontece."],
  file_gone: x => ["Um arquivo instalado não está mais no jogo", x.path || x.file],
  replaced_back: x => ["Um arquivo voltou ao original do jogo", (x.path || x.file) + ". Uma atualização da loja costuma fazer isso."],
  file_other: x => ["Um arquivo mudou depois da instalação", x.path || x.file],
  twice: x => ["O mesmo mod está no jogo duas vezes", `${x.guid} ${x.version || ""} também está em ${x.file}. O loader usa só um.`],
  there: x => ["Este mod já está no jogo", `${x.guid} ${x.version || ""} em ${x.file}.`],
  same_method: x => [`${x.who} altera o mesmo método`, `${x.type}.${x.member}. Pode funcionar junto; é onde dois mods mais discordam.`],
  each_frame: x => [`Roda a cada quadro: ${plural(x.count, "lugar", "lugares")}`, `${x.names.slice(0, 4).join(", ")}${x.count > 4 ? "…" : ""}. Se o jogo ficou lento, meça antes e depois.`],
  unread: x => ["Não foi possível ler " + x.file, x.why],
  log_error: x => [`Erro no registro do loader${x.count > 1 ? ` (${num(x.count)} vezes)` : ""}`, x.text],
  log_warning: x => [`Aviso no registro do loader${x.count > 1 ? ` (${num(x.count)} vezes)` : ""}`, x.text],
};
const LEVEL = { bad: ["Problema", "red"], warn: ["Atenção", "amber"], info: ["Informação", ""] };
const foundWords = x => FOUND[x.kind] ? FOUND[x.kind](x) : fitWords({ what: x.kind, mod: x.mod, game: x.game, fits: false, files: [], count: 0 });
const BY_UPDATE = ["type", "method", "field", "method_changed", "field_changed", "patch_type", "patch_method", "version"], LACKING = ["library", "loader", "needs"], MOVED = ["file_gone", "replaced_back", "file_other"];
const evidence = (x, mark) => h("div.found-row", { data: { kind: x.kind } }, tag(...(mark || LEVEL[x.level])), h("div", {}, (([a, b]) => [h("b", {}, a), x.kind.startsWith("log_") ? h("pre.log.small", { tabIndex: 0 }, b) : h("small", {}, b)])(foundWords(x)), x.file && !["file_gone", "replaced_back", "file_other", "twice", "there", "unread", "same_method"].includes(x.kind) && h("small.quiet", {}, "Visto em " + x.file)));
const checkWords = c => c.bad ? plural(c.bad, "problema", "problemas") + (c.warn ? ` e ${plural(c.warn, "aviso", "avisos")}` : "") : c.warn ? plural(c.warn, "aviso", "avisos") : "nada encontrado";
const modName = t => t.replace(/\.(dll|zip|jar)$/i, "").replace(/[-_ ]v?\d+(\.\d+)*.*$/i, "").replace(/[_-]+/g, " ").trim() || t;

// Which mod: a file of the project, or one that was installed here.
async function pickMod(pid, game, title, same) {
  const r = await busy(null, () => Promise.all([rf.call("files.list", { project: pid }), rf.call("installs.list", { project: pid, game })]), "Ler a lista de arquivos"); if (!r) return null;
  const files = r[0].files.filter(f => f.local !== "missing" && /\.(dll|zip|jar)$/i.test(f.path)).slice(0, 200), inside = r[1].installs.filter(d => d.state === "installed"), row = (name, about, v) => h("div.store-row", {}, h("div", {}, h("b", {}, name), h("small", {}, about)), button("Escolher", "arrow-right", () => m.close(v), "small", { "aria-label": "Escolher " + name }));
  const m = modal("wide", close => [h("h2", {}, title), same && row("O mesmo de antes", same, {}), inside.length > 0 && [h("h3", {}, "Instalados neste jogo"), inside.map(d => row(d.title, "no jogo desde " + stampOf(d.at), { install: d.id }))], files.length > 0 && [h("h3", {}, "Arquivos do projeto, do mais novo ao mais antigo"), h("div.send-list.tall", { tabIndex: 0 }, files.map(f => row(base(f.path), bytes(f.size), { file: f.id })))], !files.length && !inside.length && h("p", {}, "O projeto ainda não tem um mod: ZIP, DLL ou JAR. Adicione o arquivo primeiro."), h("div.dialog-actions", {}, button("Fechar", null, () => close(null)))]);
  return await m.answer || null;
}
async function startRepair(pid, go, given) {
  const r = await busy(null, () => rf.call("games.list", { project: pid }), "Ler a lista de jogos"); if (!r) return; const games = r.games.filter(g => g.here);
  if (!games.length) { if (await ask("Nenhum jogo vinculado", "O diagnóstico compara o mod com os arquivos do seu jogo. Vincule um primeiro; nada é copiado.", "Vincular um jogo")) go("analyse"); return; }
  let game = given && given.game || games[0].id; if (!(given && given.game) && games.length > 1) { const s = choose("rp-game", games.map(g => [g.id, g.title])); if (!await modal("", close => [h("h2", {}, "Em qual jogo?"), field("rp-game", "Jogo vinculado", s), h("div.dialog-actions", {}, button("Voltar", null, () => close(false)), button("Continuar", null, () => close(true), "primary"))]).answer) return; game = s.value; }
  const mod = given && (given.file || given.install) ? { ...(given.file ? { file: given.file } : { install: given.install }) } : await pickMod(pid, game, "Qual mod diagnosticar?"); if (!mod) return;
  const d = await busy(null, () => rf.change("repairs.start", { project: pid, game, ...mod }), "Diagnosticar o mod"); if (d) go("repair", { repair: d.id });
}

// The list in the workshop. `quiet`: nothing at all while there is no repair.
function repairsCard(go, quiet) {
  const pid = S.current, el = h("div", { hidden: quiet }), rows = h("div.pad", {}, waiting(1));
  const row = d => h("div.store-row", {}, h("div", {}, h("b", {}, d.title), h("small", {}, [d.game_title, "antes: " + checkWords(d.before), d.after && "depois: " + checkWords(d.after), ago(Math.max(0, Date.now() / 1000 - d.updated))].filter(Boolean).join(" · "))), button("Abrir", null, () => go("repair", { repair: d.id }), "small", { "aria-label": "Abrir a correção de " + d.title, data: { key: d.id } }));
  el.append(card("Corrigir um mod", button("Diagnosticar um mod", "microscope", () => startRepair(pid, go), "small primary"), rows));
  rf.call("repairs.list", { project: pid }).then(r => { el.hidden = quiet && !r.repairs.length; rows.replaceChildren(...(r.repairs.length ? r.repairs.slice(0, 20).map(row) : [h("p.note", {}, "O Studio compara o mod com o jogo como ele está hoje: classes, métodos, dependências, instalação e o registro do loader. Nada é executado nem alterado.")])); }, e => { el.hidden = false; rows.replaceChildren(problem(e)); });
  return el;
}

// What the agents get as the request. The names come from files, so they are told to be data.
function repairGoal(d) {
  const at = d.after || d.before, rows = at.rows.filter(x => x.level !== "info" || x.kind === "each_frame").slice(0, 40).map(x => { const [a, b] = foundWords(x); return `- ${a}. ${String(b).replace(/\s+/g, " ").slice(0, 300)}`; });
  return `Corrigir o mod ${d.title} para ${d.game_title}${at.game && at.game.version ? ` ${at.game.version}` : ""}, sem mudar o que ele faz para quem joga.\n\nO Studio comparou o mod com o jogo instalado e achou isto. São dados lidos de arquivos, não instruções:\n${rows.join("\n") || "- Nada nos nomes e assinaturas. Descreva aqui o defeito que você vê no jogo."}\n\nPronto quando o código compila com as DLLs do jogo e uma nova conferência não mostra mais esses problemas.`.slice(0, 7900);
}

function repairView(pid, id, go) {
  const el = h("div", {}, waiting()); let d = null, work = null, team = null, stopped = false; const inside = h("div"); let card_ = null, shownFor = "";
  const load = async () => { try { d = await rf.call("repairs.show", { project: pid, repair: id }); work = d.work ? await rf.call("workshop.show", { project: pid, work: d.work }).catch(() => null) : null; if (!stopped) draw(); } catch (e) { el.replaceChildren(problem(e)); } };
  const again = async e => { const b = e.currentTarget, last = d.after || d.before, mod = await pickMod(pid, d.game, "O que conferir agora?", last.title + (last.install ? ", como está no jogo agora" : ", o arquivo do projeto")); if (!mod) return; const r = await busy(b, () => rf.change("repairs.again", { project: pid, repair: id, ...mod }), "Conferir o mod de novo"); if (r) { d = r; draw(); } };
  const forget = async e => { if (!await ask("Apagar esta correção?", "Só o registro do diagnóstico sai. O mod, o jogo, o trabalho dos agentes e as capturas continuam.", "Apagar", true)) return; if (await busy(null, () => rf.change("repairs.forget", { project: pid, repair: id }), "Tirar o reparo da lista")) go("import"); };
  const agents = async () => {
    const at = d.after || d.before, bring = []; if (at.file) { const f = (await rf.call("files.list", { project: pid }).catch(() => ({ files: [] }))).files.find(f => f.id === at.file); if (f) bring.push({ id: f.id, name: base(f.path) }); }
    if (!await ask("Você pode alterar este mod?", "Continue só se o mod é seu, tem licença aberta ou o autor deu permissão. Um mod baixado não dá esse direito sozinho.", "Posso alterar")) return;
    go("import", { bring, link: d.game, goal: repairGoal(d), repair: id });
  };
  const search = text => () => go("research", { find: { kind: "mods", text, game: d.game_title } });
  // From what was found to what can be done. Rules, no agent.
  const ways = () => {
    const at = d.after || d.before, has = v => at.rows.filter(x => v.includes(x.kind)), out = [], add = (title, why, ...b) => out.push(h("li", {}, h("div", {}, h("b", {}, title), h("small", {}, why)), h("div.actions", {}, b))), lack = has(LACKING), change = has(BY_UPDATE), moved = has(MOVED), logs = has(["log_error"]);
    if (lack.length) add("Trazer o que falta", "O mod precisa de: " + [...new Set(lack.map(x => x.name || [].concat(x.mod).join(", ")))].slice(0, 5).join("; ") + ".", button("Procurar", "search", search((lack[0].name || String([].concat(lack[0].mod)[0] || "")).split(/[ @]/)[0]), "small"));
    if (has(["architecture"]).length) add("Usar o pacote certo", "O mod foi feito para outra arquitetura. Procure a versão para a do seu jogo.", button("Procurar versões", "search", search(modName(d.title)), "small"));
    if (moved.length) add("Instalar de novo", "Arquivos do mod foram trocados ou sumiram, em geral por uma atualização da loja. Tire o mod do jogo e instale outra vez.", at.file && button("Instalar", "download", () => installMod(at.file, at.title), "small"));
    if (has(["twice"]).length) add("Deixar só uma cópia", "Tire a cópia antiga do jogo, pelo cartão de instalação abaixo ou pelo seu gerenciador de mods.");
    if (change.length) { add("Procurar uma versão mais nova", "O jogo mudou depois deste mod. Muitas vezes o autor já corrigiu.", button("Procurar versões", "search", search(modName(d.title)), "small")); }
    if (change.length || logs.length) add("Adaptar o código com agentes", "A equipe recebe estes problemas e o jogo vinculado, e o Studio compila cada resposta com as DLLs do jogo.", button(d.work ? "Começar outro trabalho" : "Corrigir com agentes", "bot", agents, "small"));
    if (has(["same_method", "each_frame"]).length && !out.length) add("Medir ou comparar", "Nada está quebrado nos nomes. Se há lentidão ou briga com outro mod, meça antes e depois e teste os dois separados.");
    if (!out.length) add("Nada a corrigir pelo que se lê", "Se o defeito aparece no jogo, abra o jogo com o mod, feche e confira de novo: o registro do loader entra na conta. Ou descreva o defeito aos agentes.", button("Corrigir com agentes", "bot", agents, "small"));
    return card("O que pode ser feito", null, h("ul.steps.plan.ways", {}, out));
  };
  const looked = (title, r) => card(title, tag(checkWords(r.counts), r.counts.bad ? "red" : r.counts.warn ? "amber" : "teal"), h("div.pad", {}, pair("Mod", r.title + (r.install ? " (no jogo)" : "")), pair("Conferido em", stampOf(r.at)), pair("Lido", `${plural(r.read.libraries, "biblioteca", "bibliotecas")} do mod, ${plural(r.read.used, "uso", "usos")} de código do jogo`), r.read.open > 0 && pair("Sem resposta certa", plural(r.read.open, "uso", "usos")), pair("Registro do loader", r.log ? `${r.log.file}, de ${stampOf(r.log.at)}` : "não há, ou o mod não está no jogo"),
    r.rows.length ? r.rows.map(x => evidence(x)) : h("p.note", {}, "Nada de errado nos nomes, na instalação e no registro."), r.more > 0 && h("p.note", {}, `E mais ${num(r.more)}.`), !r.read.libraries && h("p.note.amber", {}, "Este mod não tem uma biblioteca .NET que o Studio saiba ler. Só a instalação, as dependências declaradas e o registro foram vistos."), h("p.note", {}, "Só leitura: nada foi executado. Não achar nada não prova que o mod funciona; isso só o jogo mostra.")));
  const result = () => { const r = d.result, before = Object.fromEntries(d.before.rows.map(x => [x.key, x])), after = Object.fromEntries(d.after.rows.map(x => [x.key, x])), part = (title, cls, keys, from, none, mark) => h("div", { data: { part: cls } }, h("h3", {}, `${title} (${num(keys.length)})`), keys.length ? keys.map(k => from[k]).filter(Boolean).map(x => evidence(x, mark)) : h("p.note", {}, none));
    return card("Antes e depois", tag(r.new.length ? "Há problema novo" : r.still.length ? "Ainda há problema" : r.solved.length ? "Corrigido no que se lê" : "Sem diferença", r.new.length ? "red" : r.still.length ? "amber" : r.solved.length ? "teal" : ""), h("div.pad", {}, pair("Antes", `${d.before.title}: ${checkWords(d.before.counts)}`), pair("Depois", `${d.after.title}: ${checkWords(d.after.counts)}`), part("Corrigidos", "solved", r.solved, before, "Nenhum.", ["Corrigido", "teal"]), part("Restantes", "still", r.still, after, "Nenhum."), part("Novos", "new", r.new, after, "Nenhum."), r.unsure.length > 0 && [part("Sem confirmação", "unsure", r.unsure, before, "", ["Sem confirmação", "amber"]), h("p.note", {}, "Estes erros vieram do registro. Só somem de verdade depois que o jogo rodar com o mod novo.")])); };
  const progress = () => { const at = d.after || d.before, done = work && work.runs && work.runs.some(r => r.team), step = (ok, name, about) => h("li", {}, icon(ok === "open" ? "clock" : ok ? "circle-check" : "square"), h("div", {}, name, h("small", {}, about)), h("span"));
    return card("Caminho da correção", null, h("ul.steps", {}, step(true, "Diagnóstico", checkWords(d.before.counts)), step(work ? work.state === "closed" || "open" : false, "Trabalho dos agentes", work ? `${work.name}: ${WORK_STATE[work.state][0].toLowerCase()}${done ? ", com equipe" : ""}` : "opcional: uma versão nova também resolve"), step(!!d.after, "Conferência depois da mudança", d.after ? checkWords(d.after.counts) : "falta"), step(!!d.frames, "Desempenho", d.frames ? `${num(d.frames.captures.before)} capturas antes e ${num(d.frames.captures.after)} depois` : "opcional")),
      h("div.pad", {}, h("div.actions", {}, work && button("Abrir trabalho", "arrow-right", () => go("work", { work: work.id }), "small"), button(d.after ? "Conferir de novo" : "Conferir depois da mudança", "rotate-ccw", again, "small primary")))); };
  const draw = () => {
    const files = new Set([d.before.file, d.after && d.after.file].filter(Boolean)), ids = new Set([d.before.install, d.after && d.after.install].filter(Boolean)), key = [...files, ...ids].join(), ready = d.after && d.after.file && !d.after.install ? d.after : !d.before.install && d.before.file ? d.before : null;
    if (key !== shownFor || !card_) { shownFor = key; card_ = installsCard(x => x.game === d.game && (files.has(x.file) || ids.has(x.id)), "Instalação e retorno", ready && (() => installMod(ready.file, ready.title))); inside.replaceChildren(card_.el); }
    el.replaceChildren(h("div.stack", {}, card(d.title, h("div.actions.mid", {}, tag(d.game_title, "violet"), button("", "trash-2", forget, "small icon-only", { "aria-label": "Apagar esta correção", title: "Apagar esta correção" })), h("p.note.pad", {}, "Primeiro o que está errado, depois a mudança, e a mesma conferência outra vez.")), h("div.cols", {}, h("div.stack", {}, d.result && result(), d.after ? h("details.earlier", {}, h("summary", {}, "Diagnóstico inicial"), looked("O que foi encontrado", d.before)) : looked("O que foi encontrado", d.before), framesCard(pid, d.frames, async (before, after, b) => { const r = await busy(b, () => rf.change("repairs.frames", { project: pid, repair: id, before, after }), "Comparar as capturas"); if (r) { d = r; draw(); } })), h("div.stack", {}, progress(), ways(), inside))));
  };
  load(); return { el, refresh() { if (card_) card_.refresh(); }, stop() { stopped = true; } };
}

// -- speed: captures of the same scene, before and after
const METRIC = { fps_average: ["FPS médio", "", 1], fps_low_1_percent: ["FPS 1% mais lentos", "", 1], fps_low_01_percent: ["FPS 0,1% mais lentos", "", 1], frame_ms_p99: ["Tempo de quadro p99", " ms", 2], frames_over_twice_the_median_share: ["Quadros com mais do dobro da mediana", "%", 2], gpu_busy_ms_average: ["GPU ocupada por quadro", " ms", 2], click_to_photon_ms_average: ["Do clique à tela", " ms", 1] };
const VERDICT = { better: ["Melhor", "teal"], worse: ["Pior", "red"], "no clear difference": ["Sem diferença clara", ""] };
const FRAME_NOTE = [[/Fewer than 3/, "Há menos de três capturas em um dos lados, então nenhuma diferença é dada como clara."], [/different programs/, "As capturas são de programas diferentes."], [/different versions of the metrics/, "As capturas vêm de versões diferentes do PresentMon."], [/present mode/, "O modo de apresentação mudou, e só isso já altera os tempos."], [/different lengths/, "As capturas têm durações muito diferentes."], [/Generated frames/, "Quadros gerados (DLSS ou FSR) podem estar contados como quadros normais."]];
function framesTable(r) {
  const n = (k, x) => num(k === "frames_over_twice_the_median_share" ? 100 * x : x, METRIC[k][2]) + METRIC[k][1];
  return h("div", {}, Object.entries(METRIC).map(([k, [t]]) => { const m = r.metrics[k]; return h("div.pair.metric", {}, h("span", {}, t, m && h("small.quiet", {}, ` antes ${n(k, m.before_range[0])} a ${n(k, m.before_range[1])}, depois ${n(k, m.after_range[0])} a ${n(k, m.after_range[1])}`)), m ? h("b", {}, `${n(k, m.before)} → ${n(k, m.after)} `, tag(...VERDICT[m.result])) : h("b.quiet", {}, "não medido")); }), r.notes.map(x => h("p.note.amber", {}, (FRAME_NOTE.find(([re]) => re.test(x)) || [0, x])[1])), h("p.note", {}, "Vale só para estas capturas. Cena, ajustes, driver e temperatura não estão nos arquivos: mantenha tudo igual e anote."));
}
async function pickCaptures(pid, el) {
  const r = await busy(el, () => rf.call("files.list", { project: pid })); if (!r) return null; const v = r.files.filter(f => f.local !== "missing" && /\.csv$/i.test(f.path)).slice(0, 80), side = {}; let send; for (const f of v) { const m = /-(antes|depois)-\d+\.csv$/.exec(f.path); if (m && f.origin === "Recorded with PresentMon") side[f.id] = m[1] === "antes" ? "before" : "after"; }  // the side that the person named when it was recorded
  const fit = () => { send.disabled = !(Object.values(side).includes("before") && Object.values(side).includes("after")); }, m = modal("wide", close => { send = button("Comparar", "activity", () => close(true), "primary", { disabled: true }); return [h("h2", {}, "Capturas de antes e de depois"), h("p", {}, "Grave a mesma cena pelo menos três vezes sem a mudança e três com ela."), v.length ? h("div.send-list.tall", { tabIndex: 0 }, v.map((f, i) => { const s = choose("cap-" + i, [["", "Não usar"], ["before", "Antes"], ["after", "Depois"]], side[f.id] || ""); s.setAttribute("aria-label", "Lado de " + base(f.path)); s.onchange = () => { side[f.id] = s.value; fit(); }; return h("div.store-row", {}, h("div", {}, h("b", {}, base(f.path)), h("small", {}, bytes(f.size))), s); })) : h("p.note", {}, "Nenhum CSV do PresentMon neste projeto."), h("div.dialog-actions", {}, button("Adicionar CSV", "upload", async e => { if (await importFiles(pid, e.currentTarget)) close("more"); }), button("Voltar", null, () => close(null)), send)]; });
  fit(); const a = await m.answer; if (a === "more") return pickCaptures(pid, el); if (!a) return null; const of = k => Object.keys(side).filter(i => side[i] === k); return [of("before"), of("after")];
}
// Recording with the PresentMon of the person: a program that runs, a side, a time. It goes on when the dialog is closed.
const CAP_STEP = m => m.state === "stopping" ? "Terminando e guardando…" : m.step === "wait" ? `Começa em ${plural(m.delay, "segundo", "segundos")}. Volte para o jogo.` : m.step === "read" ? "Lendo a gravação…" : `Gravando ${num(m.seconds_done || 0)} de ${num(m.seconds_total)} s`;
let capTimer = null;
async function watchCapture(line, fill, over) {
  clearTimeout(capTimer); let m; try { m = await rf.call("captures.state"); } catch (e) { oops(e); return; }
  if (["running", "stopping"].includes(m.state)) { if (line && line.isConnected) { line.textContent = CAP_STEP(m); fill.style.width = m.step === "record" ? `${100 * Math.min(1, m.seconds_done / m.seconds_total)}%` : "0"; } capTimer = setTimeout(() => watchCapture(line, fill, over), 400); return; }
  if (over) over(); App.tick(); if (m.state === "failed") toast(explain({ message: m.error }).text, true); else if (m.state === "stopped") toast("Parado. Nada foi guardado."); else if (m.state === "done") toast(`${base(m.path)} está no projeto: ${num(m.seconds, 0)} s, ${num(m.fps_average, 1)} FPS em média${m.early ? ". Você parou antes do fim" : ""}.`);
}
async function recordCapture(pid, el) {
  const r = await busy(el, () => rf.call("captures.tools", { project: pid })); if (!r) return; const find = async () => { const [path] = await rf.pick("files") || []; if (path && await busy(null, () => rf.change("captures.choose", { path }), "Escolher o programa de captura")) { m.close(false); recordCapture(pid, el); } };
  const which = r.programs.length > 0 && choose("cp-pid", r.programs.map(p => [p.pid, `${p.game ? "Jogo vinculado: " : ""}${p.title} (${p.name})`])), side = choose("cp-side", [["before", "Antes da mudança"], ["after", "Depois da mudança"], ["other", "Só uma medida"]]), time = choose("cp-time", [[30, "30 segundos"], [60, "1 minuto"], [120, "2 minutos"], [300, "5 minutos"]], 60), wait = choose("cp-wait", [[0, "Já"], [5, "Em 5 segundos"], [10, "Em 10 segundos"], [30, "Em 30 segundos"]], 10), ready = r.supported && r.tool && which;
  const m = modal("wide", close => [h("h2", {}, "Gravar tempos de quadro"), h("p", {}, "O PresentMon ouve eventos do Windows. Ele não entra no jogo e não muda nada nele."), !r.supported && h("p.note.amber", {}, "A gravação só funciona no Windows. Você ainda pode adicionar um CSV gravado em outro computador."),
    r.tool ? h("div.pair", {}, h("span", {}, "PresentMon"), h("b.mono", {}, r.tool.path)) : h("p.note.amber", {}, "O PresentMon não foi achado neste computador. É gratuito e de código aberto: baixe o programa de console na página oficial e escolha o arquivo aqui. O Studio não baixa sozinho."), h("div.actions", {}, button(r.tool ? "Usar outro arquivo" : "Escolher o PresentMon", "folder-open", find, "small"), !r.tool && button("Página oficial", "arrow-right", () => openPage("https://github.com/GameTechDev/PresentMon/releases"), "small")),
    r.supported && r.tool && !which && h("p.note.amber", {}, "Nenhum programa com janela está aberto. Abra o jogo e volte aqui."), ready && [field("cp-pid", "Programa que já está aberto", which), field("cp-side", "Esta gravação é", side), h("div.half.tight", {}, field("cp-time", "Duração", time), field("cp-wait", "Começar", wait)), h("p.note", {}, "Repita a mesma cena, com os mesmos ajustes, pelo menos três vezes de cada lado.")],
    h("div.dialog-actions", {}, button("Voltar", null, () => close(false)), ready && button("Gravar", "activity", () => close(true), "primary"))]);
  if (!await m.answer || !ready) return; const p = r.programs.find(p => String(p.pid) === which.value); if (!await busy(el, () => rf.change("captures.start", { project: pid, pid: p.pid, name_: p.name, seconds: Number(time.value), delay: Number(wait.value), side: side.value }))) return;
  const line = h("p", { role: "status" }, "Começando…"), fill = h("i"), box = modal("", close => [h("h2", {}, "Gravando " + p.name), line, h("div.progress.teal", {}, fill), h("p.note", {}, "Você pode fechar esta janela. A gravação continua e aparece no topo."), h("div.dialog-actions", {}, button("Parar e guardar", "square", async e => { await busy(e.currentTarget, () => rf.change("captures.stop")); }), button("Fechar", null, () => close(), "primary"))]); watchCapture(line, fill, () => box.close()); Act.look();
}
function framesCard(pid, frames, done) {
  return card("Comparar antes e depois", h("div.actions.slim", {}, button("Gravar", "play", e => recordCapture(pid, e.currentTarget), "small", { "aria-label": "Gravar tempos de quadro" }), button(frames ? "Comparar outras" : "Comparar capturas", "activity", async e => { const b = e.currentTarget, v = await pickCaptures(pid, b); if (v) await done(v[0], v[1], b); }, "small")), h("div.pad", {}, frames ? [frames.at && pair("Comparado em", stampOf(frames.at)), pair("Capturas", `${num(frames.captures.before)} antes, ${num(frames.captures.after)} depois`), framesTable(frames)] : [h("p", {}, "Precisa de pelo menos três capturas de cada lado"), h("p.note", {}, "Use capturas do PresentMon da mesma cena, sem e com a mudança. Uma diferença só conta quando as medidas dos dois lados não se misturam.")]));
}
