"use strict";
// Finished textures as mods that can be installed one by one, the check of such ZIPs, and the space that can be had back.
const PACK_BY = { category: "Por categoria", map: "Por tipo de mapa", object: "Por objeto", stuff: "Por material", scale: "Por escala", all: "Um pacote só" };
const CLEAN_OF = { comparisons: ["Testes de modelos", "As imagens dos testes lado a lado. O plano não usa nenhuma delas."], old: ["Resultados antigos", "Feitos com um plano que já mudou."], variants: ["A outra escala", "Os resultados em 2× ou 4× que o plano de agora não usa."], unfinished: ["Trabalho interrompido", "Pedaços de tarefas paradas. Se você continuar uma delas, ela recomeça."], previews: ["Páginas da vista 3D", "O Studio as faz de novo quando você pedir."] };
const MEANS = { installed: "já instalado", "not installed": "ainda não instalado" };

// Which packs there would be, what is missing in each, and the ZIPs themselves.
async function zipDialog({ call, name, plan, make }) {
  const s = { by: "category", scales: [plan.scale > 1 ? plan.scale : 2], maps: [], off: new Set(), pack: null }, body = h("div", {}, waiting(3)), go = button("Criar os pacotes", "download", e => write(e), "primary", { disabled: true }); let r = null, mine = 0;
  const title = h("input", { type: "text", id: "pk-title", maxLength: 120, value: name }), version = h("input", { type: "text", id: "pk-version", maxLength: 40, value: "1.0.0" }), fomod = h("input", { type: "checkbox" }), partial = h("input", { type: "checkbox", onchange: () => fit() }), by = choose("pk-by", Object.entries(PACK_BY), s.by), list = h("div");
  by.onchange = () => { s.by = by.value; s.off.clear(); ask_(); };
  const wanted = () => r ? r.packs.filter(p => !s.off.has(p.id)) : [], args = () => ({ by: s.by, scales: s.scales, ...(s.maps.length ? { maps: s.maps } : {}), ...(s.pack ? { package: s.pack } : {}) });
  const chip = (on, text, f) => button(text, null, f, "chip", { "aria-pressed": String(on) }), scales = h("div.chips"), maps = h("div.chips");
  const chips = () => {
    scales.replaceChildren(...[2, 4].map(k => chip(s.scales.includes(k), `${k}×`, () => { s.scales = s.scales.includes(k) ? s.scales.filter(x => x !== k) : [...s.scales, k].sort(); if (!s.scales.length) s.scales = [k]; chips(); ask_(); })));
    maps.replaceChildren(chip(!s.maps.length, "Todos os mapas", () => { s.maps = []; chips(); ask_(); }), ...["color", "normal", ...VALUE_MAPS, "packed"].map(k => chip(s.maps.includes(k), MAP_OF[k], () => { s.maps = s.maps.includes(k) ? s.maps.filter(x => x !== k) : [...s.maps, k]; chips(); ask_(); })));
  };
  const fit = () => { const v = wanted(), lacks = v.some(p => p.missing || p.problems); go.disabled = !v.some(p => p.files) || lacks && !partial.checked || r && r.layout.files === "phyre" && !s.pack; };
  const ask_ = async () => {
    const my = ++mine; go.disabled = true; list.replaceChildren(waiting(2)); let v; try { v = await call("packs", args()); } catch (e) { if (my === mine) { r = null; list.replaceChildren(problem(e)); } return; } if (my !== mine) return; r = v;
    const lacks = k => r.packs.filter(p => s.scales.length === 1 || p.id.endsWith(`${k}x`)).reduce((n, p) => n + p.missing, 0);
    list.replaceChildren(...[h("div.send-list.tall", {}, r.packs.map(p => h("div.store-row.ask-tex", { data: { key: p.id } }, h("input", { type: "checkbox", checked: !s.off.has(p.id), "aria-label": "Incluir " + p.title, onchange: e => { e.target.checked ? s.off.delete(p.id) : s.off.add(p.id); fit(); } }), h("div", {}, h("b", {}, p.title), p.missing > 0 && tag(p.files ? "Incompleto" : "Por fazer", "amber"), h("small", {}, [p.files ? `${plural(p.files, "textura pronta", "texturas prontas")}, ${bytes(p.bytes)}` : null, p.missing ? `${num(p.missing)} por fazer` : null, p.models.length ? p.models.map(m => m === "lanczos" ? "cálculo, sem IA" : netName(m)).join(", ") : null].filter(Boolean).join(" · ")), p.problems > 0 && h("small.amber", {}, `${textures(p.problems)} sem lugar conhecido no jogo, como ${base(String((p.problem_examples[0] || {}).path || p.problem_examples[0] || ""))}`), p.clashes_with.length > 0 && h("small.amber", {}, "Tem arquivos iguais aos de outro pacote: " + p.clashes_with.join(", "))), p.instead_of && s.scales.length > 1 && h("small", {}, "instale 2× ou 4×, não os dois")))),
      s.scales.filter(k => lacks(k) > 0).map(k => h("p.note", {}, `Há texturas por fazer em ${k}×. `, button(`Fazer o que falta em ${k}×`, "image-upscale", async e => { if (await make(e, { scale: k })) m.close(); }, "ghost"))),
      h("p.note", {}, r.layout.to ? `Cada arquivo vai para ${r.layout.to}, onde ${r.layout.name || "o jogo"} procura.` : r.layout.name ? `O pacote segue as pastas de ${r.layout.name} e serve para gerenciadores de mods.` : "Este jogo ainda não é conhecido aqui. O pacote guarda as mesmas subpastas desta pasta: confira onde o jogo procura as texturas."), r.layout.needs.length > 0 && h("p.note", {}, "Precisa de: ", r.layout.needs.map(n => button(n.name, "arrow-right", () => openPage(n.url), "ghost"))),
      r.layout.files === "phyre" && h("p.note", { class: s.pack ? "" : "amber" }, s.pack ? `Arquivos originais em ${s.pack}. ` : "Estas texturas voltam para dentro dos arquivos originais do jogo. Indique o .vbf ou uma pasta com os arquivos dele. O original é só lido. ", button("Indicar o .vbf", "folder-open", async () => { const [p] = await rf.pick("files") || []; if (p) { s.pack = p; ask_(); } }, "ghost"), button("Indicar uma pasta", "folder-open", async () => { const [p] = await rf.pick("folder") || []; if (p) { s.pack = p; ask_(); } }, "ghost"))].flat(9).filter(Boolean)); fit();
  };
  const write = async e => {
    const b = e.currentTarget, v = wanted().filter(p => p.files).map(p => p.id), [folder] = await rf.pick("folder") || []; if (!folder) return;
    if (await busy(b, () => call("pack", { ...args(), folder, title: title.value.trim() || name, version: version.value.trim() || "1.0.0", only: v, ...(fomod.checked ? { fomod: true } : {}), ...(partial.checked ? { partial: true } : {}) }, true))) m.close(true);
  };
  body.replaceChildren(h("div.controls.row", {}, field("pk-by", "Como separar", by), field("pk-title", "Nome do mod", title), field("pk-version", "Versão", version)), h("h3", {}, "Escalas"), scales, h("h3", {}, "Mapas"), maps, h("h3", {}, "Pacotes"), list, h("label.check-row", {}, partial, h("span", {}, "Criar mesmo incompleto", h("small", {}, "O nome e o manifesto de cada pacote dizem que ele não está completo."))), h("label.check-row", {}, fomod, h("span", {}, "Incluir o instalador FOMOD", h("small", {}, "Um ZIP a mais, com tudo, em que o gerenciador de mods pergunta o que instalar."))));
  const m = modal("wide list", close => [h("h2", {}, "Criar pacotes de mods"), h("p", {}, "Cada pacote é um ZIP independente, com manifesto, somas, modelos usados e como remover. O original e os resultados não mudam."), body, h("div.dialog-actions", {}, button("Voltar", null, () => close()), go)]); chips(); ask_(); return m.answer;
}

