"use strict";
// A newer Studio: what the installed version brought, what a new one changes, and the way to its installer. Each step is a click of the person; nothing is looked up by itself before the person turns that on.
// NEWS: for people, one line for one thing. The newest version first; the first one is the version of this window.
const NEWS = {
  "5.2.0": ["Análise guiada: o Studio diz o que encontrou em um programa, o que ainda não se sabe e o próximo passo.", "Tarefas de IA em um painel só, e perguntas simples respondidas sem gastar tokens.", "Ferramentas instaladas, reparadas e removidas pelo Studio.", "Texturas: escolha um resultado por vez, com previsão de memória e o que cada um preservou.", "Mods: tela com imagens, comparação, situação de cada mod instalado, Mod Organizer 2 e r2modman.", "Google Drive e backups mais claros, histórico no sino e aviso de versão nova.", "Motor: mais funções encontradas, pseudo-C que compila mais vezes e comparação entre versões de um programa."],
  "5.1.0": ["Um trabalho, um próximo passo: o Studio diz o que falta fazer em cada projeto.", "Busca de mods, biblioteca, instalação com desfazer e pacotes para publicar.", "Texturas em lote, com comparação lado a lado.", "Equipes de agentes de IA com as suas contas."],
};
const NewVersion = { seen: null, DAY: 86400,
  async load() { try { this.seen = await rf.call("updates.overview"); App.refresh(); } catch { /* an older engine, or none */ } return this.seen; },
  // Only after the person turned it on, and at most once a day.
  async auto() { const o = await this.load(); if (o && o.settings.auto && (!o.checked || Date.now() / 1000 - o.checked > this.DAY)) try { this.seen = await rf.change("updates.look"); App.refresh(); } catch { /* the dialog says it when it is opened */ } },
  get ready() { const o = this.seen; return o && o.state === "available" ? o.newest.version : null; },
};
// What the authors wrote about a version: headings, points and lines. Never as HTML.
function notesOf(text) {
  const out = []; let list = null; const plain = t => t.replace(/\*\*|__|`/g, "").replace(/\[([^\]]+)\]\([^)]*\)/g, "$1");
  for (const line of text.split("\n")) { const t = line.trim(), point = /^[-*•] +(.+)/.exec(t), title = /^#+ +(.+)/.exec(t); if (point) { if (!list) out.push(list = h("ul.news")); list.append(h("li", {}, plain(point[1]))); continue; } list = null; if (t) out.push(title ? h("h4", {}, plain(title[1])) : h("p", {}, plain(t))); }
  return out;
}
function newsDialog() { return modal("wide", close => [h("h2", {}, "O que mudou"), ...Object.entries(NEWS).map(([v, rows], i) => h("div", {}, h("h3", {}, `Versão ${v}${i ? "" : " · instalada"}`), h("ul.news", {}, rows.map(t => h("li", {}, t))))), h("div.dialog-actions", {}, button("Procurar atualização", "refresh-cw", () => { close(); updateDialog(true); }), button("Fechar", null, () => close(), "primary"))]).answer; }
function updateDialog(look) {
  let o = NewVersion.seen, fault = null, asking = false, opened = false, open = true, timer = null; const body = h("div", { "aria-live": "polite" });
  const m = modal("wide", close => [h("h2", {}, "Atualização do Studio"), body, h("div.dialog-actions", {}, button("Fechar", null, () => close()))]); m.answer.then(() => { open = false; clearTimeout(timer); });
  const take = r => { o = NewVersion.seen = r; App.refresh(); draw(); }, moving = () => o && o.download && ["running", "stopping"].includes(o.download.state);
  const search = async el => { asking = true; fault = null; draw(); try { take(await rf.change("updates.look")); } catch (e) { fault = e; } asking = false; draw(); };
  const set = async change => { try { take(await rf.change("updates.settings", change)); } catch (e) { oops(e); } draw(); };
  const watch = async () => { clearTimeout(timer); if (!open) return; try { take(await rf.call("updates.overview")); } catch { /* the next look */ } if (open && moving()) timer = setTimeout(watch, 500); };
  const get = async el => { if (await busy(el, () => rf.change("updates.get", { sha256: o.newest.installer.sha256 }))) watch(); };
  const install = async el => {
    if (!await ask(`Instalar a versão ${o.newest.version}?`, "O instalador abre e o Studio fecha. Seus projetos, configurações e contas ficam em outra pasta e não mudam. Se desistir no instalador, a versão atual continua valendo: é só abrir o Studio de novo.", "Instalar e fechar")) return;
    fault = null; if (!await busy(el, () => rf.change("updates.install", { sha256: o.newest.installer.sha256 }))) return; opened = true; draw(); setTimeout(() => rf.quit().catch(() => {}), 1200);
  };
  const facts = n => h("div", {}, pair("Instalada", o.installed), pair("Mais nova", n.version + (n.early ? " · para testes" : "")), n.published && pair("Publicada em", new Date(n.published + "T12:00:00").toLocaleDateString("pt-BR")), n.installer && pair("Download", bytes(n.installer.size)), pair("Fonte", "GitHub do ReverseForge"));
  const step = n => { const d = o.download || {}; if (opened) return h("p.note", { role: "status" }, "O instalador foi aberto, e o Studio vai fechar. Se ele não fechar sozinho, feche-o antes de continuar no instalador.");
    if (!n.installer) return h("p.note.amber", {}, n.without === "no_checksum" ? "O GitHub não informa a soma deste instalador, então o Studio não o baixa. Use a página oficial." : "Esta versão não tem um instalador para Windows de 64 bits. Veja a página oficial.");
    if (!o.windows) return h("p.note", {}, "O instalador é para Windows. Neste sistema, atualize o código-fonte.");
    if (moving()) return h("div.move", { role: "status" }, h("p", {}, h("b", {}, d.state === "stopping" ? "Parando…" : d.step === "verify" ? "Conferindo o arquivo" : "Baixando")), h("div.progress.teal", {}, h("i", { style: `width:${Math.round(d.bytes_done / d.bytes_total * 100)}%` })), h("p.note", {}, [`${bytes(d.bytes_done)} de ${bytes(d.bytes_total)}`, d.speed && bytes(d.speed) + "/s", d.seconds_left != null && span(d.seconds_left)].filter(Boolean).join(" · ")), button("Parar", "square", async e => { await busy(e.currentTarget, () => rf.change("updates.stop")); watch(); }, "small", { disabled: d.state === "stopping", data: { key: "up-stop" } }));
    if (o.fetched) return h("div", {}, h("p.note", {}, icon("circle-check"), " O instalador está neste computador e é igual ao publicado."), button("Instalar agora", "download", e => install(e.currentTarget), "primary", { data: { key: "up-install" } }));
    return h("div", {}, d.state === "failed" && problem({ message: d.error }), d.state === "stopped" && h("p.note", { role: "status" }, "Você parou. O que já veio continua guardado."), button(d.state === "failed" || d.state === "stopped" ? "Continuar o download" : "Baixar", "download", e => get(e.currentTarget), "primary", { data: { key: "up-get" } }), h("p.note", {}, "Baixar não instala. Depois de baixar, o Studio confere o arquivo e pergunta antes de instalar.")); };
  function draw() { if (!open) return; const n = o && o.newest;
    live(body, [o, asking, opened, fault && String(fault.message)], () => [asking && h("p", { role: "status" }, "Procurando no GitHub…"), fault && problem(fault),
      !o ? null : o.state === "available" ? h("div", {}, h("p", {}, h("b", {}, `A versão ${n.version} está disponível.`)), facts(n), step(n), h("h3", {}, "O que muda"), ...o.versions.slice(0, 6).map(v => h("details", { open: v === n || v.version === n.version }, h("summary", {}, `Versão ${v.version}${v.early ? " · para testes" : ""}`), v.notes ? notesOf(v.notes) : h("p.note", {}, "Os autores não escreveram o que mudou.")))) : asking ? null : h("div", {}, pair("Instalada", o.installed), h("p", {}, { none: "Nenhuma versão foi publicada na página oficial ainda.", current: "Você já tem a versão mais nova.", unknown: "O Studio ainda não procurou uma versão nova." }[o.state])),
      o && h("div", {}, h("div.actions.wrap", {}, button(o.checked ? "Procurar de novo" : "Procurar agora", "refresh-cw", () => search(), "small", { disabled: asking || moving(), data: { key: "up-look" } }), button("Página oficial", "arrow-right", () => openPage(n && o.state === "available" ? n.page : o.page), "small", { data: { key: "up-page" } }), button("O que esta versão trouxe", "info", () => { m.close(); newsDialog(); }, "small", { data: { key: "up-news" } })), o.checked && h("p.note", {}, `Última procura: ${new Date(o.checked * 1000).toLocaleString("pt-BR")}`),
        h("label.check-row", { htmlFor: "up-auto" }, h("input", { type: "checkbox", id: "up-auto", checked: o.settings.auto, onchange: e => set({ auto: e.target.checked }), data: { key: "up-auto" } }), h("div", {}, "Procurar sozinho, uma vez por dia")), h("label.check-row", { htmlFor: "up-early" }, h("input", { type: "checkbox", id: "up-early", checked: o.settings.early, onchange: e => set({ early: e.target.checked }), data: { key: "up-early" } }), h("div", {}, "Mostrar também versões para testes")), h("p.note", {}, "Procurar é uma pergunta à página pública do GitHub. Nada seu é enviado, e nada é baixado nem instalado sozinho."))]); }
  draw(); if (look) search(); else if (!o) NewVersion.load().then(r => { o = r; draw(); }); else watch();
}
const versionMenu = e => menu(e, null, [["Procurar atualização", "refresh-cw", () => updateDialog(true)], ["O que mudou", "info", () => newsDialog()]]);
