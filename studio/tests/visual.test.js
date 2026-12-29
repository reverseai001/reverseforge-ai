// Keeps the look of the Studio as the owner approved it: PR #35 is the reference, PR #41 the implementation.
// node studio/tests/visual.test.js [--accept [PAGE]] [--ui FOLDER] [--shots FOLDER]
//
// Two checks. style.json holds exact values: colors, type, sizes, spacing, corners, and the order of the navigation. The
// pictures of the pages are compared in blocks of 24 pixels. 13% may differ, a limit that the owner chose on 2026-12-29; more needs a yes of the owner.
// New features may add rules, pages and entries. --accept writes a new baseline, or with PAGE only this
// picture and the exact values: only after the owner agreed to the change.
"use strict";
const { chromium } = require("playwright"), { spawn, execFileSync } = require("child_process"), fs = require("fs"), os = require("os"), path = require("path"), { pathToFileURL } = require("url");
const REPO = path.resolve(__dirname, "../.."), PY = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3"), after = n => { const i = process.argv.indexOf(n); return i > 0 ? path.resolve(process.argv[i + 1]) : null; };
const UI = after("--ui") || path.join(REPO, "studio/ui"), SHOTS = after("--shots"), ACCEPT = process.argv.includes("--accept"), ONE = ACCEPT && process.argv[process.argv.indexOf("--accept") + 1], BASE = path.join(__dirname, "visual"), BLOCK = 24;
const PAGES = { overview: "Visão geral", projects: "Projetos", queue: "Fila de tarefas", chat: "Chat com IA", reverse: "Engenharia reversa", android: "Android", mods: "Mods & jogos", textures: "Texturas IA", graphics: "Gráficos & GPU", releases: "Builds & releases", workers: "Workers", accounts: "Contas de IA", storage: "Armazenamento", settings: "Configurações", diagnostics: "Diagnóstico", develop: "Desenvolvimento" };
// These two show what happened before. They always get the same answers of an engine, so that only a change of the look counts.
const FIXED = JSON.parse(fs.readFileSync(path.join(BASE, "pages.json"), "utf8")), STILL = { diagnostics: ["diagnostics.overview", "diagnostics.search"], develop: ["teams.show", "teams.checkpoints", "chats.tokens", "agents.list", "agents.usage"] };
// Where to look for each part, and what must stay the same there.
const PARTS = {
  overview: ["body", ".shell", ".side", ".brand", ".mark", ".brand b", ".brand small", ".nav-label", ".nav", ".nav.active", ".side-foot", ".dot", ".top", ".crumb", ".pick select", ".mode", ".mode button", ".mode button[aria-pressed=true]", ".content", ".heading", "h1", ".heading p", "button.primary", ".card", ".card-head", ".card-head h2", ".stats", ".stat", ".stat strong", ".cols", ".job", ".job-icon", ".job-title", ".job-meta", ".progress", ".progress i", ".metric", ".tag", ".project", ".project strong"],
  queue: [".tools", ".chips", ".chip", ".chip[aria-pressed=true]", "input[type=search]"],
  textures: [".lab", ".view", ".view .split", ".view .split i", ".view .label", ".view-tools", ".thumbs", ".thumb", ".thumb[aria-pressed=true]", ".thumb .check", ".thumb .pic", ".controls", ".controls label", ".controls select", ".fits"],
  storage: [".pair", "button.small"],
};
const PROPS = ["color", "backgroundColor", "backgroundImage", "borderTopColor", "borderTopWidth", "borderTopLeftRadius", "boxShadow", "fontFamily", "fontSize", "fontWeight", "letterSpacing", "lineHeight", "textTransform", "paddingTop", "paddingRight", "paddingBottom", "paddingLeft", "marginTop", "marginBottom", "gap", "display"];
// Numbers and times that change from run to run.
const MOVING = "#engine small,.metric,canvas.spark,.hw-title,.job-meta,.job .status,.project small,.stat small,.stat strong,.log,.cmd,.usage .cmd,td,.pair b,.steps small,#content .note{visibility:hidden!important}*{caret-color:transparent!important}.still .heading p{white-space:nowrap;overflow:hidden}.still .marks small{height:36px;overflow:hidden}";
// The last two rules: a wider font must not move all that is below by one line. With the font of the baseline they change nothing.

