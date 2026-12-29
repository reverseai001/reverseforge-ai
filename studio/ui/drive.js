"use strict";
// Google Drive in the window: sign in, the exact list before anything leaves, progress, stop, go on, and bringing files back. The engine does the work in the background; this file only asks and shows.
const MOVE = { send: "Enviando para o Google Drive", fetch: "Trazendo do Google Drive", connect: "Entrando no Google Drive" };
const MOVE_STEP = { start: "Preparando…", browser: "Termine a entrada na página do Google que abriu no navegador.", check: "Conferindo a pasta: um arquivo pequeno é gravado, lido e removido…" };
const active = m => !!m && (m.state === "running" || m.state === "stopping");
const span = s => s < 60 ? "menos de 1 min" : s < 3600 ? `cerca de ${Math.round(s / 60)} min` : `cerca de ${num(s / 3600)} h`;
let moveTimer = null;
// Asks once a second while something runs. S.move is what every page shows. mine: the person started it just now, so its end is told even if it was over at once.
async function watchMove(mine) {
  clearTimeout(moveTimer); let m; try { m = await rf.call("drive.now", S.current ? { project: S.current } : {}); } catch { return; }
  const was = S.move; S.move = m; App.refresh();
  if (active(m)) { moveTimer = setTimeout(() => watchMove(mine), 1000); return; }
  if (!active(was) && !mine) return;
  if (m.what === "connect") { if (m.state === "done") { S.drive = await rf.call("drive.status"); App.refresh(); } return; }
  if (m.state === "done") toast(m.what === "send" ? `Enviado: ${plural(m.files_done, "arquivo conferido", "arquivos conferidos")} no Google Drive.` : `${plural(m.files_done, "arquivo restaurado", "arquivos restaurados")}.`);
  else if (m.state === "stopped") toast(m.what === "send" ? "Envio pausado. Ele continua de onde parou quando você quiser." : "Restauração pausada. O que já chegou fica guardado para a próxima vez."); else if (m.state === "failed") toast(explain({ message: m.error }).text + " O que já foi continua valendo.", true);
  App.tick();
}
const moveView = m => { const share = m.bytes_total ? m.bytes_done / m.bytes_total : 0; return h("div.move", { role: "status" }, h("p", {}, h("b", {}, MOVE[m.what])), h("div.progress.teal", {}, h("i", { style: `width:${Math.round(share * 100)}%` })), h("p.note", {}, `${bytes(m.bytes_done)} de ${bytes(m.bytes_total)} · ${m.speed ? bytes(m.speed) + "/s" : "medindo a velocidade…"}${m.seconds_left != null ? " · " + span(m.seconds_left) : ""}`), button(m.state === "stopping" ? "Parando…" : "Pausar", "square", e => busy(e.currentTarget, async () => { await rf.change("drive.stop"); watchMove(); }), "small", { disabled: m.state === "stopping", data: { key: "move-stop" } })); };
const goOn = (pid, u) => h("div.pair", {}, h("span", {}, u.state === "failed" ? "O último envio falhou no meio." : u.state === "cut_off" ? "O último envio foi interrompido." : "O último envio está pausado.", ` ${plural(u.files, "arquivo", "arquivos")}, ${bytes(u.bytes)}.`), button("Continuar", "play", async e => { if (await busy(e.currentTarget, () => rf.change("drive.send", { project: pid, plan: u.plan }))) watchMove(true); }, "small", { data: { key: "move-on" } }));

