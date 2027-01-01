"use strict";
// The way from a file to what is known about it, for Engenharia reversa and Android: what it is, which analysis fits and why, what was found, evidence, report.
const MANAGED = { true: "Sim", false: "Não", null: "Desconhecido" };
const EVIDENCE_KIND = { observed: ["Observado", "Está nos dados que o Studio leu."], inferred: ["Inferido", "Você concluiu isso a partir do que leu."], hypothesis: ["Hipótese", "É um palpite. Falta confirmar."], todo: ["Pendente", "Algo a verificar depois."] };
const ANALYSIS_STATE = { ready: ["Pronta", "teal"], missing: ["Falta algo", "amber"], done: ["Já feita", "teal"], queued: ["Na fila", "amber"], running: ["Executando", "teal"], cancelling: ["Cancelando", "amber"], not_possible: ["Não cabe", ""] };
const guideStep = (n, title, ...rest) => h("div.guide-step", {}, h("h3", {}, h("span.nr", {}, n), title), ...rest);

// The state of one analysis now: the queue on the screen first, then what the engine said. Several jobs can read one file; the engine names the one that counts.
const ACTIVE_ = ["queued", "running", "cancelling"], STOPPED = { cancelled: ["Cancelada por você", ""], failed: ["A última tentativa falhou", "red"] };
const jobOf = (pid, t) => t.task_id && S.jobs && S.jobs.jobs.find(x => x.project === pid && x.job_id === t.task_id), analysisState = (pid, t) => { const j = jobOf(pid, t); return j && ANALYSIS_STATE[j.state] ? j.state : t.status; };
// What was asked for and what became of it, in one line. It never says anything about the file: that is another promise.
function workLine(pid, v) {
  const n = {}; for (const t of v) { const s = analysisState(pid, t), k = ["ready", "missing"].includes(s) ? t.last || "none" : s; n[k] = (n[k] || 0) + 1; } const some = [["running", "em execução", "em execução"], ["queued", "na fila", "na fila"], ["cancelling", "sendo cancelada", "sendo canceladas"], ["done", "concluída", "concluídas"], ["cancelled", "cancelada por você", "canceladas por você"], ["failed", "falhou", "falharam"], ["none", "não iniciada", "não iniciadas"]].filter(([k]) => n[k]);
  return !v.length ? "" : some.length === 1 && n.none ? "Nenhuma análise foi iniciada." : "Análises: " + some.map(([k, one, many]) => `${num(n[k])} ${n[k] === 1 ? one : many}`).join(", ") + ".";
}
const SAFE = pid => (project(pid) || {}).mode === "local" ? "O arquivo não sai deste computador." : "O arquivo só vai para um worker na nuvem depois que você aprova a lista de envio.";
// Several analyses at once, or one. Says how many really began: a job that was there already is not a new one.
async function startAnalyses(el, pid, v) {
  let fresh = 0, there = 0; for (const t of v) { const r = await startJob(el, { project: pid, type: t.job, files: [t.file], params: t.params }); if (!r) break; r.status === "unchanged" ? there++ : fresh++; }
  if (!fresh && !there) return false; const p = project(pid); if (p && p.mode !== "cloud") await busy(el, () => rf.change("workers.start", { project: pid }));
  toast(fresh ? `${plural(fresh, "análise entrou na fila", "análises entraram na fila")}. O que for achado entra no índice.` : "Esta análise já existe. Nada foi repetido."); return true;
}

