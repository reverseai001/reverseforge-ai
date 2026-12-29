"use strict";
// What a person can do with a file or a result, on every page: open, find, copy out, remove. The engine names the paths.
const STAYS = { in_use: "Uma tarefa na fila ou em execução usa este arquivo.", pinned: "Está protegido.", date: "Está marcado para ser guardado até uma data.", task: "Uma tarefa de colaboração usa este arquivo como registro.", stored: "Já não está neste computador. A cópia guardada no armazenamento do projeto continua.", only_copy: "Foi registrado no lugar onde estava, então pode ser o único. Apague pelo Explorer, se quiser.", changed: "Foi alterado ou há arquivos seus junto. O Studio só exclui o que ele mesmo criou ou copiou.", open: "Está aberto em outro programa. Feche-o e tente de novo.", not_imported: "Faz parte de um resultado. Exclua o resultado inteiro.", missing: "Este resultado não está neste computador.", damaged: "O registro deste resultado está danificado." };
const EXPLORER = /Win/.test(navigator.platform) ? "Mostrar no Explorer" : "Mostrar na pasta";
const shape = f => [f.picture ? `${f.picture.width}×${f.picture.height}` : null, f.picture ? f.picture.format : (/\.([^./\\]+)$/.exec(f.path) || [, "arquivo"])[1].toUpperCase(), bytes(f.size)].filter(Boolean).join(" · ");
const DEVICE = { gpu: "GPU", cpu: "CPU" };
const worked = u => u && u.runs.length ? [...new Set(u.runs.map(r => r.device ? DEVICE[r.device] + (r.name ? " · " + r.name : "") : "não registrado"))].join(" e ") : null;

// What was asked for, in words. What has no effect with this method is left out; the log keeps the names of the engine.
const PARAM = { name: ["Nome da DLL", v => v], class: ["Tipo de textura", v => (CLASSES[v] || v)], scale: ["Escala", v => v === 1 ? "1×, só converter" : v + "×"], backend: ["Método", v => METHOD[v] || v], format: ["Formato de saída", v => v === "png" ? "PNG" : "DDS " + v.toUpperCase()], edges: ["Bordas", v => ({ mirror: "Textura comum", wrap: "Textura que se repete" })[v] || v], device: ["Onde calcular", v => ({ auto: "Automático", gpu: "GPU", cpu: "CPU" })[v] || v],
  model: ["Modelo de IA", v => MODEL[v] || v], tones: ["Cores", v => ({ source: "Manter as do original", model: "Como o modelo as faz" })[v] || v], precision: ["Precisão do cálculo", v => PRECISION[v] || v], tile: ["Tamanho de cada parte", v => v ? v + " px" : "Automático"], memory_percent: ["Memória da placa que pode usar", v => v + "%"], header: ["Cabeçalho DDS", v => v === "auto" ? "Automático" : v.toUpperCase()], encoder: ["Compressor", v => v], mipmaps: ["Mipmaps", v => v ? "Sim" : "Não"], max_functions: ["Máximo de funções", v => num(v)], max_types: ["Máximo de tipos", v => num(v)] };
