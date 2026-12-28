// The installed window on Windows, driven through the debugging port of WebView2. The port exists only in this test.
// node studio/tests/window.test.js PATH_OF_EXE SCREENSHOT
"use strict";
const { chromium } = require("playwright"), { spawn, execFileSync } = require("child_process"), assert = require("assert");
(async () => {
  const [exe, shot] = process.argv.slice(2), t = Date.now(), p = spawn(exe, [], { env: { ...process.env, WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS: "--remote-debugging-port=9333" }, stdio: ["ignore", "inherit", "inherit"] }); let b;
  try {
    while (!b) { try { b = await chromium.connectOverCDP("http://127.0.0.1:9333"); } catch (e) { if (Date.now() - t > 40000) throw e; await new Promise(r => setTimeout(r, 200)); } }
    let page; while (!(page = b.contexts().flatMap(c => c.pages())[0])) { if (Date.now() - t > 40000) throw new Error("no page"); await new Promise(r => setTimeout(r, 100)); } await page.waitForFunction(() => typeof S !== "undefined" && S.projects && S.tools && S.hw.length > 0, null, { timeout: 60000 }); console.log("ready after", Date.now() - t, "ms");
    assert.match(await page.innerText("#engine"), /Motor conectado/); const r = await page.evaluate(async () => { const x = await rf.call("tools.list"), h = S.hw.at(-1); return { hello: S.hello, os: x.os, packages: x.packages, ram: h.ram_used_bytes, plan: await rf.call("setup.plan", { ghidra: false, upscale: "gpu" }), blocked: await fetch("https://example.com").then(() => false, () => true) }; });
    console.log(JSON.stringify({ ...r, hello: r.hello.engine, plan: r.plan.text })); assert.strictEqual(r.os, "windows"); for (const n of ["numpy", "pillow", "etcpak"]) assert.ok(r.packages.includes(n), n); assert.ok(r.ram > 0 && r.blocked); assert.match(r.plan.text, /Nothing was changed/);
    const line = await page.evaluate(() => S.hello.command); console.log(line); assert.ok(line.includes("engine"), "the installed Python"); assert.match(execFileSync("powershell", ["-NoProfile", "-Command", line + " capabilities"], { encoding: "utf8", cwd: process.env.TEMP }), /etcpak/);
    await page.screenshot({ path: shot }); console.log("WINDOW_OK");
  } catch (e) { console.log("WINDOW_FAILED", e.stack); process.exitCode = 1;
    try { console.log("exit code", p.exitCode); console.log(execFileSync("powershell", ["-NoProfile", "-Command", `
      Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'webview2|reverseforge|python' } | ForEach-Object { "$($_.ProcessId) $($_.ParentProcessId) $($_.CommandLine)".Substring(0, [Math]::Min(700, "$($_.ProcessId) $($_.ParentProcessId) $($_.CommandLine)".Length)) }
      Get-ItemProperty 'HKLM:\\SOFTWARE\\WOW6432Node\\Microsoft\\EdgeUpdate\\Clients\\*' -ErrorAction SilentlyContinue | ForEach-Object { "$($_.name) $($_.pv)" }
      Get-WinEvent -FilterHashtable @{LogName='Application'; Level=2} -MaxEvents 4 -ErrorAction SilentlyContinue | ForEach-Object { $_.Message.Substring(0, [Math]::Min(500, $_.Message.Length)) }
      Add-Type -AssemblyName System.Windows.Forms, System.Drawing; $r = [Windows.Forms.SystemInformation]::VirtualScreen; $i = New-Object Drawing.Bitmap $r.Width, $r.Height; [Drawing.Graphics]::FromImage($i).CopyFromScreen($r.Location, [Drawing.Point]::Empty, $r.Size); $i.Save('${shot.replace(".png", "-desktop.png")}')`], { encoding: "utf8" })); } catch (x) { console.log(String(x).slice(0, 900)); } } finally { if (b) await b.close().catch(() => {}); p.kill(); process.exit(); }
})();