// Analyses of one file, with the tool, the reason, the state and the progress. again() is called when one was started.
function analysisRow(pid, t, again) {
  const [name] = TYPES[t.job] || [t.job], j = jobOf(pid, t), state = analysisState(pid, t), idle = ["ready", "missing"].includes(state), s = j && j.state === "running" ? share(j) : null, tool = t.tool;
  const run = async e => { if (!await startAnalyses(e.currentTarget, pid, [t])) return; await App.tick(); again(); };
  // Another computer of the project can have what is missing here.
  const wait = async e => { const el = e.currentTarget; if (!await ask(name, "Falta algo neste computador: " + t.reasons.map(lacks).join(", ") + ". A tarefa fica na fila até um worker que tenha isso.", "Adicionar à fila")) return; if (await startJob(el, { project: pid, type: t.job, files: [t.file], params: t.params })) { toast("Tarefa adicionada à fila."); await App.tick(); again(); } };
  return h("div.store-row", { data: { key: t.job } }, h("div", {}, h("b", {}, name), " ", tag(...(state === "ready" && t.last ? STOPPED[t.last] : ANALYSIS_STATE[state])), state === "missing" && t.last && [" ", tag(...STOPPED[t.last])], t.on && state === "ready" && [" ", tag("Recomendada", "violet")], h("small", {}, (tool ? `${tool.name}${tool.version ? " " + tool.version : ""}${tool.state === "works" ? ", testado aqui" : tool.state === "failed" ? ", o teste falhou" : ""}. ` : "Leitor do próprio ReverseForge. ") + whyText(t.why).replace(/^./, c => c.toUpperCase()) + "."), t.reasons.length > 0 && state === "missing" && h("small.amber", {}, t.reasons.map(lacks).join(", ")), s != null && h("div.progress.teal", { role: "progressbar", "aria-label": "Progresso de " + name, "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": Math.round(s * 100) }, h("i", { style: `width:${Math.round(s * 100)}%` }))),
    h("div.actions", {}, state === "missing" ? [t.task && button("Preparar", "settings", () => setupDialog(t.task), "small", { "aria-label": "Preparar " + name }), button("Deixar na fila", null, wait, "small ghost", { "aria-label": "Deixar na fila: " + name })] : state === "done" || ACTIVE_.includes(state) ? t.task_id && button("Ver tarefa", "list-checks", () => openJob(pid, t.task_id), "small", { "aria-label": "Ver tarefa: " + name }) : state === "ready" && button(t.last ? "Continuar" : "Executar", "play", run, "small" + (t.on ? " primary" : ""), { "aria-label": "Executar " + name })));
}
// watched: the tasks on the screen. moved: every job of these kinds in the project, because one can begin, go on or end on another page.
// jobs: the queue as it was when an answer was asked for, so that what happened meanwhile is not missed.
const moved = (pid, v, jobs = S.jobs) => (jobs ? jobs.jobs : []).filter(j => j.project === pid && v.some(t => t.job === j.type)).map(j => [j.job_id, j.state]);
// Whether the plan is read again because the queue says something else. The list of the queue can be older than the plan, and then become right with
// the same words: so each newer list counts, a few times for the same difference, and one that stays does not ask for ever.
const asksAgain = () => { let odd = "", seen = null, n = 0; return other => { if (other !== odd) { odd = other; seen = null; n = 0; } if (!other || S.jobs === seen || n > 4) return false; seen = S.jobs; n++; return true; }; };
// Tasks of which the queue says something else than the answer on the screen: stopped, repeated and stopped again between two looks is no change of the queue.
const differs = (pid, v) => v.filter(t => { const j = jobOf(pid, t); return j && j.state !== (t.last || t.status); }).map(t => [t.task_id, jobOf(pid, t).state]).join();
const watched = (pid, v) => (S.jobs ? S.jobs.jobs : []).filter(j => j.project === pid && v.some(t => t.task_id === j.job_id)).map(j => [j.job_id, j.state, j.progress]);