function driveConnect() {
  let file = null, own = false, ended = false; const chosen = h("p.note", {}, "Nenhum arquivo escolhido."), body = h("div"), go = button("Entrar com o Google", "cloud", () => start(), "primary", { disabled: true });
  const pick = button("Escolher o arquivo JSON", "folder-open", async () => { const [f] = await rf.pick("files") || []; if (!f) return; file = f; chosen.textContent = f; go.disabled = false; });
  const choice = (id, v, t, d) => h("label.check-row", { htmlFor: id }, h("input", { type: "radio", name: "drive-place", id, checked: own === v, onchange: () => { own = v; } }), h("span", {}, t, h("small", {}, d)));
  const m = modal("wide", close => [h("h2", {}, "Conectar ao Google Drive"), body, h("div.dialog-actions", {}, button("Fechar", null, () => close()), go)]);
  const form = () => { go.hidden = false; body.replaceChildren(h("p", {}, "O Studio só alcança a pasta que você escolher e os arquivos que ele mesmo criar. Conectar não envia nada."),
    h("details.advanced", {}, h("summary", {}, "Como conseguir o arquivo do Google (só na primeira vez)"), h("ol", {}, ["No console do Google, escolha o seu projeto e ative a Google Drive API.", "Em Data Access, use só o escopo drive.file.", "Em Clients, crie um cliente do tipo Desktop app e baixe o JSON.", "Em Audience, inclua a sua conta em Test users, se o status for Testing."].map(t => h("li", {}, t))), button("Abrir o console do Google", "arrow-right", () => rf.open("https://console.cloud.google.com/auth/clients"), "small")),
    h("h3", {}, "Arquivo do cliente"), h("div.gap", {}, pick), chosen, h("fieldset.choices", {}, h("legend", {}, "Onde guardar"), choice("dc-mine", false, "Em uma pasta minha", "Você escolhe a pasta na página do Google."), choice("dc-new", true, "Em uma pasta nova", "O Studio cria uma pasta chamada ReverseForge."))); };
  const wait = s => body.replaceChildren(h("p", { role: "status" }, MOVE_STEP[s.step] || MOVE_STEP.start), s.url ? h("div", {}, h("p.note.amber", {}, "O navegador não abriu. Copie este endereço e abra nele, neste computador:"), command(s.url)) : "", h("p", {}, button("Cancelar a entrada", "x", e => busy(e.currentTarget, () => rf.change("drive.stop")), "small")));
  const start = async () => {
    if (!await busy(go, () => rf.change("drive.connect", { client: file, own }))) return; go.hidden = true; let shown = null;
    const show = async () => { if (ended) return; let s; try { s = await rf.call("drive.now"); } catch (e) { form(); oops(e); return; }
      if (active(s)) { const now = s.step + s.url; if (now !== shown) { shown = now; wait(s); } setTimeout(show, 700); return; }
      if (s.state === "done") { S.drive = await rf.call("drive.status"); App.refresh(); body.replaceChildren(h("p", { role: "status" }, "Conectado à pasta ", h("b", {}, s.folder), "."), h("p.note", {}, "O arquivo JSON não é mais necessário; você pode apagá-lo. Nada foi enviado. Cada projeto continua só neste computador até você mudar isso.")); return; }
      form(); toast(s.state === "stopped" ? "Entrada cancelada. Nada foi salvo." : explain({ message: s.error }).text, s.state !== "stopped"); }; show();
  };
  // Closing the dialog gives the sign-in up, so that no page waits for it unseen.
  m.answer.then(() => { ended = true; rf.call("drive.now").then(s => { if (active(s) && s.what === "connect") rf.change("drive.stop").catch(() => {}); }, () => {}); }); form();
}

