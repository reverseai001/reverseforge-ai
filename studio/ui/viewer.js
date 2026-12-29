"use strict";
// Before/after view of one texture. Both sides share zoom and position. Above 2048 pixels, the visible part is loaded again at full size.
class Viewer {
  constructor() {
    this.canvas = h("canvas", { tabIndex: 0, role: "img", "aria-label": "Comparação entre original e resultado. Setas movem, mais e menos mudam o zoom." });
    this.line = h("div.split", {}, h("i", { "aria-hidden": "true" }, "↔"));
    this.left = h("span.label.left"); this.right = h("span.label.right");
    this.box = h("div.view", {}, this.canvas, this.line, this.left, this.right);
    this.range = h("input", { type: "range", min: 0, max: 100, value: 50, "aria-label": "Divisor da comparação", oninput: () => { this.split = this.range.value / 100; this.draw(); } });
    this.info = h("span", { role: "status" });
    this.channel = h("select", { "aria-label": "Canal mostrado", onchange: () => this.load() }, [["", "Cor"], ["r", "Vermelho (R)"], ["g", "Verde (G)"], ["b", "Azul (B)"], ["a", "Alfa (A)"]].map(([v, t]) => h("option", { value: v }, t)));
    this.tools = h("div.view-tools", {}, this.range, button("Ajustar", "maximize", () => this.fit(), "small"), button("1:1", null, () => this.zoomTo(1), "small", { title: "Um pixel do resultado para cada pixel da tela" }), button("", "zoom-out", () => this.zoomTo(this.zoom / 1.5), "small icon-only", { "aria-label": "Diminuir zoom" }), button("", "zoom-in", () => this.zoomTo(this.zoom * 1.5), "small icon-only", { "aria-label": "Aumentar zoom" }), this.channel, this.info);
    this.split = 0.5; this.zoom = 1; this.x = this.y = 0.5; this.sides = [null, null]; this.turn = 0;
    const c = this.box;
    // The divider and the picture have their own drags. Each keeps the point where it was taken hold of, so that nothing jumps.
    this.drag(this.line, e => { const at = this.at(e) - this.split; return m => { this.split = Math.max(0, Math.min(1, this.at(m) - at)); this.range.value = this.split * 100; this.draw(); }; });
    this.drag(c, e => { let { clientX, clientY } = e; return m => { const [w, H] = this.size(); this.x -= (m.clientX - clientX) / w; this.y -= (m.clientY - clientY) / H; ({ clientX, clientY } = m); this.moved(); }; });
    // Selected text would start a drag of the browser, which takes the pointer away in the middle of a movement.
    c.addEventListener("dragstart", e => e.preventDefault());
    c.addEventListener("wheel", e => { e.preventDefault(); this.zoomTo(this.zoom * (e.deltaY < 0 ? 1.2 : 1 / 1.2)); }, { passive: false });
    this.canvas.addEventListener("keydown", e => { const s = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key]; if (s) { const [w, H] = this.size(); this.x += s[0] * 40 / w; this.y += s[1] * 40 / H; this.moved(); } else if (e.key === "+" || e.key === "=") this.zoomTo(this.zoom * 1.2); else if (e.key === "-") this.zoomTo(this.zoom / 1.2); else if (e.key === "0") this.fit(); else return; e.preventDefault(); });
    this.watch = new ResizeObserver(() => this.fitted ? this.fit() : this.draw()); this.watch.observe(this.box);
  }
  // Position of the pointer over the picture, 0 to 1. The border does not count.
  at(e) { return (e.clientX - this.box.getBoundingClientRect().left - this.box.clientLeft) / this.box.clientWidth; }
  drag(el, start) {
    let move = null, id = null;
    el.addEventListener("pointerdown", e => { if (move || e.button) return; e.stopPropagation(); id = e.pointerId; move = start(e); el.setPointerCapture(id); });
    el.addEventListener("pointermove", e => { if (move && e.pointerId === id) move(e); });
    for (const n of ["pointerup", "pointercancel", "lostpointercapture"]) el.addEventListener(n, e => { if (e.pointerId === id) move = null; });
  }
  size() { const o = this.whole || [1, 1], r = devicePixelRatio || 1; return [o[0] * this.zoom / r, o[1] * this.zoom / r]; }
  async show(before, after, labels) { this.source = [before, after]; this.left.textContent = labels[0]; this.right.textContent = labels[1]; this.whole = null; this.fitted = true; await this.load(); }
  async get(source, region) {
    const p = { ...source, side: 2048 }; if (region) p.region = region; if (this.channel.value) p.channel = this.channel.value;
    const r = await rf.call("images.show", p), img = new Image(); img.src = "data:image/png;base64," + r.png; await img.decode();
    return { ...r, png: null, img };
  }
  async load() {
    if (!this.source) return; const turn = ++this.turn; this.info.textContent = "Carregando…";
    try { const s = await Promise.all(this.source.map((x, i) => this.get(x).catch(e => { if (i || e.code !== "not_found") throw e; return null; }))); if (turn !== this.turn) return; if (!s[0]) this.left.textContent = "O original não está mais no projeto"; this.sides = s; this.whole = [s[1].width, s[1].height]; if (this.fitted) this.fit(); else this.moved(); }
    catch (e) { if (turn === this.turn) { this.sides = [null, null]; this.draw(); this.info.textContent = explain(e).text; } }
  }
  fit() { if (!this.whole) return; const r = devicePixelRatio || 1; this.zoom = Math.min(this.box.clientWidth * r / this.whole[0], this.box.clientHeight * r / this.whole[1]); this.x = this.y = 0.5; this.moved(); this.fitted = true; }
  zoomTo(z) { this.zoom = Math.max(0.05, Math.min(32, z)); this.moved(); }
  moved() { this.fitted = false; this.x = Math.max(0, Math.min(1, this.x)); this.y = Math.max(0, Math.min(1, this.y)); this.draw(); clearTimeout(this.timer); this.timer = setTimeout(() => this.sharpen(), 250); }
  // The visible part as [x, y, width, height] between 0 and 1.
  visible() { const [w, H] = this.size(), a = Math.max(0, this.x - this.box.clientWidth / 2 / w), b = Math.max(0, this.y - this.box.clientHeight / 2 / H), c = Math.min(1, this.x + this.box.clientWidth / 2 / w), d = Math.min(1, this.y + this.box.clientHeight / 2 / H); return [a, b, c - a, d - b]; }
  async sharpen() {
    if (!this.whole || !this.box.isConnected) return; const v = this.visible(), turn = this.turn; if (v[2] <= 0 || v[3] <= 0) return;
    await Promise.all(this.sides.map(async (s, i) => {
      if (!s || s.shown[0] >= s.width || this.zoom * this.whole[0] <= s.shown[0] * 1.05) return;
      try { const d = await this.get(this.source[i], v); if (turn === this.turn && this.sides[i] === s) { s.detail = d; this.draw(); } } catch { /* the smaller picture stays */ }
    }));
  }
  draw() {
    const c = this.canvas, r = devicePixelRatio || 1, W = this.box.clientWidth, H = this.box.clientHeight; if (!W) return;
    c.width = Math.round(W * r); c.height = Math.round(H * r); const g = c.getContext("2d"); g.scale(c.width / W, c.height / H); const cut = this.split * W; this.line.style.left = cut + "px";
    if (!this.whole || !this.sides[1]) return;
    const [w, hh] = this.size(), x = W / 2 - this.x * w, y = H / 2 - this.y * hh;
    this.sides.forEach((s, i) => {
      if (!s) return;
      g.save(); g.beginPath(); i ? g.rect(cut, 0, W - cut, H) : g.rect(0, 0, cut, H); g.clip();
      g.beginPath(); g.rect(x, y, w, hh); g.clip(); g.fillStyle = "#1b2433"; g.fillRect(0, 0, W, H); g.fillStyle = "#141b27"; for (let a = 0; a < W; a += 12) for (let b = (a / 12 % 2) * 12; b < H; b += 24) g.fillRect(a, b, 12, 12);
      g.imageSmoothingEnabled = w * r / s.width < 3; g.imageSmoothingQuality = "high"; g.drawImage(s.img, x, y, w, hh);
      const d = s.detail; if (d) g.drawImage(d.img, x + d.box[0] / d.width * w, y + d.box[1] / d.height * hh, (d.box[2] - d.box[0]) / d.width * w, (d.box[3] - d.box[1]) / d.height * hh);
      g.restore();
    });
    const [a, b] = this.sides; this.info.textContent = `${a ? `${a.width}×${a.height} → ` : ""}${b.width}×${b.height} · zoom ${num(this.zoom * 100, 0)}%`;
  }
}
