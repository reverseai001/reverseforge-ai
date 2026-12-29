"use strict";
// A whole folder of textures: read it, settle what the Studio could not tell, and see the plan of each group. The folder is never changed.
const TRUST_OF = { sure: ["Certo", "teal"], likely: ["Provável", "violet"], unknown: ["Não reconhecida", "amber"], unreadable: ["Não foi lida", "red"] };
const LEFT_OF = { unknown: "sem a sua resposta no passo 1", unreadable: "sem leitura possível", left_out: "fora por escolha sua", group_off: "de grupo desligado", too_large: "acima de 8.192 pixels depois de ampliar", nothing_to_do: "já neste tamanho e formato", not_looked: "ainda sem leitura" };
const textures = n => plural(n, "textura", "texturas"), formOf = f => f === "png" ? "PNG" : "DDS " + (f === "rgba8" ? "sem compressão" : f.toUpperCase());

function textureFolders() {
  const el = h("div"); let pid = null, list = [], id = null, data = null, plan = null, timer = 0, turn = 0, lost = null; const shots = {};
  const call = (m, a, ch) => rf[ch ? "change" : "call"]("textures." + m, { project: pid, set: id, ...a });
  const shot = async (box, path) => { const k = id + path; try { shots[k] = shots[k] || call("picture", { path }); box.append(h("img", { alt: "", src: "data:image/png;base64," + (await shots[k]).png })); } catch { delete shots[k]; box.append(icon("circle-alert")); } };
  const small = path => { const b = h("div.pic", { title: path }); shot(b, path); return b; };
  const load = async want => {
    const mine = ++turn, at = pid; clearTimeout(timer); if (!at) return;
    try {
      const r = await rf.call("textures.sets", { project: at }); if (mine !== turn) return; list = r.sets; lost = null; if (want) id = want; if (!list.some(x => x.id === id)) id = list.length ? list[0].id : null;
      if (!id) { data = plan = null; draw(); return; } const d = await call("set"); if (mine !== turn) return; const p = d.looked || d.seen ? await call("plan") : null; if (mine !== turn) return; data = d; plan = p; draw();
      if (el.isConnected && d.work && d.work.phase !== "failed") timer = setTimeout(load, 900);
    } catch (e) { if (mine === turn) { lost = e; data = null; draw(); } }
  };
  const act = (m, a) => async e => { if (await busy(e.currentTarget, () => call(m, a, true))) load(); };
  const forget = async e => { const b = e.currentTarget; if (await ask("Esquecer esta pasta?", "A lista, as suas respostas e o plano saem do projeto. As texturas da pasta e os resultados já prontos ficam.", "Esquecer") && await busy(b, () => call("forget", {}, true))) { id = null; load(); } };
  const settle = (k, conv = v => v) => e => call("settle", { [k]: conv(e.target.value) }, true).then(() => load(), x => { oops(x); load(); });
  const kinds = (value, first, more) => h("select", { "aria-label": "O que é", ...more }, [first, ...Object.entries(CLASSES), ["skip", "Deixar de fora"]].filter(Boolean).map(([v, t]) => h("option", { value: v, selected: v === value }, t)));

  // The textures of one class or one question, with their pictures. A choice counts at once.
  const open = (title, which) => {
    const rows = h("div"), more = button("Mostrar mais", null, () => page(), "small"); let offset = 0;
    const one = f => h("div.store-row.tex", { data: { key: f.path } }, f.trust === "unreadable" ? h("div.pic", {}, icon("circle-alert")) : small(f.path), h("div", {}, h("b", {}, base(f.path)), h("small", {}, [f.path.includes("/") && f.path.slice(0, f.path.lastIndexOf("/")), f.width && `${f.width}×${f.height}`, f.form, f.alpha ? "com transparência" : null, f.problem && told(f.problem)].filter(Boolean).join(" · "))),
      f.trust === "unreadable" ? tag(...TRUST_OF.unreadable) : kinds(f.skip ? "skip" : f.kind, f.kind || f.skip ? null : ["", "Escolha"], { onchange: async e => { const s = e.target; try { await call("decide", { what: s.value, paths: [f.path] }, true); } catch (x) { oops(x); } } }));
    const page = async () => { more.disabled = true; try { const r = await call("files", { ...which, limit: 40, offset }); if (!offset) rows.replaceChildren(); rows.append(...r.files.map(one)); offset = r.next_offset || 0; more.hidden = !r.next_offset; } catch (e) { rows.replaceChildren(problem(e)); } more.disabled = false; };
    rows.append(waiting(3)); more.hidden = true; const m = modal("wide", close => [h("h2", {}, title), h("p", {}, "A sua escolha vale na hora e continua valendo quando a pasta for lida de novo."), h("div.send-list.tall", {}, rows, more), h("div.dialog-actions", {}, button("Pronto", "check", () => close(), "primary"))]); m.answer.then(() => load()); page();
  };

  const what = d => {
    const by = {}; for (const r of d.kinds) if (r.kind && r.trust !== "unreadable") { const x = by[r.kind] = by[r.kind] || { files: 0, sure: 0, bytes: 0, out: 0 }; x.files += r.files; x.bytes += r.bytes; x.out += r.skipped; if (r.trust === "sure") x.sure += r.files; }
    const bad = d.kinds.filter(r => r.trust === "unreadable").reduce((n, r) => n + r.files, 0);
    return [Object.entries(by).sort((a, b) => b[1].files - a[1].files).map(([k, x]) => h("div.store-row", { data: { key: "k" + k } }, h("div", {}, h("b", {}, CLASSES[k]), h("small", {}, [`${textures(x.files)}, ${bytes(x.bytes)}`, x.sure === x.files ? "todas certas" : x.sure ? `${num(x.sure)} certas e ${num(x.files - x.sure)} prováveis` : "prováveis, pelo nome", x.out ? `${num(x.out)} de fora` : null].filter(Boolean).join(" · "))), button("Conferir", "search", () => open(CLASSES[k], { kind: k }), "small"))),
      bad > 0 && h("div.store-row", {}, h("div", {}, h("b", {}, "Não puderam ser lidas"), h("small", {}, `${textures(bad)}. O resto da pasta não depende delas.`)), button("Ver", "search", () => open("Não puderam ser lidas", { trust: "unreadable" }), "small")),
      d.unknown.length > 0 && h("p.note.amber", {}, "O nome e os pixels não dizem o que são estas. Uma resposta vale para o grupo inteiro."),
      d.unknown.map(u => h("div.store-row.ask-tex", { data: { key: "u" + u.by + u.value } }, h("div.pics", {}, u.examples.map(small)), h("div", {}, h("b", {}, u.by === "word" ? `Terminam em “${u.value}”` : u.value ? `Na pasta ${u.value}` : "Na pasta principal"), h("small", {}, [textures(u.files), u.gray === u.files ? "em tons de cinza" : null, u.alpha ? "com transparência" : null, base(u.examples[0])].filter(Boolean).join(" · "))),
        h("div.actions", {}, button("Ver", "search", () => open("O que são estas texturas?", { trust: "unknown", by: u.by, value: u.value }), "small"), kinds("", ["", "Definir…"], { class: "slim", onchange: async e => { const s = e.target; if (!s.value) return; s.disabled = true; try { await call("decide", { what: s.value, trust: "unknown", by: u.by, value: u.value }, true); } catch (x) { oops(x); } load(); } }))))];
  };
  const steps = (d, p) => {
    const s = d.plan, pick = (k, label, rows, conv) => { const x = choose("ts-" + k, rows, String(s[k])); x.onchange = settle(k, conv); x.dataset.key = "ts-" + k; return field("ts-" + k, label, x); }, total = p.groups.reduce((n, g) => n + g.files, 0), once = p.groups.reduce((n, g) => n + g.different, 0), wants = s.method === "best" && s.scale > 1 && p.groups.some(g => ["color", "cutout"].includes(g.class));
    return [h("div.controls.row", {}, pick("scale", "Escala", [["2", "2×"], ["4", "4×"], ["1", "Só converter (1×)"]], Number), pick("method", "Texturas de cor", [["best", "IA · Real-ESRGAN"], ["classic", "Clássico · Lanczos"]]), pick("format", "Formato", [["same", "Como o original"], ["png", "PNG"], ["dds", "DDS para jogos"]])),
      wants && !p.ai && h("p.note.amber", {}, "Este computador ainda não tem o que a IA precisa. Prepare-o, ou escolha o método clássico; o Studio não troca um pelo outro sozinho. ", button("Preparar este computador", null, () => setupDialog("texture-ai", "gpu"), "ghost")),
      p.groups.map(g => { const ai = ["color", "cutout"].includes(g.class) && s.method === "best" && g.scale > 1; return h("div.store-row", { data: { key: "g" + g.class + g.format } }, h("div", {}, h("b", {}, CLASSES[g.class]), h("small", {}, [textures(g.files), g.different < g.files ? `${num(g.different)} diferentes, cada uma feita uma vez` : null, g.scale > 1 ? `${g.scale}× com ${ai ? "IA" : "Lanczos"}` : "sem ampliar", formOf(g.format), ["normal", "normal-xy"].includes(g.class) ? "vetores corrigidos, sem detalhe inventado" : g.class === "data" ? "valores preservados, sem detalhe inventado" : null].filter(Boolean).join(" · "))), button("Tirar do plano", "x", act("settle", { off: [...s.off, g.class] }), "small")); }),
      s.off.length > 0 && h("div.actions", {}, s.off.map(k => button("Incluir de novo: " + CLASSES[k], "plus", act("settle", { off: s.off.filter(x => x !== k) }), "small"))),
      p.left_out.length > 0 && h("p.note", {}, "Ficam como estão: " + p.left_out.map(x => `${num(x.files)} ${LEFT_OF[x.why] || x.why}`).join("; ") + "."),
      total > 0 && h("p.note", { class: p.disk_bytes_at_most > p.disk_free_bytes ? "red" : "" }, `${textures(total)} no plano, ${num(once)} para calcular. Estimativa de até ${bytes(p.disk_bytes_at_most)} de disco; há ${bytes(p.disk_free_bytes)} livres.`)];
  };
  const draw = () => { el.hidden = !list.length && !lost; live(el, [pid, id, list, data, plan, lost && String(lost.message)], () => {
    if (el.hidden) return []; if (!data) return [card("Pasta de texturas", id && button("Esquecer", "x", forget, "small"), lost ? problem(lost) : waiting(2))];
    const d = data, w = d.work, on = w && w.phase !== "failed";
    return [list.length > 1 && h("div.chips", {}, list.map(x => button(x.name, null, () => { data = plan = null; load(x.id); }, "chip", { title: x.folder, "aria-pressed": String(x.id === id) }))),
      card(d.name, h("div.actions", {}, !d.here && tag("Pasta não encontrada", "red"), on ? button("Parar", "square", act("stop"), "small") : button("Ler de novo", "refresh-cw", act("scan"), "small", { disabled: !d.here }), !on && button("Esquecer", "x", forget, "small")), h("div.pad", {},
        h("p.note", { title: d.folder }, d.files ? `${textures(d.files)}, ${bytes(d.bytes)}${d.different && d.different < d.seen ? `, ${num(d.different)} diferentes` : ""}. A pasta é só lida; nada nela muda.` : on ? "Procurando texturas." : "Nenhuma textura PNG, JPG, TGA, DDS, BMP ou WebP nesta pasta."),
        d.partial && h("p.note.amber", {}, "Parte da pasta ficou de fora: há texturas demais, subpastas fundas demais ou nomes que o Studio não aceita."),
        on && h("div", { role: "status" }, h("p.note", {}, w.phase === "names" ? "Procurando texturas nas subpastas." : `Lendo ${num(w.done)} de ${num(w.total)}. Se parar, continua daqui.`), h("div.progress.teal", {}, filled(w))),
        w && w.phase === "failed" && h("p.note.amber", {}, "A leitura não terminou. " + told(w.problem), " ", /Pillow|numpy/i.test(w.problem || "") && button("Preparar este computador", null, () => setupDialog("texture", "cpu"), "ghost")),
        !on && d.seen < d.files && h("p.note.amber", {}, `Faltam ${textures(d.files - d.seen)}. `, button("Continuar", null, act("scan"), "ghost")),
        d.seen > 0 && guideStep(1, "O que são", what(d)), plan && d.seen > 0 && guideStep(2, "Plano", steps(d, plan)))) ];
  }); };
  const add = async e => { const b = e.currentTarget; if (!S.current) return toast("Escolha um projeto primeiro.", true); const at = S.current, [path] = await rf.pick("folder") || []; if (!path) return; const r = await busy(b, () => rf.change("textures.add", { project: at, path })); if (!r) return; pid = at; data = plan = null; await load(r.id); el.scrollIntoView({ block: "start" }); };
  el.hidden = true; return { el, add, refresh() { if (pid !== S.current) { pid = S.current; id = null; list = []; data = plan = lost = null; load(); } } };
}