const METHOD = { realesrgan: "IA · Real-ESRGAN", lanczos: "Clássico · Lanczos" }, MODEL = { x4plus: "Real-ESRGAN x4plus", x2plus: "Real-ESRGAN x2plus", RealESRGAN_x4plus: "Real-ESRGAN x4plus", RealESRGAN_x2plus: "Real-ESRGAN x2plus" }, PRECISION = { fp32: "32 bits", fp16: "16 bits" };
const applies = (k, p) => ["model", "tones", "tile", "memory_percent", "device"].includes(k) ? p.backend !== "lanczos" && !(k === "memory_percent" && p.device === "cpu") : k === "precision" ? p.backend !== "lanczos" && p.device !== "cpu" : ["header", "encoder", "mipmaps"].includes(k) ? !!p.format && p.format !== "png" && !(k === "encoder" && p.format !== "bc7") : k === "edges" ? p.scale !== 1 : true;
const askedRows = j => Object.entries(PARAM).filter(([k]) => k in j.params && (applies(k, j.params) || (k === "device" && j.params.device === "gpu"))).map(([k, [t, f]]) => [t, f(j.params[k])]).concat(Object.entries(j.params).filter(([k]) => !PARAM[k]).map(([k, v]) => [k, String(v)]));
// What really happened, from the receipts of the results.
const usedRows = j => { const u = j.used, all = f => [...new Set(u.runs.map(f).filter(Boolean))].join(" e "), px = v => v.join("×"), z = u.sizes || []; return [["Método", all(r => METHOD[r.method] || r.method)], ["Modelo de IA", all(r => r.model && (MODEL[r.model] || r.model))], ["Calculado em", worked(u)], ["Precisão do cálculo", all(r => r.precision && (PRECISION[r.precision] || r.precision))], ["Resolução final", z.length === 1 ? `${px(z[0].from)} → ${px(z[0].to)}` : z.length ? z.slice(0, 3).map(x => `${px(x.from)} → ${px(x.to)}`).join(", ") + (z.length > 3 ? " e outras" : "") : null], ["Duração", num(u.seconds, 1) + " s"]].filter(x => x[1]); };

// A small menu at the pointer, or below the button that opened it. rows: [text, icon, action, danger], null for a line.
let openMenu = null;
function menu(e, about, rows) {
  e.preventDefault(); e.stopPropagation(); if (openMenu) openMenu(); const from = e.currentTarget, back = document.activeElement, r = from.getBoundingClientRect(), mouse = e.type === "contextmenu" && (e.clientX || e.clientY);
  const el = h("div.popup", { role: "menu", "aria-label": about ? about[0] : "Ações" }, about && h("div.popup-about", {}, h("b", {}, about[0]), about.slice(1).filter(Boolean).map(t => h("small", {}, t))), rows.map(x => x ? h("button.ghost", { type: "button", role: "menuitem", class: x[3] ? "danger" : "", onclick: () => { close(); x[2](); } }, icon(x[1]), x[0]) : h("hr")));
  const close = () => { if (openMenu !== close) return; openMenu = null; el.remove(); for (const [t, n, f] of on) t.removeEventListener(n, f, true); if (back && back.isConnected) back.focus({ preventScroll: true }); };
  const key = k => { const v = $$("button", el), i = v.indexOf(document.activeElement); if (k.key === "Escape" || k.key === "Tab") close(); else if (k.key === "ArrowDown") v[(i + 1) % v.length].focus(); else if (k.key === "ArrowUp") v[(i - 1 + v.length) % v.length].focus(); else return; k.preventDefault(); k.stopPropagation(); };
  const on = [[document, "pointerdown", x => { if (!el.contains(x.target)) close(); }], [document, "keydown", key], [document, "scroll", () => { const n = from.getBoundingClientRect(); if (Math.abs(n.top - r.top) + Math.abs(n.left - r.left) > 4) close(); }], [window, "resize", () => close()], [window, "blur", x => { if (x.target === window) close(); }]];
  (from.closest("dialog") || document.body).append(el); openMenu = close; for (const [t, n, f] of on) t.addEventListener(n, f, true);
  const x = mouse ? e.clientX : r.left, y = mouse ? e.clientY : r.bottom + 4; el.style.left = Math.max(8, Math.min(x, innerWidth - el.offsetWidth - 8)) + "px"; el.style.top = Math.max(8, Math.min(y, innerHeight - el.offsetHeight - 8)) + "px"; $("button", el).focus({ preventScroll: true });
}
const openPlace = (pid, what = {}) => busy(null, () => rf.call("places.open", { project: pid, ...what }));
async function copyPath(path) { try { await navigator.clipboard.writeText(path); toast("Caminho copiado."); } catch { toast(path, true); } }