// ZIPs against their manifests, against each other, and against the folder of a game.
async function packCheck({ call }, e) {
  const b = e.currentTarget, paths = await rf.pick("files") || []; if (!paths.length) return false;
  const game = await modal("", close => [h("h2", {}, "Conferir também a pasta do jogo?"), h("p", {}, "Com a pasta, o Studio diz quais arquivos já estão instalados e quais lugares têm outros arquivos. Ele só lê."), h("div.dialog-actions", {}, button("Só os ZIPs", null, () => close("")), button("Escolher a pasta do jogo", "folder-open", async () => { const [p] = await rf.pick("folder") || []; if (p) close(p); }, "primary"))]).answer;
  return game !== undefined && !!await busy(b, () => call("pack-check", { paths, ...(game ? { game } : {}) }, true));
}
function checkReport(w) {
  const good = w.packs.filter(p => p.ok).length, name = id => (w.packs.find(p => p.id === id) || {}).title || id, real = w.overlaps.filter(x => x.different && !x.alternatives);
  modal("wide list", close => [h("h2", {}, "Resultado da conferência"), h("p", {}, `${num(good)} de ${plural(w.packs.length, "pacote íntegro", "pacotes íntegros")}. ` + (real.length ? "Há conflitos: a ordem de instalação importa." : "Nenhum conflito entre eles.")),
    h("div.send-list", {}, w.packs.map(p => h("div.store-row", { data: { key: p.file } }, h("div", {}, h("b", {}, p.title || p.file), tag(p.ok ? "Íntegro" : "Com problema", p.ok ? "teal" : "red"), p.partial && tag("Incompleto", "amber"), h("small", {}, p.ok ? `${textures(p.files)} · versão ${p.version}` : p.problems.map(told).join(" ")))))),
    w.overlaps.length > 0 && [h("h3", {}, "Arquivos em mais de um pacote"), h("div.send-list", {}, w.overlaps.map(x => h("div.store-row", {}, h("div", {}, h("b", {}, x.packs.map(name).join(" e ")), h("small", {}, `${textures(x.files)}, como ${x.example}. ` + (x.alternatives ? "São alternativas: instale só um." : x.different ? "Vale o que for instalado por último. Decida qual." : "Os arquivos são iguais; a ordem não importa."))))))],
    w.in_game && [h("h3", {}, "Na pasta do jogo"), h("div.send-list", {}, w.in_game.map(x => h("div.store-row", {}, h("div", {}, h("b", {}, name(x.id)), tag(MEANS[x.means] || "há outros arquivos nestes lugares", x.means === "installed" ? "teal" : x.means === "not installed" ? "" : "amber"), h("small", {}, `${num(x.here)} iguais, ${num(x.other)} diferentes, ${num(x.absent)} ausentes`)))))],
    h("p.note", {}, "Esta conferência olha os arquivos. Se o jogo mostra as texturas, só se sabe abrindo o jogo."), h("div.dialog-actions", {}, button("Fechar", null, () => close(), "primary"))]);
}