async function driveSend(pid, ids, named) {
  const p = await busy(null, () => rf.change("drive.plan", { project: pid, files: ids })); if (!p) return; const send = new Set(p.to_copy), n = send.size;
  if (!n) { toast("Tudo isto já está no Google Drive, com o mesmo conteúdo. Nada para enviar."); return; }
  const row = f => h("div.store-row", {}, h("div", {}, named[f.id] || base(f.path), h("small", {}, `${bytes(f.size)} · ${send.has(f.id) ? "vai ser enviado" : "já está no Drive"}`)));
  if (!await modal("wide", close => [h("h2", {}, `Enviar ${plural(n, "arquivo", "arquivos")} para o Google Drive?`), h("p", {}, `${bytes(p.bytes_to_copy)} saem deste computador para a sua pasta do Drive. Os originais ficam aqui.` + (p.already_stored ? ` ${plural(p.already_stored, "arquivo já está lá e não vai", "arquivos já estão lá e não vão")} de novo.` : "")), h("div.send-list", { tabIndex: 0 }, p.files.map(row)), h("p.note", {}, "Os arquivos não são cifrados antes do envio: o Google pode tecnicamente lê-los. Depois do envio, o SHA-256 do Google é comparado com o daqui. Fechar o Studio pausa o envio."), h("div.dialog-actions", {}, button("Voltar", null, () => close(false)), button("Enviar " + bytes(p.bytes_to_copy), "upload", () => close(true), "primary"))]).answer) return;
  if (await busy(null, () => rf.change("drive.send", { project: pid, plan: p.plan }))) watchMove(true);
}
function driveFiles(pid) {
  const p = project(pid); if (!p) return; const d = drawer("Google Drive", p.title), marked = new Set(); let data = null, open = true; d.answer.then(() => { open = false; });
  const load = async online => { if (!open) return; try { data = await rf.call("drive.files", { project: pid, ...(online ? { online: true } : {}) }); marked.clear(); draw(); } catch (e) { if (data) oops(e); else d.body.replaceChildren(problem(e)); } };
  const where = f => f.here ? f.stored ? ["Aqui e no Drive", "teal"] : ["Só aqui", ""] : f.stored ? ["Só no Drive", "violet"] : ["Sem cópia", "red"], can = f => !f.stored && f.here || !f.here && f.stored;
  const draw = () => {
    if (!open) return; const m = S.move, mine = active(m) && m.project === pid, u = !active(m) && m && m.unfinished, pickd = data.files.filter((f, i) => marked.has(i)), out = pickd.filter(f => f.here && !f.stored), back = pickd.filter(f => !f.here && f.stored), sum = v => v.reduce((n, f) => n + f.size, 0), busyNow = active(m);
    const head = h("div.pad", {}, mine ? moveView(m) : u ? goOn(pid, u) : "", h("p.note", {}, data.checked ? "Conferido agora no Google, pelo SHA-256." : "Pelo registro deste computador. Use Conferir no Google para ver o que está lá agora."), data.elsewhere ? h("p.note", {}, `${plural(data.elsewhere, "arquivo foi enviado", "arquivos foram enviados")} por outro computador e não ${data.elsewhere === 1 ? "aparece" : "aparecem"} nesta lista.`) : "",
      h("div.actions", {}, button(out.length ? `Enviar ${bytes(sum(out))}` : "Enviar", "upload", () => driveSend(pid, out.flatMap(f => f.ids), Object.fromEntries(out.filter(f => f.ids.length === 1).map(f => [f.ids[0], f.name]))), "primary", { disabled: !out.length || busyNow, data: { key: "df-send" } }), button("Restaurar", "download", async e => { if (await busy(e.currentTarget, () => rf.change("drive.fetch", { project: pid, files: back.flatMap(f => f.missing) }))) watchMove(true); }, "", { disabled: !back.length || busyNow, data: { key: "df-back" } }), button("Conferir no Google", "refresh-cw", e => busy(e.currentTarget, () => load(true)), "", { data: { key: "df-check" } })));
    const rows = data.files.map((f, i) => { const id = "df-" + i, w = where(f); return h("label.check-row", { htmlFor: id }, h("input", { type: "checkbox", id, checked: marked.has(i), disabled: !can(f), data: { key: id }, onchange: e => { e.currentTarget.checked ? marked.add(i) : marked.delete(i); draw(); } }), h("span", {}, base(f.name), " ", tag(...w), h("small", {}, [f.type && (TYPES[f.type] || [f.type])[0], f.count > 1 && plural(f.count, "arquivo", "arquivos"), bytes(f.size)].filter(Boolean).join(" · ")))); });
    const all = data.files.map((f, i) => i).filter(i => data.files[i].here && !data.files[i].stored), scroll = d.body.scrollTop, key = document.activeElement && document.activeElement.dataset.key;
    d.body.replaceChildren(head, rows.length ? h("div.pad", {}, all.length > 1 && h("p", {}, button("Marcar tudo que só está aqui", "list-checks", () => { all.forEach(i => marked.add(i)); draw(); }, "small", { data: { key: "df-all" } })), rows) : empty("file", "Nenhum arquivo", "Importe um arquivo no projeto primeiro.")); d.body.scrollTop = scroll; const again = key && $$("[data-key]", d.body).find(x => x.dataset.key === key); if (again && !again.disabled) again.focus({ preventScroll: true });
  };
  if (p.storage === "local-only") { d.body.replaceChildren(h("div.pad", {}, h("p", {}, "Este projeto está só neste computador. Nada dele vai para o Google Drive."), h("p.note", {}, "Com Envio manual, você vê a lista exata antes de cada envio e decide."), button("Mudar o armazenamento", "settings", () => { d.close(); storageDialog(p); }, "primary"))); return; }
  // The progress line follows the transfer while the drawer is open, and its end changes the list.
  const over = () => S.move && !active(S.move) ? S.move.what + S.move.started + S.move.state : null; let last = null, seen = over(); const follow = () => { if (!open) return; const now = JSON.stringify(S.move), n = over(); if (n && n !== seen) { seen = n; last = now; load(false); } else if (data && now !== last) { last = now; draw(); } setTimeout(follow, 500); }; load(false); watchMove(); follow();
}
// The card on the page Armazenamento.
function driveCard(el) {
  let more = null; watchMove();
  const off = async e => { const b = e.currentTarget; if (!await ask("Desconectar o Google Drive", "O Studio esquece a entrada e pede ao Google para encerrar a permissão. Os arquivos no Drive e neste computador ficam como estão.", "Desconectar", true)) return; const r = await busy(b, () => rf.change("drive.disconnect")); if (!r) return; more = null; S.drive = { connected: false }; App.refresh(); toast(r.permission_ended ? "Desconectado. Os arquivos no Drive continuam lá." : "Desconectado aqui, mas o Google não confirmou. Remova o acesso também na página da sua conta Google.", !r.permission_ended); };
  return () => { const m = S.move, p = current(); live(el, [S.drive, more, m, p && [p.id, p.title, p.state]], () => !S.drive ? waiting(2) : S.drive.connected ? [tag("Conectado neste computador", "teal", true), active(m) && m.what !== "connect" ? moveView(m) : m && m.unfinished && p ? goOn(p.id, m.unfinished) : null, more && [pair("Pasta", more.folder), pair("Projetos guardados", num(more.project_folders.length)), pair("Usado pelo ReverseForge", `${bytes(more.own_bytes)} em ${plural(more.own_files, "arquivo", "arquivos")}`), pair("Usado na conta inteira", `${bytes(more.used_bytes)}${more.limit_bytes ? " de " + bytes(more.limit_bytes) : ""}`), more.status === "in_trash" && h("p.note.amber", {}, "A pasta está na lixeira do Drive.")],
    h("div.actions.wrap", {}, p && p.state === "ok" && button("Enviar ou restaurar", "upload", () => driveFiles(p.id), "small primary", { data: { key: "dr-files" } }), button("Consultar o Google agora", "refresh-cw", async e => { const r = await busy(e.currentTarget, () => rf.call("drive.status", { online: true })); if (r) { more = r; App.refresh(); } }, "small", { data: { key: "dr-ask" } }), button("Desconectar", "unplug", off, "small", { data: { key: "dr-off" } }))]
    : [tag("Não conectado", "amber", "amber"), h("p.note", {}, "A conexão abre a página oficial do Google e só dá acesso à pasta que você escolher. Ela é opcional: tudo funciona só neste computador."), button("Conectar ao Google Drive", "cloud", () => driveConnect(), "", { data: { key: "dr-on" } })]); };
}