// Two values for each block: the difference of the mean colors, and the mean of the differences of the pixels. The second one
// also sees parts that changed places, where the first one adds up to nothing. It is higher anyway, because of the edges of letters.
const DIFFER = async ([a, b, B, most = 20]) => {
  const get = async d => { const i = new Image(); i.src = d; await i.decode(); const c = document.createElement("canvas"); c.width = i.width; c.height = i.height; const g = c.getContext("2d"); g.drawImage(i, 0, 0); return g.getImageData(0, 0, c.width, c.height); };
  const [x, y] = [await get(a), await get(b)]; if (x.width !== y.width || x.height !== y.height) return { share: 1, worst: 255, moved: 255, all: [] };
  let bad = 0, worst = 0, moved = 0, where = null; const all = [];
  for (let Y = 0; Y < x.height; Y += B) for (let X = 0; X < x.width; X += B) {
    const d = [0, 0, 0], e = [0, 0, 0]; let n = 0; for (let j = Y; j < Math.min(Y + B, x.height); j++) for (let i = X; i < Math.min(X + B, x.width); i++) { const q = (j * x.width + i) * 4; for (let k = 0; k < 3; k++) { const v = x.data[q + k] - y.data[q + k]; d[k] += v; e[k] += Math.abs(v); } n++; }
    const m = Math.max(...d.map(v => Math.abs(v) / n)), t = Math.max(...e) / n; all.push(t); if (m > 14 || t > most) bad++; if (t > moved) { moved = t; where = [X, Y]; } worst = Math.max(worst, m);
  }
  return { share: bad / all.length, worst, moved, where, all };
};
// Bright and dark parts inside of a block change places: the mean color stays, and the check must still see it.
async function checkTheCheck(page) {
  const [a, b] = await page.evaluate(() => [0, 1].map(turn => { const c = document.createElement("canvas"); c.width = 240; c.height = 96; const g = c.getContext("2d"); g.fillStyle = "#0a0e17"; g.fillRect(0, 0, 240, 96); for (let x = 0; x < 240; x += 24) { g.fillStyle = "#a99bff"; g.fillRect(x + (turn ? 12 : 0), 0, 12, 96); } return c.toDataURL("image/png"); }));
  const same = await page.evaluate(DIFFER, [a, a, BLOCK]), swapped = await page.evaluate(DIFFER, [a, b, BLOCK]); if (same.share !== 0 || swapped.worst > 1 || swapped.share !== 1) throw new Error("The comparison of pictures does not see parts that changed places: " + JSON.stringify([same.share, swapped.share, swapped.worst]));
}