// Only what is in the way. The list comes first, with its size, and only that same list is taken away.
async function cleanDialog({ call }) {
  const on = new Set(), list = h("div", {}, waiting(3)), go = button("Ver o que sai", "search", e => next(e), "primary", { disabled: true }); let zips = [], room = null, done = false;
  const fit = () => { go.disabled = !on.size && !zips.length; };
  const draw = () => {
    const rows = Object.entries(CLEAN_OF).map(([k, [t, text]]) => { const x = room.kinds[k], none = !x || !x.results && !x.bytes; return h("label.check-row", { data: { key: k } }, h("input", { type: "checkbox", checked: on.has(k), disabled: none, onchange: e => { e.target.checked ? on.add(k) : on.delete(k); fit(); } }), h("span", {}, `${t}: ${x ? none ? "nada" : bytes(x.bytes) : "não dá para dizer agora"}`, h("small", {}, x ? text : "O plano usa modelos que não estão neste computador, então não se sabe o que é antigo."))); });
    list.replaceChildren(...rows, h("h3", {}, "Resultados que já estão em pacotes"), h("p.note", {}, zips.length ? `${plural(zips.length, "ZIP escolhido", "ZIPs escolhidos")}. Cada um é conferido antes, e saem só as texturas que estão dentro dele. ` : "Depois de guardar os ZIPs, os resultados que estão dentro deles podem sair do projeto. ", button(zips.length ? "Escolher outros ZIPs" : "Escolher os ZIPs", "folder-open", async () => { zips = await rf.pick("files") || []; draw(); fit(); }, "ghost")));
  };
  const next = async e => {
    const b = e.currentTarget, a = { what: [...on, ...(zips.length ? ["packed"] : [])], ...(zips.length ? { zips } : {}) }, p = await busy(b, () => call("clean-plan", a)); if (!p) return; if (p.status === "nothing") return toast("Não há nada disso para limpar.");
    const yes = await modal("", close => [h("h2", {}, `Liberar ${bytes(p.bytes)}?`), h("ul.lines", {}, Object.entries(p.what).map(([k, n]) => h("li", {}, `${k === "packed" ? "Resultados dentro dos pacotes" : CLEAN_OF[k][0]}: ${plural(n, "item", "itens")}`))), p.kept.length > 0 && h("p.note", {}, `${plural(p.kept.length, "resultado fica", "resultados ficam")}, porque outra parte do projeto usa.`), h("p", {}, "As texturas da pasta, o plano, os pacotes e os outros resultados ficam. O que sai não vai para a Lixeira."), h("div.dialog-actions", {}, button("Voltar", null, () => close(false)), button(`Excluir e liberar ${bytes(p.bytes)}`, "trash-2", () => close(true), "danger"))]).answer;
    if (!yes) return; const r = await busy(b, () => call("clean", { ...a, approve: p.approve }, true)); if (r) { done = true; toast(`${bytes(r.bytes)} liberados.`); m.close(); }
  };
  const m = modal("wide list", close => [h("h2", {}, "Liberar espaço"), h("p", {}, "Os originais da pasta e os resultados que o plano usa nunca entram nesta lista."), list, h("div.dialog-actions", {}, button("Fechar", null, () => close()), go)]);
  call("room").then(r => { room = r; draw(); }, e => list.replaceChildren(problem(e))); await m.answer; return done;
}
