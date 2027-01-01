"use strict";
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
// Text from the engine only ever becomes a text node, never HTML.
function h(tag, props, ...kids) {
  const [name, ...classes] = tag.split("."), el = document.createElement(name || "div");
  if (classes.length) el.className = classes.join(" ");
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "data") Object.assign(el.dataset, v);
    else if (k === "class") el.classList.add(...v.split(" ").filter(Boolean));
    else if (k in el && k !== "list" && !k.startsWith("aria")) el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  el.append(...kids.flat(9).filter(x => x != null && x !== false));
  return el;
}
const SVG = "http://www.w3.org/2000/svg";
function icon(id) {
  const s = document.createElementNS(SVG, "svg"), u = document.createElementNS(SVG, "use");
  s.setAttribute("class", "icon"); s.setAttribute("aria-hidden", "true"); u.setAttribute("href", "#" + id); s.append(u); return s;
}
const num = (v, d = 1) => v.toLocaleString("pt-BR", { maximumFractionDigits: d });
function bytes(v) {
  if (v == null) return "—";
  const u = ["B", "KB", "MB", "GB", "TB"]; let i = 0;
  while (v >= 1024 && i < 4) { v /= 1024; i++; }
  return num(v, i < 2 ? 0 : 1) + " " + u[i];
}
const plural = (n, one, many) => `${num(n)} ${n === 1 ? one : many}`;
// How long something took. Short work keeps its precision: 0:00 says nothing.
const spell = s => s < .1 ? "menos de 0,1 s" : s < 10 ? num(s) + " s" : clockOf(s);
function ago(s) { return s < 60 ? "agora há pouco" : s < 3600 ? `há ${Math.floor(s / 60)} min` : s < 86400 ? `há ${Math.floor(s / 3600)} h` : `há ${plural(Math.floor(s / 86400), "dia", "dias")}`; }
const button = (text, ic, onclick, cls = "", more = {}) => h("button", { type: "button", class: cls, onclick, ...more }, ic && icon(ic), text);
const tag = (text, cls = "", dot) => h("span.tag", { class: cls }, dot && h("span.dot", { class: dot === true ? "" : dot }), text);
// Where a search goes. The person sees it before an agent sends one.
const FIND_KINDS = { mods: ["Mods do jogo", "Nexus Mods, Thunderstore, Modrinth, GitHub e GameBanana"], projects: ["Projetos e ferramentas", "GitHub"], packages: ["Bibliotecas", "NuGet, npm, Maven Central, crates.io e PyPI"], docs: ["Documentação", "Microsoft Learn"], answers: ["Respostas da comunidade", "Stack Overflow e Reverse Engineering"], issues: ["Problemas conhecidos", "issues do GitHub"] };
const WEB_NAMES = { ask: "Perguntar antes de cada pesquisa", auto: "Pesquisar sozinho quando precisar", off: "Desligada" };
const pair = (k, v) => h("div.pair", {}, h("span", {}, k), h("b", {}, v ?? "—"));
function bar(label, value, share, cls = "") {
  const i = h("i"), p = h("div.progress", { class: cls, role: "progressbar", "aria-label": label, "aria-valuemin": 0, "aria-valuemax": 100 }, i), b = h("b");
  const el = h("div.metric", {}, h("div", {}, h("span", {}, label), b), p);
  el.set = (v, s) => { b.textContent = v; const n = s == null ? 0 : Math.max(0, Math.min(100, s * 100)); i.style.width = n + "%"; p.hidden = s == null; p.setAttribute("aria-valuenow", Math.round(n)); };
  el.set(value, share); return el;
}
const card = (title, right, ...body) => h("section.card", {}, h("div.card-head", {}, h("h2", {}, title), right), ...body);
const heading = (title, sub, ...actions) => h("div.heading", {}, h("div", {}, h("h1", {}, title), h("p", {}, sub)), h("div.actions", {}, actions));
const empty = (ic, title, text, action) => h("div.empty", {}, icon(ic), h("b", {}, title), text, action && h("div", {}, action));
const waiting = (n = 3) => h("div", { "aria-busy": "true", "aria-label": "Carregando" }, Array.from({ length: n }, () => h("div.skeleton")));
function problem(e) { const x = explain(e); return h("div.problem", { role: "alert" }, icon("circle-alert"), h("div", {}, x.text, x.detail && h("small", {}, "Detalhe do motor: " + x.detail))); }
let toastTimer;
function toast(text, bad, op) { const t = $("#toast"); t.replaceChildren(text); if (op) t.append(" ", button("Ver no Diagnóstico", "activity", () => { t.hidden = true; App.op = op; App.go("diagnostics"); }, "small")); t.classList.toggle("bad", !!bad); t.hidden = false; clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, bad ? 7000 : 3500); }
const oops = e => { const x = explain(e); toast(x.text + (x.detail && !MESSAGES.some(([r]) => r.test(x.detail)) ? " " + x.detail : ""), true, e && e.op); };
// Runs an action of a button once: the button waits for the answer of the engine.
// It is seen at once: on the button, at the top of the window if it takes longer, and in the list of activities with its end.
async function busy(el, work, label) {
  const act = Act.begin(label || el && (el.getAttribute("aria-label") || el.textContent.trim()) || ""); if (el) { el.disabled = true; el.setAttribute("aria-busy", "true"); }
  let how = "fell"; try { const r = await work(act); act.end(); how = "went"; return r; } catch (e) { act.end(false, explain(e).text); oops(e); return undefined; } finally { if (el) { el.disabled = false; el.removeAttribute("aria-busy"); el.classList.remove("went", "fell"); el.classList.add(how); setTimeout(() => el.classList.remove(how), 1200); } }
}
// Replaces the content only when its data changed, and keeps the keyboard focus on the same item.
// A button that is replaced between press and release gets no click. So its part of the page waits for the release, at most a second.
let pressed = null, letGo; const late = new Map();
function release() { clearTimeout(letGo); pressed = null; const all = [...late]; late.clear(); for (const [el, [data, build]] of all) live(el, data, build); }
addEventListener("pointerdown", e => { pressed = e.target.closest && e.target.closest("button,a,summary"); clearTimeout(letGo); letGo = setTimeout(release, 1000); }, true);
for (const n of ["pointerup", "pointercancel"]) addEventListener(n, () => { clearTimeout(letGo); letGo = setTimeout(release); }, true);
addEventListener("click", () => { pressed = null; }, true);  // what the click itself draws does not wait
// Movement is only for what really happened: a panel that opens or leaves, a bar that goes on from where it was. The setting of the system turns it all off.
const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
function barsGoOn(bars, had) { const to = bars.map(x => x.style.width); bars.forEach((x, i) => { x.style.width = had[i]; }); void bars[0].offsetWidth; bars.forEach((x, i) => { x.style.width = to[i]; }); }
// The panel is gone at once. What fades is an empty shape in its place, which takes no click and says nothing.
function fade(el) {
  const r = el.getBoundingClientRect(); if (calm() || !r.width) return; const g = h("div.gone", { class: el.classList.contains("drawer") ? "side-gone" : "", "aria-hidden": "true" });
  Object.assign(g.style, { left: r.left + "px", top: r.top + "px", width: r.width + "px", height: r.height + "px" }); document.body.append(g); setTimeout(() => g.remove(), 200);
}
function live(el, data, build) {
  if (pressed && el.contains(pressed)) { late.set(el, [data, build]); return; }
  late.delete(el); const now = JSON.stringify(data); if (el._was === now) return; el._was = now;
  const a = document.activeElement, mine = a && el.contains(a), key = mine ? a.dataset.key : null, at = mine && a.selectionStart != null ? [a.selectionStart, a.selectionEnd, a.selectionDirection] : null;
  const bars = () => $$(".progress>i", el), had = calm() ? [] : bars().map(x => x.style.width);
  el.replaceChildren(...[build(data)].flat(9).filter(Boolean));
  if (had.length) { const fresh = bars(); if (fresh.length === had.length) barsGoOn(fresh, had); }
  // A field that the new content takes over as it is loses the keyboard when it is moved, and what a person types next would be lost.
  if (mine && el.contains(a)) { if (document.activeElement !== a) { a.focus({ preventScroll: true }); if (at) a.setSelectionRange(...at); } }
  else if (key) { const again = $$("[data-key]", el).find(x => x.dataset.key === key); if (again) again.focus({ preventScroll: true }); }
}
function modal(cls, build) {
  const d = h("dialog", { class: cls }); let done;
  const answer = new Promise(r => { done = r; }), close = v => { done(v); shut(); }, shut = () => { if (d.open) fade(d); d.close(); };
  d.append(...[build(close)].flat(9).filter(x => x != null && x !== false)); d.addEventListener("close", () => { done(undefined); d.remove(); });
  d.addEventListener("click", e => { if (e.target === d && cls === "drawer") shut(); });
  d.addEventListener("cancel", () => fade(d));
  document.body.append(d); d.showModal(); return { answer, close, el: d };
}
const ask = (title, text, yes, danger) => modal("", close => [h("h2", {}, title), h("p", {}, text), h("div.dialog-actions", {}, button("Voltar", null, () => close(false)), button(yes, null, () => close(true), danger ? "danger" : "primary"))]).answer;
// over: the drawer that this one was opened from. It stays below as it was, with its filters and its place in the list; Voltar and Escape go back to it, the X closes both.
function drawer(title, sub, over) {
  const head = h("div", {}, h("h2", {}, title), h("p", {}, sub)), body = h("div", {}, waiting()), m = modal("drawer", close => h("div.drawer-in", {}, h("header", {}, over && button("", "arrow-left", () => close(), "icon-only", { "aria-label": "Voltar", title: "Voltar a " + $("h2", over.head).textContent, data: { key: "back" } }), head, button("", "x", () => { close(); if (over) over.shut(); }, "icon-only", { "aria-label": "Fechar" })), body));
  if (over) m.el.classList.add("over"); m.shut = () => { m.close(); if (over) over.shut(); };
  m.el.setAttribute("aria-label", title); return { ...m, body, head };
}
function command(text) { const mine = S.hello && S.hello.command; if (mine) text = text.replace(/^reverseforge(?= )/, () => mine); return h("div.cmd", {}, h("code", {}, text), button("Copiar", "copy", async () => { try { await navigator.clipboard.writeText(text); toast("Comando copiado."); } catch { toast("Não foi possível copiar.", true); } }, "small")); }
function spark(canvas, values, color) {
  const r = devicePixelRatio || 1, w = canvas.clientWidth, H = canvas.clientHeight; if (!w) return;
  canvas.width = w * r; canvas.height = H * r; const c = canvas.getContext("2d"); c.scale(r, r); c.strokeStyle = "#263143"; c.lineWidth = 1;
  for (let y = 0.5; y < H; y += (H - 1) / 4) { c.beginPath(); c.moveTo(0, y); c.lineTo(w, y); c.stroke(); }
  const n = 60, pts = values.map((v, i) => v == null ? null : [w - (values.length - 1 - i) * w / (n - 1), H - 2 - v / 100 * (H - 4)]).filter(Boolean);
  if (pts.length < 2) return;
  const g = c.createLinearGradient(0, 0, 0, H); g.addColorStop(0, color + "3d"); g.addColorStop(1, color + "00");
  c.beginPath(); c.moveTo(pts[0][0], H); pts.forEach(p => c.lineTo(...p)); c.lineTo(pts.at(-1)[0], H); c.fillStyle = g; c.fill();
  c.beginPath(); pts.forEach((p, i) => i ? c.lineTo(...p) : c.moveTo(...p)); c.strokeStyle = color; c.lineWidth = 2; c.lineJoin = "round"; c.stroke();
}
