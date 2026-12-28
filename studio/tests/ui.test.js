// The interface in a real browser: first against the real engine, then against a stand-in for states that are hard to reach.
// node studio/tests/ui.test.js [--shots FOLDER]      needs Node 20+, playwright, and Python with Pillow and NumPy
"use strict";
const { chromium } = require("playwright"), { spawn, execFileSync } = require("child_process"), fs = require("fs"), os = require("os"), path = require("path"), assert = require("assert");
const REPO = path.resolve(__dirname, "../.."), PY = process.env.PYTHON || (process.platform === "win32" ? "python" : "python3"), URL_ = require("url").pathToFileURL(path.join(REPO, "studio/ui/index.html")).href;
const at = process.argv.indexOf("--shots"), SHOTS = at > 0 ? path.resolve(process.argv[at + 1]) : null, PAGES = ["overview", "projects", "queue", "reverse", "android", "mods", "textures", "graphics", "releases", "workers", "storage", "settings"];
class Engine {
  constructor(home) { this.home = home; this.start(); }
  start() { this.wait = new Map(); this.n = 0; const p = this.p = spawn(PY, ["-m", "reverseforge.studio"], { cwd: REPO, env: { ...process.env, REVERSEFORGE_HOME: this.home }, stdio: ["pipe", "pipe", "ignore"] }), wait = this.wait; let text = ""; p.stdin.on("error", () => {}); p.stdout.on("data", d => { text += d; for (let i; (i = text.indexOf("\n")) >= 0; text = text.slice(i + 1)) { const r = JSON.parse(text.slice(0, i)); wait.get(r.id)?.ok(r); wait.delete(r.id); } }); p.on("exit", () => { for (const w of wait.values()) w.no(new Error("offline")); wait.clear(); }); }
  call(method, params) { return new Promise((ok, no) => { if (this.p.exitCode !== null || this.p.killed) return no(new Error("offline")); const id = ++this.n; this.wait.set(id, { ok, no }); this.p.stdin.write(JSON.stringify({ id, method, params }) + "\n"); }); }
}
let count = 0; const only = process.env.ONLY;
async function test(name, f) { if (only && !name.includes(only)) return; const t = Date.now(); try { await f(); count++; console.log(`ok    ${name} (${Date.now() - t} ms)`); } catch (e) { console.log(`FAIL  ${name}\n${e.stack}`); process.exitCode = 1; } }
(async () => {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), "rf-ui-")), demo = JSON.parse(execFileSync(PY, [path.join(__dirname, "demo.py"), path.join(base, "d")], { encoding: "utf8" }).trim().split("\n").pop()), engine = new Engine(path.join(demo.base, "home")), browser = await chromium.launch(process.env.BROWSER_CHANNEL ? { channel: process.env.BROWSER_CHANNEL } : {}); let picked = [];
  async function open({ width = 1440, height = 900, scale = 1, shell, motion } = {}) {
    const c = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: scale, locale: "pt-BR", reducedMotion: motion || "reduce" }), p = await c.newPage(); p.problems = []; p.on("pageerror", e => p.problems.push(String(e.stack))); p.on("console", m => { if (m.type() === "error") p.problems.push(m.text()); });
    await p.exposeFunction("__call", shell || ((m, a) => engine.call(m, a))); await p.exposeFunction("__pick", () => picked); await p.exposeFunction("__restart", () => { engine.p.kill(); engine.start(); }); await p.addInitScript(() => { window.__rfShell = { call: (m, a) => window.__call(m, a), pick: k => window.__pick(k), restart: () => window.__restart() }; });
    p.setDefaultTimeout(9000); await p.goto(URL_); if (!shell) await p.waitForFunction(() => S.projects && S.jobs && S.tools && S.hw.length > 0); p.go = async n => { await p.click(`.nav[data-page="${n}"]`); await p.waitForTimeout(250); }; p.project = async id => { await p.selectOption("#project", id); await p.waitForTimeout(250); }; return p;
  }
  const clean = p => assert.deepStrictEqual(p.problems, []), shot = async (p, n) => { if (SHOTS) { fs.mkdirSync(SHOTS, { recursive: true }); await p.screenshot({ path: path.join(SHOTS, n + ".png") }); } };

  await test("every page opens without an error and fits all window sizes", async () => {
    await Promise.all([[1280, 720, 1], [1440, 900, 1], [2560, 1440, 1], [1707, 960, 1.5], [1280, 720, 2], [900, 600, 1]].map(async ([width, height, scale]) => {
      const p = await open({ width, height, scale });
      for (const n of PAGES) {
        await p.go(n).catch(async () => { await p.click("#menu"); await p.go(n); }); assert.ok((await p.textContent("h1")).length > 3);
        const wide = await p.evaluate(() => [document.documentElement.scrollWidth - innerWidth, $("#scroll").scrollWidth - $("#scroll").clientWidth]); assert.ok(wide[0] <= 0 && wide[1] <= 0, `${n} at ${width}: ${wide}`);
        const tall = await p.evaluate(() => $$("#content .tag,#content button.small").filter(e => e.offsetHeight > 44).map(e => e.innerText)); assert.deepStrictEqual(tall, [], n);
      }
      clean(p); await p.context().close();
    }));
  });
  await test("the overview shows what the engine reports", async () => {
    const p = await open({ scale: 2 }); const t = await p.innerText("#content"); for (const x of ["Texture Lab", "Desktop Lab", "Android Lab", "Ampliação de texturas", "Inspeção estática", "Na fila", "Concluída"]) assert.ok(t.includes(x), x);
    assert.strictEqual(await p.innerText(".stat strong"), "3"); await p.waitForTimeout(4500); await shot(p, "visao-geral"); clean(p); await p.context().close();
  });
  await test("projects can be searched, filtered and opened", async () => {
    const p = await open(); await p.go("projects"); await p.fill("input[type=search]", "textu"); assert.strictEqual(await p.locator(".project").count(), 1); await p.fill("input[type=search]", ""); await p.click(".chip:has-text('Cloud')"); assert.ok((await p.innerText("#content")).includes("Nenhum projeto encontrado")); await p.click(".chip:has-text('Todos')");
    await p.click(".project:has-text('Texture Lab')"); await p.waitForSelector("td:has-text('tijolo_parede.png')"); assert.strictEqual(await p.inputValue("#project"), demo.ids["texture-lab"]); clean(p); await p.context().close();
  });
  await test("a new project and files through the dialogs of the system", async () => {
    const p = await open(), long = "Projeto com um nome muito longo para conferir se o layout aguenta textos assim sem quebrar nenhuma parte da janela do Studio"; await p.click("text=Novo projeto"); await p.fill("#np-title", long); assert.match(await p.inputValue("#np-slug"), /^projeto-com-um-nome[a-z-]*$/); assert.ok(await p.isDisabled("button:has-text('Criar projeto')"));
    picked = [demo.base]; await p.click("button:has-text('Escolher pasta')"); await p.fill("#np-slug", "longo"); await p.click("button:has-text('Criar projeto')"); await p.waitForFunction(() => S.projects.length === 4); assert.ok(fs.existsSync(path.join(demo.base, "longo/project.json"))); await p.go("textures"); picked = [path.join(demo.base, "src/pedra_parede.png")]; await p.click("button:has-text('Adicionar texturas')"); await p.waitForSelector(".thumb[aria-pressed=true]");
    for (const n of ["overview", "projects", "queue"]) { await p.go(n); assert.ok(await p.evaluate(() => $("#scroll").scrollWidth <= $("#scroll").clientWidth)); }
    picked = [demo.base]; await p.go("projects"); await p.click("button:has-text('Abrir pasta')"); await p.waitForSelector("#toast.bad"); clean(p); await p.context().close();
  });
  await test("the mode changes only after a confirmation", async () => {
    const p = await open(); await p.project(demo.ids["android-lab"]); await p.click("[data-mode=hybrid]"); await p.click("dialog button:has-text('Voltar')"); await p.waitForTimeout(200); assert.strictEqual(await p.getAttribute("[data-mode=local]", "aria-pressed"), "true"); await p.click("[data-mode=hybrid]"); await p.click("dialog button:has-text('Mudar modo')"); await p.waitForSelector("[data-mode=hybrid][aria-pressed=true]"); const r = await engine.call("projects.show", { project: demo.ids["android-lab"] }); assert.strictEqual(r.result.mode, "hybrid"); clean(p); await p.context().close();
  });
  await test("a job can be cancelled, repeated and inspected", async () => {
    const p = await open(); await p.go("queue"); await p.click(".chip:has-text('Na fila')"); await p.click(`.job[data-key="${demo.waiting}"]`); await p.click(".drawer button:has-text('Cancelar tarefa')"); await p.click("dialog:not(.drawer) button:has-text('Cancelar tarefa')"); await p.click(".drawer button:has-text('Repetir')"); await p.waitForSelector(".drawer .tag:has-text('Na fila')");
    await p.keyboard.press("Escape"); await p.waitForSelector(".drawer", { state: "detached" }); await p.click(".chip:has-text('Todas')"); await p.click(`.job[data-key="${demo.done}"]`); await p.waitForSelector(".drawer .log"); assert.ok((await p.innerText(".drawer")).includes("image.png")); clean(p); await p.context().close();
  });
  await test("the texture lab compares the original with the result", async () => {
    const p = await open({ scale: 2 }); await p.project(demo.ids["texture-lab"]); await p.go("textures"); await p.waitForFunction(() => /256×256 → 512×512/.test($(".view-tools").innerText)); assert.ok((await p.innerText(".view")).includes("Lanczos 2×")); assert.strictEqual(await p.locator(".thumb").count(), 3);
    const pixel = () => p.evaluate(() => { const c = $(".view canvas"), d = c.getContext("2d").getImageData(0, 0, c.width, c.height).data; let h = 0; for (let i = 0; i < d.length; i += 997) h = (h * 31 + d[i]) | 0; return h; }), a = await pixel(); await p.evaluate(() => { const r = $(".view-tools input[type=range]"); r.value = 20; r.dispatchEvent(new Event("input")); }); assert.notStrictEqual(await pixel(), a); await p.evaluate(() => { const r = $(".view-tools input[type=range]"); r.value = 50; r.dispatchEvent(new Event("input")); });
    await p.click("button:has-text('1:1')"); assert.match(await p.innerText(".view-tools"), /zoom 100%/); await p.focus(".view canvas"); const b = await pixel(); await p.keyboard.press("ArrowRight"); assert.notStrictEqual(await pixel(), b); await p.click("button:has-text('Ajustar')");
    await p.locator(".thumb").first().click(); await p.selectOption("#t-class", "normal"); assert.strictEqual(await p.inputValue("#t-how"), "lanczos"); await p.selectOption("#t-class", "color"); await p.selectOption("#t-form", "bc5"); await p.waitForSelector(".fits:has-text('Combinação não aceita')"); await p.selectOption("#t-form", "png"); await p.waitForSelector(".fits b.teal"); await shot(p, "laboratorio-de-texturas");
    await p.selectOption("#t-scale", "4"); await p.waitForSelector(".fits b.teal"); await p.click("button:has-text('Adicionar à fila')"); await p.click("dialog button:has-text('Voltar')"); assert.strictEqual((await engine.call("jobs.list", { project: demo.ids["texture-lab"] })).result.total, 3); clean(p); await p.context().close();
  });
  await test("the keyboard reaches everything and the focus is visible", async () => {
    const p = await open(); await p.keyboard.press("Tab"); assert.strictEqual(await p.evaluate(() => document.activeElement.className), "skip"); for (let i = 0; i < 3; i++) await p.keyboard.press("Tab"); assert.strictEqual(await p.evaluate(() => document.activeElement.dataset.page), "queue"); assert.notStrictEqual(await p.evaluate(() => getComputedStyle(document.activeElement).outlineStyle), "none"); await p.keyboard.press("Enter"); assert.strictEqual(await p.innerText("h1"), "Fila de tarefas");
    const nameless = await p.evaluate(async pages => { const bad = []; for (const n of pages) { App.go(n); await new Promise(r => setTimeout(r, 200)); for (const e of $$("button,select,input,canvas")) if (e.offsetParent && !(e.innerText || "").trim() && !e.getAttribute("aria-label") && !(e.labels && e.labels.length)) bad.push(n + " " + e.outerHTML.slice(0, 80)); } return bad; }, PAGES); assert.deepStrictEqual(nameless, []); clean(p); await p.context().close();
  });
  await test("text has enough contrast", async () => {
    const p = await open(), bad = await p.evaluate(async pages => {
      const lum = c => { const v = c.map(x => { x /= 255; return x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; }); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; }, rgb = s => (s.match(/[\d.]+/g) || []).map(Number), out = new Set();
      const back = e => { for (; e; e = e.parentElement) { const s = getComputedStyle(e), g = s.backgroundImage.match(/rgb\([^)]*\)/), c = rgb(s.backgroundColor); if (g) return rgb(g[0]); if (c.length === 3 || c[3] > .9) return c.slice(0, 3); } return [9, 12, 18]; };
      for (const n of pages) { App.go(n); await new Promise(r => setTimeout(r, 200)); for (const e of $$("body *")) { if (!e.offsetParent || !e.getClientRects().length || e.disabled || e.closest(":disabled") || ![...e.childNodes].some(t => t.nodeType === 3 && t.data.trim())) continue; const a = lum(rgb(getComputedStyle(e).color).slice(0, 3)), b = lum(back(e)), r = (Math.max(a, b) + .05) / (Math.min(a, b) + .05); if (r < 4.5) out.add(`${n} ${e.className || e.tagName} ${r.toFixed(2)} ${e.textContent.slice(0, 30)}`); } } return [...out];
    }, PAGES); assert.deepStrictEqual(bad, []); await p.context().close();
  });
  await test("the window survives the end of the engine and connects again", async () => {
    const p = await open(); engine.p.kill(); await p.waitForSelector("#offline:not([hidden])", { timeout: 9000 }); assert.ok((await p.innerText("#engine")).includes("desconectado")); await p.click("#reconnect"); await p.waitForSelector("#offline", { state: "hidden" }); await p.waitForSelector("#toast:has-text('reconectado')"); await p.go("queue"); assert.ok(await p.locator(".job").count() > 0); clean(p); await p.context().close();
  });
  // ---- a stand-in: empty, broken and hostile answers, and a GPU that this computer does not have
  const hello = { protocol: 1, engine: "test", platform: "linux", methods: {} }, tools = { os: "windows", arch: "amd64", python: "3.13", engine: "test", ram_bytes: 34359738368, disk_free_bytes: 1e11, tools: [], packages: [], gpus: [{ name: "NVIDIA GeForce RTX 5070", vram_bytes: 12820938752, family: "Blackwell" }], gpu_check: null }, hw = { cpu_percent: 12, cpus: 12, ram_used_bytes: 14e9, ram_bytes: 34e9, disk_free_bytes: 1e11, disk_bytes: 5e11, gpus: [{ name: "NVIDIA GeForce RTX 5070", load_percent: 78, vram_used_bytes: 8.4e9, vram_bytes: 12.8e9, temperature_c: 61, power_w: null }] };
  const fake = more => async (m, a) => { const r = { hello, "tools.list": tools, "hardware.sample": hw, "drive.status": { connected: false }, "projects.list": { projects: [] }, "jobs.list": { jobs: [], total: 0, counts: {}, problems: [] }, "workers.list": { projects: [] }, "textures.models": { models: [], classes: {} }, "credentials.status": { store: null, reason: "none", credentials: {} }, "setup.status": { running: false, result: null, log: "" }, "setup.plan": { folder: "x", text: "Nothing was changed." }, ...more }[m]; return typeof r === "function" ? r(a) : r === undefined ? { error: { code: "invalid", message: "Unknown method" } } : r.error ? r : { result: r }; };
  await test("empty states explain the next step", async () => {
    const p = await open({ shell: fake() }); await p.waitForSelector("text=Nenhum projeto aberto"); assert.ok(await p.isDisabled("#project")); assert.ok(await p.isDisabled("[data-mode=local]")); assert.ok((await p.innerText("#content")).includes("RTX 5070")); assert.ok((await p.innerText("#content")).includes("61 °C")); for (const n of PAGES) await p.go(n); await p.click("button:has-text('Preparar este computador')"); await p.waitForSelector("dialog button:has-text('Instalar'):not([disabled])"); clean(p); await p.context().close();
  });
  await test("answers of the engine are never read as HTML", async () => {
    const evil = "<img src=x onerror=window.hacked=1>", job = { job_id: "J-" + "0".repeat(24), type: evil, mode: "local", state: "failed", attempt: 1, error: evil, progress: null, project: "a".repeat(32), project_title: evil };
    const p = await open({ shell: fake({ "projects.list": { projects: [{ id: "a".repeat(32), folder: evil, state: "ok", title: evil, slug: "a", mode: "local", files: 1, bytes: 1, stored_bytes: 0, cache_bytes: 0, cache_limit: 1, jobs: {}, results: 0, tasks: {}, worker: false }] }, "jobs.list": { jobs: [job], total: 1, counts: { failed: 1 }, problems: [] }, "files.list": { files: [{ id: "A-" + "0".repeat(16), path: "inputs/" + evil, size: 1, stored: [], local: "present", image: false, kind: "original" }], total: 1 } }) });
    await p.waitForSelector(".job"); for (const n of PAGES) await p.go(n); assert.strictEqual(await p.evaluate(() => window.hacked), undefined); assert.strictEqual(await p.locator("#content img").count(), 0); clean(p); await p.context().close();
  });
  await test("errors and missing permission are shown, nothing is claimed", async () => {
    const row = { id: "a".repeat(32), folder: "x", state: "ok", title: "P", slug: "p", mode: "local", files: 1, bytes: 1, stored_bytes: 0, cache_bytes: 0, cache_limit: 1, jobs: {}, results: 0, tasks: {}, worker: false }; const p = await open({ shell: fake({ "projects.list": { projects: [row] }, "files.list": { error: { code: "system", message: "PermissionError: Access is denied" } }, "projects.mode": { error: { code: "invalid", message: "Cloud mode needs a connected Google Drive." } } }) });
    await p.waitForSelector(".project"); await p.go("textures"); await p.waitForSelector(".problem:has-text('Access is denied')"); await p.click("[data-mode=cloud]"); await p.click("dialog button:has-text('Mudar modo')"); await p.waitForSelector("#toast.bad:has-text('Google Drive conectado')"); assert.strictEqual(await p.getAttribute("[data-mode=cloud]", "aria-pressed"), "false"); clean(p); await p.context().close();
  });
  await browser.close(); engine.p.stdin.end(); try { fs.rmSync(base, { recursive: true, force: true, maxRetries: 5 }); } catch { /* a temporary folder */ }
  console.log(`${count} passed`); if (process.exitCode) console.log("UI_FAILED"); else console.log("UI_OK"); process.exit();
})();
