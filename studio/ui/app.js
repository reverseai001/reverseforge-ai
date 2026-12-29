"use strict";
const App = {
  version: "4.7.0", touched: Date.now(), REST: 60000, resting: false, name: null, page: null, lab: null, team: null, detail: null,
  go(name) {
    if (!Pages[name]) return; if (name !== "projects") this.detail = null;
    this.name = name; $$(".nav").forEach(b => { const on = b.dataset.page === (Pages[name].under || name); b.classList.toggle("active", on); on ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"); });
    $("#crumb").textContent = Pages[name].title; document.title = Pages[name].title + " · ReverseForge Studio"; $("#side").classList.remove("open"); $("#menu").setAttribute("aria-expanded", "false");
    this.page = Pages[name].mount(); $("#content").replaceChildren(this.page.el); $("#scroll").scrollTop = 0; this.refresh(); Act.draw();
  },
  refresh() {
    const list = S.projects || []; if (!project(S.current)) S.current = null; if (!S.current && list.length) S.current = (list.find(p => p.state === "ok") || list[0]).id;
    if (S.projects) try { S.current ? localStorage.setItem("project", S.current) : localStorage.removeItem("project"); } catch { /* storage can be off */ }
    const sel = $("#project"); live(sel, list.map(p => [p.id, p.title]), v => v.length ? v.map(([i, t]) => h("option", { value: i }, t)) : h("option", { value: "" }, "Nenhum")); sel.value = S.current || ""; sel.disabled = !list.length;
    const p = current(); $$("#mode button").forEach(b => { b.disabled = !p || p.state !== "ok"; b.setAttribute("aria-pressed", String(!!p && p.mode === b.dataset.mode)); });
    if (S.jobs) { const n = (S.jobs.counts.running || 0) + (S.jobs.counts.cancelling || 0), b = $('.nav[data-page="queue"]'); let c = $(".count", b); if (!c) b.append(c = h("span.count")); c.textContent = n ? n : ""; c.title = n ? `${n} em execução` : ""; }
    live($("#engine"), [rf.online, S.hello && S.hello.engine], ([on, v]) => [h("span.dot", { class: on === false ? "red" : on ? "" : "amber" }), on === false ? "Motor desconectado" : on ? "Motor conectado" : "Conectando…", h("small", {}, v ? `Versão ${v} · local` : " ")]);
    if (this.page) try { this.page.refresh(); } catch (e) { console.error(e); rf.fault("refresh", e); }
  },
  async tick() {
    try { const [p, j] = await Promise.all([rf.call("projects.list"), rf.call("jobs.list")]); S.projects = p.projects; S.jobs = j; } catch (e) { if (e.code !== "offline") oops(e); }
    this.refresh();
  },
  async start() {
    try { S.current = localStorage.getItem("project"); } catch { /* storage can be off */ }
    try { S.hello = await rf.call("hello"); } catch { /* the banner says it */ }
    await this.tick(); const extra = (k, m, p) => rf.call(m, p).then(v => { S[k] = v; this.refresh(); }, () => {});
    extra("drive", "drive.status"); extra("tools", "tools.list");
    // A part that ended by itself is told, also when nobody was looking.
    rf.call("diagnostics.overview", { hours: 1 }).then(v => this.dead(v.crashes.filter(c => !c.seen).length), () => {});
  },
  dead(n) { const b = $('.nav[data-page="diagnostics"]'); let c = $(".count", b); if (!c && n) b.append(c = h("span.count")); if (c) { c.textContent = n || ""; c.title = n ? plural(n, "encerramento inesperado", "encerramentos inesperados") : ""; } },
  async setMode(mode) {
    const p = current(); if (!p || p.mode === mode) return;
    const text = { local: "As tarefas deste projeto rodam só neste computador.", cloud: "As tarefas deste projeto vão só para workers na nuvem, pela sua pasta privada no Google Drive. Nenhum recurso pago é criado por esta mudança.", hybrid: "As tarefas podem rodar aqui ou na nuvem. Arquivos marcados como privados ficam neste computador." }[mode];
    const opens = mode !== "local" && p.storage === "local-only";
    if (!await ask(`Mudar ${p.title} para ${MODES[mode]}?`, text + (opens ? " Hoje este projeto fica só neste computador. Ele passa para Envio manual: antes de cada tarefa na nuvem, você vê a lista exata dos arquivos e decide." : mode !== "local" ? " Você aprova a lista de arquivos de cada tarefa na nuvem." : ""), opens ? "Mudar e permitir envio manual" : "Mudar modo")) return;
    try { await rf.change("projects.mode", { project: p.id, mode, ...(opens ? { storage: "manual" } : {}) }); toast(`Modo ${MODES[mode]} ativo em ${p.title}.`); } catch (e) { oops(e); } this.tick();
  },
};
$$(".nav").forEach(b => { b.onclick = () => { App.detail = null; App.go(b.dataset.page); }; });
$("#menu").onclick = () => { const open = $("#side").classList.toggle("open"); $("#menu").setAttribute("aria-expanded", String(open)); };
$("#project").onchange = e => { S.current = e.target.value; if (App.detail) App.detail = S.current; App.go(App.name); };
$$("#mode button").forEach(b => { b.onclick = () => App.setMode(b.dataset.mode); });
$("#working").onclick = () => Act.openList();
$(".skip").onclick = e => { e.preventDefault(); $("#content").focus(); };
rf.onOnline(on => { $("#offline").hidden = on; App.refresh(); });
$("#reconnect").onclick = e => busy(e.currentTarget, async () => { await rf.restart(); await App.start(); if (rf.online) toast("Motor reconectado."); });
$("#rescue").onclick = e => busy(e.currentTarget, async () => { const p = await rf.rescue(); if (p) toast(`Diagnóstico salvo em ${p}. Nada foi enviado.`); });
(async () => {
  App.go("overview"); await App.start(); let n = 0, timer, busyNow = false;
  // At rest the window asks five times less often: nothing works, and nobody touched it for a minute. A touch brings it back at once.
  const resting = () => Date.now() - App.touched > App.REST && App.name !== "graphics" && !Act.works() && !(S.jobs && (S.jobs.counts.running || S.jobs.counts.queued));
  const loop = async () => {
    busyNow = true;
    if (!document.hidden && rf.online) {
      Act.look(); const active = S.jobs && (S.jobs.counts.running || S.jobs.counts.queued); if (active || n % 3 === 0) await App.tick();
      try { S.hw.push({ ...await rf.call("hardware.sample"), seen: Date.now() }); while (S.hw.length > 60 || Date.now() - S.hw[0].seen > 125000) S.hw.shift(); App.refresh(); } catch { /* the banner says it */ }
    }
    n++; busyNow = false; App.resting = resting(); clearTimeout(timer); timer = setTimeout(loop, App.resting ? 10000 : 2000);
  };
  const touch = () => { App.touched = Date.now(); if (App.resting && !busyNow) { App.resting = false; clearTimeout(timer); loop(); } };
  for (const e of ["pointermove", "pointerdown", "keydown", "wheel", "focus"]) addEventListener(e, touch, { capture: true, passive: true }); document.addEventListener("visibilitychange", () => { if (!document.hidden) touch(); });
  loop();
})();