// The list comes from the engine, and only this list is approved. Returns the IDs that are gone, or null.
async function removeDialog(pid, files, results, named = {}) {
  const want = { project: pid, ...(files.length ? { files } : {}), ...(results.length ? { results } : {}) }, p = await busy(null, () => rf.call("files.remove-plan", want)); if (!p) return null;
  const name = x => named[x.id] || (x.id[0] === "J" ? "Resultado " + x.id.slice(2, 8) : base(x.path)), list = v => h("div.send-list", { tabIndex: 0 }, v.slice(0, 200).map(x => h("div.store-row", {}, h("div", {}, name(x), h("small", {}, x.reason ? STAYS[x.reason] || x.reason : bytes(x.size) + (x.stored ? " · a cópia guardada no armazenamento continua" : ""))))));
  const kept = p.kept.length > 0 && [h("h3", {}, p.remove.length ? "Ficam no projeto" : "Não podem ser excluídos agora"), list(p.kept)];
  if (!p.remove.length) { await modal("", close => [h("h2", {}, "Nada foi excluído"), kept, h("div.dialog-actions", {}, button("Fechar", null, () => close(), "primary"))]).answer; return null; }
  const n = p.remove.length, only = results.length === 0, title = only ? n === 1 ? `Excluir ${name(p.remove[0])} do projeto?` : `Excluir ${n} arquivos do projeto?` : n === 1 ? "Excluir este resultado?" : `Excluir ${n} itens do projeto?`;
  const text = only ? "Só a cópia dentro do projeto é excluída. O arquivo de onde ela veio não muda. Resultados já prontos continuam. A cópia não vai para a Lixeira." : "Os arquivos gerados são excluídos e não vão para a Lixeira. Os originais e as cópias no Google Drive não mudam. A tarefa continua no histórico e pode ser feita de novo.";
  if (!await modal("", close => [h("h2", {}, title), h("p", {}, text), (n > 1 || !only) && list(p.remove), kept, h("div.dialog-actions", {}, button("Voltar", null, () => close(false)), button(`Excluir e liberar ${bytes(p.bytes)}`, "trash-2", () => close(true), "danger"))]).answer) return null;
  const r = await busy(null, () => rf.change("files.remove", { ...want, approve: p.approve })); if (!r) { App.tick(); return null; }
  const after = r.kept.filter(x => !p.kept.some(y => y.id === x.id)); toast(`${plural(r.removed.length, "item excluído", "itens excluídos")} · ${bytes(r.bytes)} liberados.` + (after.length ? ` ${plural(after.length, "item ficou", "itens ficaram")}: ${STAYS[after[0].reason] || after[0].reason}` : r.left ? " Um arquivo ainda está aberto em outro programa; o resto sai na próxima exclusão." : ""), after.length > 0 || r.left > 0);
  await App.tick(); return r.removed.map(x => x.id);
}