(async () => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), "rf-look-")), demo = JSON.parse(execFileSync(PY, [path.join(__dirname, "demo.py"), path.join(base, "d")], { encoding: "utf8" }).trim().split("\n").pop());
  const engine = spawn(PY, [path.join(__dirname, "engine_with_agents.py"), path.join(base, "agents")], { cwd: REPO, env: { ...process.env, REVERSEFORGE_HOME: path.join(demo.base, "home") }, stdio: ["pipe", "pipe", "ignore"] }), wait = new Map(); let n = 0, text = "";
  engine.stdout.on("data", d => { text += d; for (let i; (i = text.indexOf("\n")) >= 0; text = text.slice(i + 1)) { const r = JSON.parse(text.slice(0, i)); wait.get(r.id)(r); wait.delete(r.id); } });
  const call = (method, params) => new Promise(ok => { wait.set(++n, ok); engine.stdin.write(JSON.stringify({ id: n, method, params }) + "\n"); });
  const browser = await chromium.launch(process.env.BROWSER_CHANNEL ? { channel: process.env.BROWSER_CHANNEL } : {}), wrong = [];
  try {
    const c = await browser.newContext({ viewport: { width: 1440, height: 900 }, locale: "pt-BR", timezoneId: "UTC", reducedMotion: "reduce" }), p = await c.newPage(); p.setDefaultTimeout(9000);
    await p.exposeFunction("__call", call); await p.addInitScript(() => { window.__rfShell = { call: async (m, a) => window.__still && window.__still[m] ? { result: window.__still[m] } : window.__call(m, a), pick: async () => [], restart: async () => {} }; });
    await p.goto(pathToFileURL(path.join(UI, "index.html")).href); await p.waitForFunction(() => S.projects && S.jobs && S.tools && S.hw.length > 0); await p.selectOption("#project", demo.ids["texture-lab"]); await p.addStyleTag({ content: MOVING }).catch(async () => { await p.evaluate(t => { const s = new CSSStyleSheet(); s.replaceSync(t); document.adoptedStyleSheets = [s]; }, MOVING); });
    if (!await p.evaluate(() => getComputedStyle($("#engine small")).visibility === "hidden")) await p.evaluate(t => { const s = new CSSStyleSheet(); s.replaceSync(t); document.adoptedStyleSheets = [s]; }, MOVING);
    const known = Object.keys(PAGES), style = { frame: await p.evaluate(known => {
      const box = s => { const r = $(s).getBoundingClientRect(); return [r.left, r.top, r.width].map(Math.round); }, root = getComputedStyle(document.documentElement), names = "bg side panel panel2 line line2 ink soft muted violet teal amber danger shadow radius".split(" ").map(n => "--" + n);
      // Entries are listed with the group they are in. Only the known ones count, in their order.
      let group = ""; const nav = []; for (const e of $("#side").children) { if (e.className === "nav-label") group = e.textContent; else if (e.dataset.page && known.includes(e.dataset.page)) nav.push([group, e.dataset.page, $("span", e).textContent, $("use", e).getAttribute("href")]); }
      const m = document.createElement("canvas").getContext("2d"); m.font = root.fontSize + " " + root.fontFamily; const text = m.measureText("ReverseForge Studio: Visão geral 0123456789").width;
      return { text, side: box(".side"), top: box(".top"), colors: Object.fromEntries(names.map(k => [k, root.getPropertyValue(k).trim()])), modes: $$("#mode button").map(b => b.textContent), nav };
    }, known), parts: {} }, shots = {}; style.text = style.frame.text; delete style.frame.text;
    for (const [name, title] of Object.entries(PAGES)) {
      await p.evaluate(still => { window.__still = still; document.body.classList.toggle("still", !!still); }, STILL[name] ? Object.fromEntries(STILL[name].map(m => [m, FIXED[m]])) : null);
      if (name === "develop") await p.evaluate(id => { App.team = id; App.go("develop"); }, FIXED["teams.show"].team.id); else await p.click(`.nav[data-page="${name}"]`); await p.mouse.move(700, 890); await p.waitForFunction(t => $("h1").textContent.trim().length && $("#crumb").textContent === t, title);
      await p.waitForFunction(() => !$("#content [aria-busy=true]")); if (name === "accounts") await p.waitForSelector(".usage .cmd", { state: "attached" }); if (name === "chat") await p.waitForSelector(".ideas"); if (name === "diagnostics") await p.waitForSelector("[data-key=dg-clear]"); if (name === "develop") await p.waitForSelector(".marks .store-row"); if (name === "textures") { await p.waitForFunction(() => /256×256 → 512×512/.test($(".view-tools").innerText)); await p.waitForTimeout(400); if (!await p.locator(".thumb[aria-pressed=true]").count()) await p.locator(".thumb").first().click(); await p.waitForFunction(() => $(".fits") && $(".fits").textContent.length > 20); }
      await p.waitForTimeout(150); await p.evaluate(() => document.activeElement && document.activeElement.blur());
      if (PARTS[name]) Object.assign(style.parts, await p.evaluate(([parts, props]) => Object.fromEntries(parts.map(s => { const e = $(s); if (!e) return [s, null]; const c = getComputedStyle(e); return [s, Object.fromEntries(props.filter(k => k !== "marginTop" || s !== ".side-foot").map(k => [k, c[k]]))]; })), [PARTS[name], PROPS]));
      // The sidebar is checked by values, so that a new entry there does not move every picture.
      shots[name] = await p.screenshot({ clip: { x: 226, y: 0, width: 1214, height: 900 } });
    }
    const blank = await c.newPage(); await checkTheCheck(blank); const webp = png => blank.evaluate(async d => { const i = new Image(); i.src = d; await i.decode(); const c = document.createElement("canvas"); c.width = i.width; c.height = i.height; c.getContext("2d").drawImage(i, 0, 0); return c.toDataURL("image/webp", 0.72).split(",")[1]; }, "data:image/png;base64," + png.toString("base64"));
    if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); for (const [k, v] of Object.entries(shots)) fs.writeFileSync(path.join(SHOTS, `visual-${k}.png`), v); }
    if (ACCEPT) {
      fs.mkdirSync(BASE, { recursive: true }); fs.writeFileSync(path.join(BASE, "style.json"), JSON.stringify(style, null, 1) + "\n"); for (const [k, v] of Object.entries(shots)) if (!(ONE in PAGES) || k === ONE) fs.writeFileSync(path.join(BASE, k + ".webp"), Buffer.from(await webp(v), "base64")); console.log("New baseline written. It needs the agreement of the owner."); return;
    }
    const compare = (a, b, at) => { if (a && b && typeof a === "object" && typeof b === "object") { for (const k of Object.keys(a)) compare(a[k], b[k], at ? `${at} › ${k}` : k); if (Array.isArray(a) && a.length !== b.length) wrong.push(`${at}: ${b.length} instead of ${a.length}`); } else if (a !== b) wrong.push(`${at}: ${JSON.stringify(b)} instead of ${JSON.stringify(a)}`); };
    const known_ = JSON.parse(fs.readFileSync(path.join(BASE, "style.json"), "utf8")), same = Math.abs(known_.text - style.text) < 1, limit = 0.13; delete known_.text; compare(known_, style, ""); console.log(same ? "The font is the one of the baseline." : "This system has another font than the baseline.");
    for (const [k, v] of Object.entries(shots)) {
      const r = await blank.evaluate(DIFFER, ["data:image/webp;base64," + fs.readFileSync(path.join(BASE, k + ".webp")).toString("base64"), "data:image/png;base64," + v.toString("base64"), BLOCK, same ? 20 : 40]);
      console.log(`${k.padEnd(10)} ${(r.share * 100).toFixed(2)}% of the blocks differ, at most ${r.worst.toFixed(1)} in the mean and ${r.moved.toFixed(1)} by pixel${r.where ? " at " + r.where : ""}`); if (process.env.DEBUG_LOOK) console.log([...r.all].sort((a, b) => b - a).slice(0, 60).map(v => v.toFixed(0)).join(' ')); if (r.share > limit) wrong.push(`${k}: ${(r.share * 100).toFixed(1)}% of the picture differs`);
    }
    if (wrong.length) { console.log(wrong.slice(0, 60).map(w => "FAIL  " + w).join("\n")); process.exitCode = 1; } else console.log("VISUAL_OK");
  } finally { await browser.close(); engine.stdin.end(); await new Promise(r => { engine.on("exit", r); setTimeout(r, 4000); }); fs.rmSync(base, { recursive: true, force: true, maxRetries: 5 }); }
})().catch(e => { console.log(e.stack); process.exitCode = 1; });