// All steps of one file. facts(r) draws what the file is; the page decides. Returns {el, open(file), refresh()}.
function guidePane(idle, facts, onfacts, where = "abaixo") {
  const el = h("div", {}, idle()); let file = null, data = null, turn = 0, was = "", states = "", ended = 0, had = 0, left = 0; const again = asksAgain();
  // A task is done a moment before its result is in the index, and the queue says nothing more then: the next few looks ask again.
  const late = r => { const n = r.analyses.filter(t => t.status === "done").length; if (n > ended) { left = 6; had = data ? data.runs.length : 0; } ended = n; if (r.runs.length > had) left = 0; };
  const draw = () => { const pid = S.current, now = JSON.stringify([pid, file, data, watched(pid, data.analyses)]); if (now === was) return; was = now;
    live(el, now, () => h("div.pad", {}, guideStep(1, "O que é este arquivo", tag("Observado no arquivo", "teal"), facts(data.facts, data)), guideStep(2, "Escolha a análise", data.analyses.length ? data.analyses.map(t => analysisRow(pid, { ...t, file }, load)) : h("p.note", {}, "O Studio não reconhece este formato, então não oferece uma análise."), data.analyses.length > 0 && h("p.note", { role: "status", data: { part: "work" } }, workLine(pid, data.analyses)), h("p.note", {}, "O programa nunca é executado. As análises só leem o arquivo.")), data.others.length > 0 && data.others.map(otherRow),
      guideStep(3, "Leia, anote e gere o relatório", h("p.note", {}, data.runs.length ? `O que foi achado está no índice ${where}. Abra um item para guardar uma evidência ou perguntar a um agente.` : `Quando uma análise termina, o resultado entra sozinho no índice ${where}.`), h("div.actions", {}, data.runs.length > 0 && button("Ver no índice", "search", () => onfacts(data), "small"), button("Gerar relatório", "file", e => makeReport(pid, file, e.currentTarget), "small")))));
  };
  const load = async () => { const mine = ++turn, pid = S.current, then = S.jobs; try { const r = await rf.call("guide.steps", { project: pid, file }); if (mine !== turn) return; late(r); data = r; states = JSON.stringify(moved(pid, r.analyses, then)); draw(); } catch (e) { if (mine === turn) { el._was = null; was = ""; el.replaceChildren(problem(e)); } } };
  return { el, open(f) { file = f.id; data = null; was = states = ""; ended = had = left = 0; el._was = null; el.replaceChildren(waiting()); load(); }, close() { turn++; file = data = null; was = ""; el._was = null; el.replaceChildren(idle()); },
    refresh() { if (!data) return; const now = JSON.stringify(moved(S.current, data.analyses)); const fresh = again(differs(S.current, data.analyses)); if (states && now !== states || fresh) load(); else if (left > 0) { left--; load(); } states = now; draw(); } };
}
async function makeReport(pid, file, el) {
  const r = await busy(el, () => rf.change("guide.report", { project: pid, file })); if (!r) return; App.tick();
  modal("wide", close => [h("h2", {}, "Relatório guardado no projeto"), h("p.mono", {}, r.path), h("pre.log", { tabIndex: 0 }, r.text), h("div.dialog-actions", {}, button("Copiar", "copy", () => copyText(r.text)), button("Abrir pasta", "folder-open", () => openPlace(pid, { file: r.id, reveal: true })), button("Fechar", null, () => close(), "primary"))]);
}
// A note about one entry. Observed, inferred and hypothesis stay apart everywhere: here, in the report and for the agents.
async function keepEvidence(pid, r, done) {
  const kind = choose("ev-kind", Object.entries(EVIDENCE_KIND).map(([k, [t]]) => [k, t])), what = h("p.note", {}, EVIDENCE_KIND.observed[1]), t = longText("ev-text", 3, (r.say || "").slice(0, 500), "O que este trecho mostra?"), count = h("small.count", { role: "status" }), size = () => { count.textContent = `${t.value.length} de 500`; }; t.maxLength = 500; t.addEventListener("input", size); size(); kind.onchange = () => { what.textContent = EVIDENCE_KIND[kind.value][1]; };
  const m = modal("", close => [h("h2", {}, "Guardar como evidência"), h("p.mono", {}, entryName(r)), h("p.note", {}, ["De onde veio: " + (r.program || "programa " + r.binary), `item ${r.id}`, `análise ${r.run.slice(0, 8)}`].join(" · ")), field("ev-kind", "Tipo", kind), what, field("ev-text", "Texto, até 500 letras", t), count, r.say && h("p.note", {}, "O texto é uma sugestão, tirada do que o Studio leu. Mude como quiser."), h("p.note", {}, "Fica ligada a este item do índice. Os agentes deste projeto recebem o texto em novas conversas."), h("div.dialog-actions", {}, button("Voltar", null, () => close()), button("Guardar", "check", async e => { const v = t.value.trim().replace(/\s+/g, " "); if (!v) return t.focus(); const n = await busy(e.currentTarget, () => rf.change("notes.add", { project: pid, kind: kind.value, text: v, entry: r.id, binary: r.binary, run: r.run })); if (n) { m.close(); toast("Evidência guardada."); if (done) done(n.id); } }, "primary"))]);
  t.focus();
}
// Only this excerpt goes along, and only when the person sends the message.
const PART = 4000;
function askAgent(pid, r) {
  const part = r.text.slice(0, PART); toChat(pid, `Explique o que este trecho faz e separe o que está no código do que é hipótese.\n\n${KIND_OF[r.kind] || r.kind}: ${r.name} (item ${r.id} do índice, programa ${r.binary}, análise ${r.run})\n\n${part}${r.text.length > PART || r.next_offset ? "\n[trecho cortado; o resto está no índice]" : ""}`);
}
function toChat(pid, text) {
  App.say = text; try { sessionStorage.setItem("chat-alone", "0"); sessionStorage.removeItem("chat-" + pid); } catch { /* storage can be off */ } App.go("chat");
}
// What the records of the project answer by themselves. Each row names its place, and what is missing is said.
const LIMIT_SAID = { ai: "sem IA", internet: "sem internet", files: "sem consultar arquivos", run: "sem executar nada", change: "sem alterar nada" }, limitsOf = v => v.map(k => LIMIT_SAID[k]).join(", ");
const RECORD_KIND = { decision: "Decisão", observed: "Observado", inferred: "Inferido", hypothesis: "Hipótese", todo: "Pendente" }, WAIT_KIND = { accepted: "", proposed: "que esperam a sua decisão", dropped: "que você tirou" };
function recordsView(r) {
  const here = r.rows.length, quoted = v => v.map(x => `“${x}”`).join(", "), more = here < r.total && h("p.note", {}, `Mostrando ${num(here)} de ${num(r.total)}.`), ignored = r.unread.length > 0 && h("p.note.amber", {}, `Não entendi ${quoted(r.unread)}. A lista não foi filtrada por isso.`);
  if (r.about === "files") return [r.total ? h("p", {}, `${plural(r.total, "arquivo", "arquivos")} no projeto${r.names.length ? " com " + quoted(r.names) + " no nome" : ""}.`) : h("p", {}, "Nenhum arquivo do projeto corresponde."), r.rows.map(x => h("div.store-row", {}, h("div", {}, h("b.mono", {}, x.name), h("small", {}, [bytes(x.bytes), x.missing && "não está neste computador", x.id].filter(Boolean).join(" · "))))), more];
  if (r.about === "jobs") return [h("p", {}, r.total ? `${plural(r.total, "tarefa", "tarefas")} na fila deste projeto${r.state ? " com o estado pedido" : ""}.` : "Nenhuma tarefa da fila deste projeto corresponde."), r.rows.map(x => h("div.store-row", {}, h("div", {}, h("b", {}, (TYPES[x.type] || [x.type])[0]), " ", tag(...(STATES[x.state] || ["Sem resposta do worker", "amber"])), h("small", {}, [x.error, x.job].filter(Boolean).join(" · "))))), more];
  const same = new Set(r.several.flat()), place = x => x.place === "none" ? "A anotação não diz o arquivo nem a função." : [x.name && "em " + x.name, x.program ? "arquivo " + x.program : "o arquivo não está mais no projeto", "item " + x.entry, "índice " + x.index.slice(0, 12), x.run && "execução " + x.run.slice(0, 12)].filter(Boolean).join(" · ") + (x.place === "gone" ? ". Este trecho não está mais no índice." : "");
  return [h("p", {}, r.total ? `${plural(r.total, "anotação", "anotações")}${WAIT_KIND[r.state] ? " " + WAIT_KIND[r.state] : ""}${r.names.length ? " com " + quoted(r.names) : ""}.` : r.names.length && r.of ? `Nenhuma anotação cita ${quoted(r.names)}. O projeto tem ${plural(r.of, "outra", "outras")} do mesmo tipo.` : "Este projeto ainda não tem anotações deste tipo."),
    r.rows.map(x => h("div.store-row", {}, h("div", {}, tag(RECORD_KIND[x.kind], x.kind === "observed" ? "teal" : x.kind === "hypothesis" ? "amber" : "violet"), " ", x.text, h("small", {}, place(x)), same.has(x.id) && h("small", {}, "Há mais de uma anotação sobre este trecho. Confira se elas concordam.")), x.place === "ok" ? h("div.actions", {}, button("Ver", "search", () => showEntry(x), "small", { "aria-label": "Ver o trecho: " + x.text.slice(0, 60) })) : "")),
    more, ignored, r.waiting > 0 && h("p.note", {}, `${plural(r.waiting, "outra anotação proposta por um agente espera", "outras anotações propostas por agentes esperam")} a sua decisão e não ${r.waiting === 1 ? "entra" : "entram"} aqui.`)];
}
const showEntry = x => { const m = $("dialog[open]"); if (m) m.close(); App.go("reverse"); if (App.openEntry) App.openEntry(x.entry, x.index, x.run); };
// changed() tells the page that there is one more, or one less.
function evidenceCard(changed) {
  const el = h("div.pad", {}, waiting(1)); let pid = null;
  const load = async fresh => { const mine = pid; if (!mine) return; try { const { notes } = await rf.call("notes.list", { project: mine }); if (mine !== pid) return; live(el, notes, draw); if (typeof fresh === "string") { const row = $$("[data-key]", el).find(x => x.dataset.key === fresh); if (row) { row.classList.add("fresh"); row.scrollIntoView({ block: "nearest" }); row.focus({ preventScroll: true }); } if (changed) changed(); } } catch (e) { if (mine === pid) { el._was = null; el.replaceChildren(problem(e)); } } };
  const set = (n, state) => async e => { if (state === "dropped" && n.state === "accepted" && !await ask("Tirar esta evidência?", `“${n.text}” sai da lista, do relatório e das novas conversas com agentes. O programa e a análise não mudam.`, "Tirar", true)) return; if (await busy(e.currentTarget, () => rf.change("notes.decide", { project: pid, note: n.id, state }))) { await load(); if (changed) changed(); } };
  const draw = v => { const mine = v.filter(n => n.state !== "dropped" && EVIDENCE_KIND[n.kind]); return mine.length ? Object.entries(EVIDENCE_KIND).map(([k, [t]]) => { const rows = mine.filter(n => n.kind === k); return rows.length > 0 && [h("h3", {}, `${t} (${num(rows.length)})`), rows.slice(0, 100).map(n => h("div.store-row", { tabIndex: -1, data: { key: n.id } }, h("div", {}, n.text, h("small", {}, [n.source && n.source.name && "em " + n.source.name, n.by !== "person" && `proposta do ${PROVIDERS[n.by] || "agente"}`, n.state === "proposed" && "espera a sua decisão"].filter(Boolean).join(" · "))), h("div.actions", {}, n.source && n.source.entry && App.openEntry && button("Ver", "search", () => App.openEntry(n.source.entry, n.source.index, n.source.run), "small", { "aria-label": "Ver o trecho: " + n.text.slice(0, 60) }), n.state === "proposed" && button("Aceitar", null, set(n, "accepted"), "small"), button("Tirar", null, set(n, "dropped"), "small", { "aria-label": "Tirar: " + n.text.slice(0, 60) }))))]; }) : h("p.note", {}, "Nada anotado ainda. Abra um item do índice e use Guardar como evidência. O que é fato e o que é palpite ficam separados."); };
  return { el: card("Evidências", null, el), load, refresh() { if (pid !== S.current) { pid = S.current; el._was = null; if (pid) load(); else el.replaceChildren(noProject()); } } };
}