// Copies result files into a folder of the person, one at a time, so that it can be stopped. items: [{job, output}]
async function exportFiles(pid, items) {
  if (!items.length) { toast("Não há arquivos para exportar.", true); return; } const [folder] = await rf.pick("folder") || []; if (!folder) return;
  let stop = false, done = 0, same = 0, m = null; const line = h("p", { role: "status" }), bar_ = h("i"), failed = [];
  if (items.length > 1) { m = modal("", close => [h("h2", {}, "Exportando"), line, h("div.progress.teal", {}, bar_), h("div.dialog-actions", {}, button("Parar", "square", () => close()))]); m.answer.then(() => { stop = true; }); }
  for (const [i, x] of items.entries()) {
    if (stop) break; line.textContent = `${i} de ${items.length} · ${folder}`; bar_.style.width = i / items.length * 100 + "%";
    try { const r = await rf.change("results.export", { project: pid, job: x.job, output: x.output, folder }); r.status === "copied" ? done++ : same++; } catch (e) { failed.push(e); if (e.code !== "invalid" || /free disk|folder/.test(e.message)) break; }
  }
  const early = stop && done + same < items.length; if (m && !stop) m.close(); const text = [plural(done, "arquivo exportado", "arquivos exportados"), same > 0 && `${same} já ${same === 1 ? "estava" : "estavam"} lá`].filter(Boolean).join(" · ") + " para " + folder + "."; failed.length ? toast(`${text} ${items.length - done - same} não: ${explain(failed[0]).text}`, true) : toast(early ? "Parado. " + text : text);
}
// Pictures if the result has some, otherwise all of its files.
const wanted = j => { const v = j.outputs.filter(o => o.here), p = v.filter(o => o.image); return (p.length ? p : v).map(o => ({ job: j.job_id, output: o.path })); };
async function exportJobs(pid, ids, el) { const all = await busy(el, async () => { const v = []; for (const job of ids) { const j = await rf.call("jobs.show", { project: pid, job }); if (j.output_count > j.outputs.length) throw new EngineError("invalid", "This result has more than 1000 files. Copy its folder"); v.push(...wanted(j)); } return v; }); if (all) await exportFiles(pid, all); }
// Rows of a menu for a finished job.
const jobRows = (pid, id, place, after) => [["Abrir pasta de saída", "folder-open", () => openPlace(pid, { job: id })], ["Copiar caminho da pasta", "copy", () => copyPath(place)], ["Abrir pasta do projeto", "folder-kanban", () => openPlace(pid)], ["Exportar tudo para uma pasta…", "download", () => exportJobs(pid, [id])], null, ["Excluir resultado…", "trash-2", async () => { const gone = await removeDialog(pid, [], [id]); if (gone && after) after(gone); }, true]];
const outputRows = (pid, id, o) => [o.image && ["Abrir arquivo", "arrow-right", () => openPlace(pid, { job: id, output: o.path })], [EXPLORER, "folder-open", () => openPlace(pid, { job: id, output: o.path, reveal: true })], ["Copiar caminho do arquivo", "copy", () => copyPath(o.place)], ["Exportar este arquivo…", "download", () => exportFiles(pid, [{ job: id, output: o.path }])]].filter(Boolean);
// Rows of a menu for an imported file. ids: what the removal is for, for example all selected ones.
const fileRows = (pid, f, ids, after) => [f.image && f.local !== "missing" && ["Abrir arquivo", "arrow-right", () => openPlace(pid, { file: f.id })], f.local !== "missing" && [EXPLORER, "folder-open", () => openPlace(pid, { file: f.id, reveal: true })], ["Copiar caminho do arquivo", "copy", () => copyPath(f.place)], f.local !== "missing" && ["Criar pacote com este arquivo…", "package-check", () => packFiles(pid, [f.id])], null, [ids.length > 1 ? `Excluir as ${ids.length} selecionadas…` : "Excluir do projeto…", "trash-2", () => removeFiles(pid, ids, after), true]].filter(x => x !== false);
// A package of recorded files. It is shown in Builds & releases.
async function packFiles(pid, ids) { if (await packDialog(pid, ids.map(id => ({ id })))) { S.current = pid; $("#project").value = pid; App.go("releases"); } }
const removed = new Set();  // so that no picture is asked for that has just gone
async function removeFiles(pid, ids, after) { const gone = await removeDialog(pid, ids, []); if (gone) ids.forEach(i => removed.add(pid + i)); if (gone && after) after(gone); }
const fileMenu = (e, pid, f, ids, after) => menu(e, ids.length > 1 ? null : [base(f.path), bytes(f.size), f.place], fileRows(pid, f, ids, after));
// The trash can on an entry. It lies over the entry and shows with the mouse or the keyboard on it.
const trash = (name, run) => h("button.trash", { type: "button", title: "Excluir do projeto", "aria-label": "Excluir " + name, onclick: e => { e.stopPropagation(); run(e); } }, icon("trash-2"));
