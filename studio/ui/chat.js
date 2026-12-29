"use strict";
// Conversations with Claude Code and Codex, made of the parts of the other pages. What an agent writes is only ever text here.
const MODE_NAMES = { chat: ["Só conversar", "O agente não vê a pasta e não altera nada."], assisted: ["Assistido", "Você aprova cada alteração antes que ela aconteça."], autonomous: ["Autônomo", "O agente altera a pasta de trabalho dele sem perguntar, até o tempo ou os passos acabarem. Comandos ainda pedem sua aprovação."] };
const MODE_TAG = { chat: "", assisted: "violet", autonomous: "amber" };
const EFFORTS = { minimal: "Mínimo", low: "Baixo", medium: "Médio", high: "Alto", xhigh: "Muito alto", max: "Máximo" };
const CHAT_STATES = { new: ["Nova", ""], running: ["Respondendo", "teal"], done: ["Concluída", ""], stopped: ["Parada por você", ""], failed: ["Falhou", "red"], limit: ["Limite da assinatura", "amber"], time: ["Limite de tempo", "amber"], steps: ["Limite de passos", "amber"], budget: ["Limite de tokens", "amber"], revoked: ["Envio não permitido", "amber"], interrupted: ["Interrompida", "amber"], elsewhere: ["Em outra janela", "amber"] };
const ACCOUNT_STATES = { subscription: ["Conectada", ""], signed_out: ["Sem login", "amber"], other: ["Não é assinatura", "red"], missing: ["Não instalado", "off"], old: ["Precisa atualizar", "amber"], error: ["Sem resposta", "red"] };
const TOOL_ICON = { edit: "pencil", outside: "pencil", command: "terminal", read: "file", engine: "microscope", job: "list-checks", take: "folder-open", web: "search", other: "settings" };
const TOOL_NAME = { edit: "Alterar arquivo", outside: "Alterar arquivo fora da pasta de trabalho", command: "Executar comando", read: "Ler arquivo", engine: "Consultar o motor", job: "Criar tarefa na fila", take: "Copiar arquivos do jogo", web: "Pesquisar na internet", other: "Usar ferramenta" };
const PROVIDERS = { claude: "Claude Code", codex: "Codex" }, MAKERS = { claude: "Anthropic", codex: "OpenAI" };

// ---- text of an agent: a small part of Markdown, built from elements and text nodes
function inline(text) {
  const out = [], r = /`([^`\n]+)`|\*\*([^*\n]+)\*\*|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g; let at = 0;
  for (let m; (m = r.exec(text)); at = r.lastIndex) { out.push(text.slice(at, m.index)); out.push(m[1] ? h("code", {}, m[1]) : m[2] ? h("b", {}, m[2]) : [m[3] === m[4] ? "" : m[3] + " ", h("code", {}, m[4])]); }
  out.push(text.slice(at)); return out;
}
function prose(text) {
  const out = [], lines = text.split("\n"); let i = 0, para = [];
  const flush = () => { if (para.length) out.push(h("p", {}, para.flatMap((l, n) => [n ? h("br") : null, inline(l)]))); para = []; }, cells = l => l.trim().replace(/^\||\|$/g, "").split("|").map(c => c.trim());
  for (; i < lines.length; i++) {
    const l = lines[i], fence = l.match(/^\s*(```|~~~)\s*([\w+#.-]*)/), item = /^\s*(?:[-*+]|\d+[.)])\s+/;
    if (fence) { const code = []; flush(); while (++i < lines.length && !lines[i].trim().startsWith(fence[1])) code.push(lines[i]); out.push(codeBlock(code.join("\n"), fence[2])); }
    else if (/^#{1,6}\s/.test(l)) { flush(); out.push(h("h3", {}, inline(l.replace(/^#+\s+/, "")))); }
    else if (l.includes("|") && /^\s*\|?[\s:|-]+\|[\s:|-]*$/.test(lines[i + 1] || "")) { flush(); const head = cells(l), rows = []; i++; while ((lines[i + 1] || "").includes("|")) rows.push(cells(lines[++i])); out.push(h("div.scroll-x", {}, h("table", {}, h("thead", {}, h("tr", {}, head.map(c => h("th", {}, inline(c))))), h("tbody", {}, rows.map(r => h("tr", {}, r.map(c => h("td", {}, inline(c)))))))));
    } else if (item.test(l)) { flush(); const ordered = /^\s*\d/.test(l), rows = []; for (; i < lines.length && (item.test(lines[i]) || /^\s+\S/.test(lines[i])); i++) item.test(lines[i]) ? rows.push(lines[i].replace(item, "")) : rows[rows.length - 1] += " " + lines[i].trim(); i--; out.push(h(ordered ? "ol" : "ul", {}, rows.map(r => h("li", {}, inline(r))))); }
    else if (!l.trim()) flush(); else para.push(l.replace(/^>\s?/, ""));
  }
  flush(); return out;
}
const copyButton = text => button("Copiar", "copy", async () => { try { await navigator.clipboard.writeText(text); toast("Texto copiado."); } catch { toast("Não foi possível copiar.", true); } }, "ghost");
const codeBlock = (text, lang) => h("div.code", {}, h("div.code-head", {}, h("span", {}, lang || "texto"), copyButton(text)), h("pre", { tabIndex: 0 }, text));
// The lines that change, with sign and color. With `whole`, for a question, every line is there. In the list of what happened,
// equal lines at the start and the end are left out, and so is what comes after 400 lines, with the number.
function diffBlock(d, whole) {
  let rows;
  if (d.diff != null) rows = d.diff.split("\n").map(l => [/^[+-]/.test(l) ? l[0] : " ", /^[+ -]/.test(l) ? l.slice(1) : l]);
  else {
    const a = d.before == null ? [] : d.before.split("\n"), b = d.after == null ? [] : d.after.split("\n"); let s = 0, e = 0; while (s < a.length && s < b.length && a[s] === b[s]) s++; while (e < a.length - s && e < b.length - s && a[a.length - 1 - e] === b[b.length - 1 - e]) e++;
    rows = [...a.slice(whole ? 0 : Math.max(0, s - 2), s).map(l => [" ", l]), ...a.slice(s, a.length - e).map(l => ["-", l]), ...b.slice(s, b.length - e).map(l => ["+", l]), ...b.slice(b.length - e, whole ? b.length : b.length - e + 2).map(l => [" ", l])];
  }
  const most = whole ? Infinity : 400; return h("pre.log.diff", { tabIndex: 0, "aria-label": "Alteração proposta" }, rows.slice(0, most).map(([k, l]) => h("span", { class: k === "+" ? "add" : k === "-" ? "del" : "" }, `${k} ${l}\n`)), rows.length > most && h("span", {}, `… mais ${num(rows.length - most)} linhas`));
}
const hasDiff = d => d && (d.diff != null || d.after != null);
const FILE_DONE = { add: "Criar", delete: "Apagar", update: "Alterar" };
const DATA_TOLD = "nomes, tamanhos e formatos dos arquivos, tarefas, resultados, logs e workers, e a versão e os nomes dos arquivos de um jogo vinculado. O conteúdo dos arquivos não vai por essa consulta.";
// Everything that a yes allows. The engine refuses what is too long, so nothing is cut here.
function askDetail(e) {
  if (e.what === "web") { let d; try { d = JSON.parse(e.detail.input); } catch { d = null; } if (d) return [d.read ? pair("Ler a página", d.read) : [pair("Procurar por", [d.game, d.text].filter(Boolean).join(" · ") || "—"), pair("Em", FIND_KINDS[d.kind] ? FIND_KINDS[d.kind][1] : d.kind)], h("p.note", {}, "Só estas palavras vão para os sites, sem conta e sem arquivos seus. A resposta fica guardada no projeto e vai para o serviço do agente.")].flat(); }
  if (e.what === "take") { let d; try { d = JSON.parse(e.detail.input); } catch { d = null; } if (d && Array.isArray(d.files)) return [d.reason && h("p.note", {}, "Motivo dado pelo agente: " + d.reason), h("pre.log", { tabIndex: 0 }, d.files.join("\n")), h("p.note", {}, `${plural(d.files.length, "arquivo", "arquivos")}. O Studio copia para o projeto, e o agente pode ler os textos: o que ele ler vai para o serviço dele. O jogo não muda.`)]; }
  const d = e.detail || {}, lines = hasDiff(d) ? (d.diff ?? d.after).split("\n").length : (d.input || "").split("\n").length, files = (d.files || []).filter((f, n, v) => v.length > 1 || f.to || f.kind === "delete");
  return [d.reason && h("p.note", {}, "Motivo dado pelo agente: " + d.reason), d.folder && h("p.note", {}, "Pasta: " + d.folder), d.network && h("p.note.amber", {}, "Acesso à rede: " + d.network), files.map(f => h("p.note.amber", {}, f.to ? `Mover ${f.path} para ${f.to}` : `${FILE_DONE[f.kind]} ${f.path}`)), d.replaces && h("p.note.amber", {}, "Substitui todo o conteúdo do arquivo que já existe."), d.more && h("p.note.amber", {}, "Outras opções do pedido: " + d.more), lines > 12 && h("p.note", {}, `${num(lines)} linhas. Role para ver tudo antes de decidir.`), hasDiff(d) && diffBlock(d, true), d.input && h("pre.log", { tabIndex: 0 }, d.input)];
}

// Sign in to one account. The page belongs to the maker of the program; this window only waits.
async function signIn(a, el) {
  if (!await busy(el, () => rf.change("agents.login", { profile: a.id }))) return false; let over = false, state = null;
  const m = modal("", close => [h("h2", {}, "Termine o login no navegador"), h("p", {}, `A página da ${MAKERS[a.provider]} abriu no seu navegador. Entre com a conta da sua assinatura. Esta janela percebe sozinha quando terminar.`), h("div.working", {}, h("span.pulse", {}, h("i"), h("i"), h("i")), "Aguardando o login…"), h("div.dialog-actions", {}, button("Cancelar", null, () => close(false)))]); m.answer.then(() => { over = true; });
  while (!over) { await new Promise(r => setTimeout(r, 700)); try { state = (await rf.call("agents.login-state", { profile: a.id })).state; } catch { continue; } if (state !== "waiting") { over = true; m.close(true); toast(state === "done" ? "Conta conectada." : "O login não foi concluído.", state !== "done"); } }
  if (state === "waiting" || state === null) await rf.change("agents.login-cancel", { profile: a.id }).catch(() => {}); return true;
}
// The windows of a subscription as the program told them. A number is never estimated, and an old one is marked.
// Another window of the Studio can sign in or out. sync() before an account is asked for, check() from time to time.
const accountMarks = changed => { let was = null, asking = false; const read = async () => JSON.stringify(await rf.call("agents.marks"));
  return { sync: async () => { try { was = await read(); } catch { /* the page says what is wrong */ } }, check: async () => { if (was === null || asking) return; asking = true; try { const now = await read(); if (now !== was) { was = now; changed(); } } catch { /* the next time */ } finally { asking = false; } } }; };
const ended_ = w => !!w.resets_at && !until(w.resets_at), atLimit = u => u.windows.some(w => w.reached && !ended_(w));
const windowName = w => w.minutes === 300 ? "Janela de 5 horas" : w.minutes === 10080 ? "Janela semanal" : w.minutes ? `Janela de ${w.minutes < 1440 ? num(w.minutes / 60) + " h" : num(w.minutes / 1440) + " dias"}` : w.name || "Limite";
function until(t) { const s = t - Date.now() / 1000; return s <= 0 ? null : s < 3600 ? `${Math.ceil(s / 60)} min` : s < 86400 ? `${Math.floor(s / 3600)} h ${Math.round(s % 3600 / 60)} min` : `${Math.floor(s / 86400)} d ${Math.floor(s % 86400 / 3600)} h`; }
function usageRows(u) {
  return u.windows.map(w => {
    const left = w.resets_at && until(w.resets_at), over = w.resets_at && !left, at = w.observed_at || u.observed_at, v = w.used_percent, name = windowName(w) + (w.name && w.minutes ? ` · ${w.name}` : ""), tone = v >= 90 ? "red" : v >= 75 ? "amber" : "teal";
    const el = bar(name, over ? "já reiniciou" : v == null ? "percentual não informado" : num(v) + "% usado", over || v == null ? null : v / 100, tone); el.append(h("small.job-meta", {}, [left && `Reinicia em ${left}`, at && "informado " + ago(Math.max(0, Date.now() / 1000 - at))].filter(Boolean).join(" · "))); return el;
  });
}

const CONTEXTS = { economy: ["Econômico", "Lê menos de cada vez e pergunta mais. Bom para dúvidas simples."], balanced: ["Equilibrado", "Sem ferramentas que o Studio não usa, com respostas de tamanho médio."], deep: ["Aprofundado", "Tudo o que o programa oficial traz, e respostas maiores. Gasta mais."] };
const freshOf = e => Math.max(0, e.input - e.cached) + e.output, HIGH = 60000;
// What the program reported for one answer. Tokens from the cache are not new, and nothing here is the quota.
function usedRow(e, sent, onnew) {
  const full = e.window && e.largest / e.window, high = freshOf(e) > HIGH, long = full > 0.6 || !e.window && e.largest > 120000;
  return h("div.used", {}, h("details", {}, h("summary", { title: "Números informados pelo programa. Não são a cota da assinatura." }, `${num(freshOf(e))} tokens novos${e.cached ? ` · ${num(e.cached)} do cache` : ""}${e.calls ? ` · ${plural(e.calls, "chamada", "chamadas")}` : ""}`),
    pair("Lidos sem cache", num(Math.max(0, e.input - e.cached))), pair("Lidos do cache", num(e.cached)), e.written > 0 && pair("Guardados no cache", num(e.written)), pair("Escritos", num(e.output)), e.largest > 0 && pair("Maior chamada", num(e.largest) + (e.window ? ` de ${num(e.window)}` : "")), sent && [pair("Instruções do Studio nesta mensagem", bytes(sent.studio)), pair("Sua mensagem", bytes(sent.message)), sent.files > 0 && pair("Anexos em texto", bytes(sent.files))], e.tool_bytes > 0 && pair("Respostas das ferramentas do Studio", bytes(e.tool_bytes)),
    h("p.note", {}, e.calls ? "O programa chama o modelo de novo a cada ferramenta e relê a conversa. O resto são instruções e ferramentas do próprio programa." : "Resposta de uma versão anterior: no Codex, só a última chamada foi contada.")),
  (high || long) && h("p.note.amber", {}, long ? "Esta conversa ficou longa, e cada mensagem relê tudo. " : "Consumo alto nesta resposta. ", long && button("Continuar em conversa nova", "arrow-right", onnew, "ghost")));
}
async function projectUse(pid, el) {
  const u = await busy(el, () => rf.call("chats.tokens", { project: pid })); if (!u) return; const line = (r, name) => h("div.store-row", {}, h("div", {}, h("b", {}, name), h("small", {}, `${plural(r.answers, "resposta", "respostas")} · ${num(r.cached)} do cache · ${num(r.output)} escritos${r.partial ? " · parte antiga incompleta" : ""}`)), h("b", {}, num(freshOf(r)))), t = u.total;
  modal("wide", close => [h("h2", {}, "Consumo deste projeto"), t ? [h("p", {}, `${num(freshOf(t))} tokens novos e ${num(t.cached)} do cache, em ${plural(t.answers, "resposta", "respostas")}. Os números são os que cada programa informou e não equivalem à cota da assinatura.`), pair("Instruções do Studio", bytes(t.studio_bytes)), pair("Respostas das ferramentas do Studio", bytes(t.tool_bytes)), h("div.choose", {}, h("h3", {}, "Por agente"), u.agents.map(r => line(r, r.account || PROVIDERS[r.provider] + " (conta removida)")), u.tasks.length > 0 && [h("h3", {}, "Por tarefa"), u.tasks.map(r => line(r, r.title))], h("h3", {}, "Por conversa"), u.chats.map(r => line(r, r.title || "Nova conversa")))] : h("p", {}, "Nenhuma resposta com números ainda."), h("p.note", {}, "Conversas excluídas não entram na conta."), h("div.dialog-actions", {}, button("Fechar", null, () => close(), "primary"))]);
}
Pages.chat = { title: "Chat com IA", mount() {
  let list = null, open = null, chat = null, events = [], seq = 0, total = 0, live = null, accounts = null, options = {}, files = [], turn = 0, was = null, draft = null, stick = true, archived = false, closed = false, wrote = null, sent = null, shown = null, told = null, minute = 0, asked = 0;
  const feed = h("div.feed", { tabIndex: 0, "aria-label": "Mensagens" }), log = h("div.messages"), now = h("div.messages", { role: "status", "aria-live": "off" }), chips = h("div.chips.attached"), threads = h("div", {}, waiting()), setup = h("div.controls"), title = h("h2", {}, "Nova conversa"), state = h("div.actions"), changes = h("div.pad"), changesCard = card("Arquivos do agente", null, changes), quota = h("div.pad"), quotaCard = card("Uso da assinatura", button("Ver contas", null, () => App.go("accounts"), "ghost"), quota);
  const text = h("textarea", { id: "c-text", rows: 1, placeholder: "Escreva uma mensagem", "aria-label": "Mensagem", maxLength: 100000 }), send = button("", "arrow-up", () => submit(), "primary icon-only", { "aria-label": "Enviar mensagem" }), stop = button("Parar", "square", e => busy(e.currentTarget, () => rf.change("chats.stop", { project: S.current, chat: open })), "small", { hidden: true }), clip = button("", "paperclip", e => attach(e.currentTarget), "icon-only", { "aria-label": "Anexar arquivos" }), hint = h("p.note");
  feed.append(log, now); feed.addEventListener("scroll", () => { stick = feed.scrollHeight - feed.scrollTop - feed.clientHeight < 60; });
  const grow = () => { text.style.height = "auto"; text.style.height = Math.min(text.scrollHeight, 220) + "px"; };
  text.addEventListener("input", grow); text.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); submit(); } });
  const account = id => (accounts || []).find(a => a.id === id), acc = () => account(chat ? chat.profile : draft && draft.profile), settings = () => chat ? chat.settings : draft.settings;
  const down = () => { if (stick) feed.scrollTop = feed.scrollHeight; };

  // ---- what happened
  const toolRow = e => {
    const status = h("div.status", {}, h("span", {}, "…")), body = h("div.tool-body", { hidden: true }), row = h("button.job", { type: "button", "aria-expanded": "false", onclick: () => { body.hidden = !body.hidden; row.setAttribute("aria-expanded", String(!body.hidden)); } }, h("div.job-icon", {}, icon(TOOL_ICON[e.what] || "settings")), h("div", {}, h("div.job-title", {}, TOOL_NAME[e.what] || TOOL_NAME.other), h("div.job-meta.mono", { title: e.title }, e.title)), status);
    if (hasDiff(e.detail)) body.append(diffBlock(e.detail)); else if (e.detail) { const v = Object.entries(e.detail).filter(([k, x]) => k !== "cut" && typeof x === "string" && x).map(([, x]) => x); if (v.length) body.append(h("pre.log", { tabIndex: 0 }, v.join("\n"))); }
    if (e.detail && e.detail.cut) body.append(h("p.note", {}, `… mais ${num(e.detail.cut)} caracteres não mostrados aqui`));
    const el = h("div.tool", {}, row, body); el.finish = r => { const v = $(".job-icon", el); v.className = "job-icon " + (r.ok ? "teal" : "red"); status.replaceChildren(h("span", { class: r.ok ? "teal" : "red" }, r.ok ? "Feito" : "Não feito")); if (r.output) body.append(h("pre.log", { tabIndex: 0 }, r.output)); }; return el;
  };
  const tools = new Map(), asks = new Map();
  const askCard = e => {
    const reply = (allow, rest) => async ev => { if (await busy(ev.currentTarget, () => rf.change("chats.answer", { project: S.current, chat: open, question: e.id, allow, rest: !!rest }))) $$("button", el).forEach(b => { b.disabled = true; }); }, danger = e.what === "outside" || e.what === "command";
    const el = h("section.card.ask", { role: "group", "aria-label": "Aprovação necessária" }, h("div.card-head", {}, h("h2", {}, icon("shield"), TOOL_NAME[e.what] || TOOL_NAME.other, "?"), tag("Aguardando você", "amber", "amber")), h("div.pad", {}, !["take", "web"].includes(e.what) && h("div.cmd", {}, h("code", { tabIndex: 0 }, e.title)), askDetail(e), e.what === "outside" && h("p.note.amber", {}, "Este arquivo não está na pasta de trabalho do agente."), e.what === "command" && h("p.note", {}, "O comando roda neste computador com as suas permissões."),
      h("div.actions", {}, button("Permitir", "check", reply(true), "primary", { data: { key: "yes" + e.id } }), !e.once && button(e.what === "web" ? "Permitir as pesquisas desta resposta" : "Permitir todas as alterações desta resposta", null, reply(true, true)), button("Recusar", "x", reply(false), danger ? "" : "danger"))));
    return el;
  };
  const END = { stopped: "Você parou esta resposta.", limit: "O limite da assinatura foi atingido. A conversa continua daqui quando ele reiniciar. Nenhuma conta é trocada sozinha.", time: "O limite de tempo desta conversa foi atingido.", steps: "O limite de passos desta conversa foi atingido.", budget: "A resposta passou do limite de tokens que você definiu e parou. O que já foi feito continua.", revoked: "Você retirou a permissão de envio, e a resposta parou. O que já tinha sido enviado não pode ser desfeito." };
  const show = e => {
    if (e.kind === "user") sent = e.sent; if (e.kind === "user") return h("div.said", {}, h("div.bubble", {}, e.text), e.files.length > 0 && h("div.chips", {}, e.files.map(f => tag([icon(f.as === "image" ? "image-upscale" : "file"), f.name, f.as === "other" ? " · só nome e tamanho" : ""]))));
    if (e.kind === "message") return h("div.answer", {}, prose(e.text), h("div.answer-foot", {}, e.part && tag("Incompleta", "amber"), copyButton(e.text)));
    if (e.kind === "tool") { const el = toolRow(e); tools.set(e.id, el); return el; }
    if (e.kind === "tool_end") { const t = tools.get(e.id); if (t && t.finish) t.finish(e); return null; }
    if (e.kind === "ask") { const el = askCard(e); asks.set(e.id, [el, e]); return el; }
    if (e.kind === "asked") { const a = asks.get(e.id), name = TOOL_NAME[(a ? a[1] : e).what] || TOOL_NAME.other, line = h("p.note.decided", {}, icon(e.allow ? "check" : "x"), e.why === "settings" ? `${name}: recusado pelas permissões desta conversa.` : e.why === "too_long" ? `${name}: recusado, longo demais para você conferir (${num(e.size)} caracteres). O agente foi avisado para dividir em partes.` : e.why === "unclear" ? `${name}: recusado, porque o pedido não mostra tudo o que faria.` : `${name}: ${e.allow ? "você permitiu" : "recusado"}.`); if (a) { a[0].replaceWith(line); return null; } return line; }
    if (e.kind === "end" && e.state !== "done") { asks.forEach(([el]) => { if (el.isConnected) el.remove(); }); return e.state === "failed" ? h("div.problem", { role: "alert" }, icon("circle-alert"), h("div", {}, FAILED[e.code] || "O agente parou com um erro.", e.text && h("small", {}, e.text))) : h("p.note.decided", {}, icon("info"), END[e.state] || ""); }
    if (e.kind === "tokens") return usedRow(e, sent, goOn);
    return null;
  };
  const FAILED = { missing: "O programa do agente não está instalado.", old: "O programa do agente precisa ser atualizado.", signed_out: "Entre na sua conta antes de enviar mensagens.", not_subscription: "Esta conta usa cobrança por uso, e o Studio só aceita assinaturas.", storage: "Não foi possível salvar esta resposta por completo. Confira o espaço livre no disco. O que falta fica nesta janela e é salvo antes da próxima mensagem." };
  const append = v => { for (const e of v) { if (e.n <= seq) continue; seq = e.n; events.push(e); const el = show(e); if (el) log.append(el); } };
  const drawNow = () => {
    if (!live) { now.replaceChildren(); wrote = null; return; }
    if (live.text) { if (!wrote) { wrote = h("div.answer.writing"); now.replaceChildren(wrote); } wrote.replaceChildren(...prose(live.text)); }
    else { wrote = null; now.replaceChildren(live.asks.length ? "" : h("div.working", {}, h("span.pulse", {}, h("i"), h("i"), h("i")), live.retry ? "O serviço está ocupado. Tentando de novo…" : live.thinking ? "Pensando…" : "Trabalhando…")); }
  };
  const drawTop = () => {
    const s = chat && CHAT_STATES[chat.state], run = !!live; title.textContent = chat ? chat.title || "Nova conversa" : "Nova conversa"; stop.hidden = !run; send.hidden = run;
    state.replaceChildren(...[s && chat.state !== "new" && tag(s[0], s[1], run ? true : s[1] || "off"), tag(MODE_NAMES[settings().mode][0], MODE_TAG[settings().mode]), chat && button("", "pencil", rename, "icon-only small", { "aria-label": "Mudar o nome da conversa" }), chat && button("", "archive", archive, "icon-only small", { "aria-label": chat.archived ? "Tirar do arquivo" : "Arquivar conversa" }), chat && button("", "trash-2", e => erase(e.currentTarget, [chat]), "icon-only small", { "aria-label": "Excluir conversa" })].filter(Boolean));
    const a = acc(), ok = a && a.state === "subscription"; send.disabled = sending || !ok || !!(chat && chat.state === "elsewhere"); hint.textContent = !a ? "Verificando as contas…" : ok ? `${a.name} · Enter envia, Shift+Enter quebra a linha` : "";
  };
  const welcome = () => {
    const a = acc(); if (chat && total) return null;
    if (!accounts) return waiting();
    if (a && a.state !== "subscription") {
      const p = PROVIDERS[a.provider], [t, d] = { missing: [`${p} não está instalado`, "O Studio usa o programa oficial instalado por você e não instala nada sozinho. Veja as instruções do fabricante."], old: [`${p} precisa ser atualizado`, a.problem], signed_out: [`Entre no ${p} com a sua assinatura`, `A página de login é a da ${MAKERS[a.provider]} e abre no seu navegador. O Studio não vê nem guarda a sua senha.`], other: ["Esta conta não usa uma assinatura", "Ela está configurada com cobrança por uso. Para evitar custos, o Studio só envia mensagens por uma assinatura."] }[a.state] || [`${p} não respondeu`, a.problem || ""];
      return empty(a.state === "missing" ? "download" : "key-round", t, d, h("div.actions.center", {}, a.state === "missing" ? button("Copiar endereço das instruções", "copy", async () => { try { await navigator.clipboard.writeText(a.provider === "claude" ? "https://code.claude.com/docs/en/setup" : "https://github.com/openai/codex"); toast("Endereço copiado."); } catch { toast("Não foi possível copiar.", true); } }) : a.state === "signed_out" || a.state === "other" ? button("Entrar com a assinatura", "key-round", e => login(a, e.currentTarget), "primary") : null, button("Verificar de novo", "refresh-cw", e => busy(e.currentTarget, () => loadAccounts(true)))));
    }
    const ideas = ["Resuma o que já se sabe sobre este projeto e o que falta testar.", "Quais funções do índice tratam de carregamento de texturas?", "Compare duas abordagens para o próximo passo e diga os riscos."];
    return h("div.empty", {}, icon("bot"), h("b", {}, `Converse sobre ${current().title}`), "O agente trabalha numa pasta só dele, dentro deste projeto.", h("div.ideas", {}, ideas.map(t => button(t, null, () => { text.value = t; grow(); text.focus(); }, "chip"))));
  };
  const drawWelcome = () => { const w = welcome(), old = $(".hello", feed); if (old) old.remove(); if (w) feed.prepend(h("div.hello", {}, w)); };

  // ---- list and settings
  const newDraft = () => { const p = accounts && (accounts.find(a => a.state === "subscription") || accounts[0]); draft = { profile: draft ? draft.profile : p ? p.id : "claude", settings: { mode: "assisted", commands: false, model: null, effort: null, minutes: 30, steps: 60, engine: true, data: true, jobs: [], ask_jobs: true, web: "ask", context: "balanced", budget: null } }; };
  // The list: search, filters and work with many conversations. The two buttons come only when there is something to look for.
  const FILTER = { "": "Todas as situações", run: "Respondendo", done: "Concluídas", bad: "Com falha ou interrompidas", limit: "Pararam em um limite" }, group = c => ["running", "elsewhere"].includes(c.state) ? "run" : ["done", "new"].includes(c.state) ? "done" : ["limit", "time", "steps", "budget"].includes(c.state) ? "limit" : "bad";
  let finding = false, picking = false, found = null, looking = 0, timer = null; const marked = new Set(), sift = { account: "", agent: "", state: "" };
  const seek = h("input", { type: "search", id: "c-find", maxLength: 200, data: { key: "find" }, placeholder: "Título ou conteúdo", "aria-label": "Pesquisar conversas", oninput: () => { clearTimeout(timer); timer = setTimeout(search, 300); } }), sieve = h("div"), find = button("", "search", () => { finding = !finding; if (!finding) { seek.value = ""; found = null; looking++; Object.assign(sift, { account: "", agent: "", state: "" }); } drawList(); if (finding) seek.focus(); }, "icon-only small", { "aria-label": "Pesquisar e filtrar conversas", hidden: true }), pick = button("", "list-checks", () => { picking = !picking; marked.clear(); drawList(); }, "icon-only small", { "aria-label": "Selecionar várias conversas", hidden: true });
  const search = async () => { const t = seek.value.trim(), pid = S.current, mine = ++looking; if (!t) { found = null; drawList(); return; } try { const r = await rf.call("chats.search", { project: pid, text: t }); if (mine !== looking || pid !== S.current) return; found = r; } catch (e) { if (mine !== looking) return; oops(e); } drawList(); };
  const listed = () => list.chats.filter(c => (found || c.archived === archived) && (!found || found.found[c.id]) && (!sift.account || c.profile === sift.account) && (!sift.agent || c.provider === sift.agent) && (!sift.state || group(c) === sift.state));
  const named = c => c.title || "Nova conversa", setTitle = async c => { const f = h("input", { type: "text", id: "c-name", maxLength: 150, value: c.title }); if (!await modal("", close => h("form", { onsubmit: e => { e.preventDefault(); close(true); } }, h("h2", {}, "Nome da conversa"), h("label", { htmlFor: "c-name" }, "Nome"), f, h("div.dialog-actions", {}, button("Voltar", null, () => close(false)), button("Salvar", null, () => {}, "primary", { type: "submit" })))).answer || !f.value.trim()) return; try { const r = await rf.change("chats.update", { project: S.current, chat: c.id, title: f.value.trim() }); if (open === c.id) chat = r; } catch (e) { oops(e); } drawTop(); loadList(); };
  const putAway = async (el, rows, on) => { const r = await busy(el, () => rf.change("chats.archive", { project: S.current, chats: rows.map(c => c.id), archived: on })); if (!r) return; toast(on ? `${r.changed > 1 ? r.changed + " conversas arquivadas" : "Conversa arquivada"}. Nada foi apagado.` : r.changed > 1 ? r.changed + " conversas de volta à lista." : "Conversa de volta à lista."); marked.clear(); picking = false; if (rows.some(c => c.id === open)) { if (on) select(null); else if (chat) { chat = { ...chat, archived: false }; drawTop(); } } loadList(); };
  const WHY = { running: "Ainda está respondendo. Pare a resposta antes de excluir.", team: "Uma tarefa da Equipe de IA ainda usa esta conversa. Aceite ou encerre a tarefa antes.", task: "Uma tarefa de colaboração usa arquivos desta conversa como registro.", open: "Outro programa está com esta conversa aberta. Feche-o e tente de novo." };
  const erase = async (el, rows) => {
    const pid = S.current, ids = rows.map(c => c.id), r = await busy(el, () => rf.call("chats.remove-plan", { project: pid, chats: ids })); if (!r) return; const stays = v => v.length > 0 && [h("h3", {}, "Não serão excluídas agora"), h("div.send-list", { tabIndex: 0 }, v.map(c => pair(named(c), WHY[c.why] || c.why)))];
    if (!r.approve) { await modal("wide", close => [h("h2", {}, "Nada foi excluído"), stays(r.kept), h("div.dialog-actions", {}, button("Fechar", null, () => close(), "primary"))]).answer; return; }
    const n = r.remove.length, own = r.remove.filter(c => c.written), makers = [...new Set(r.remove.map(c => MAKERS[c.provider]))].join(" e "), programs = [...new Set(r.remove.map(c => PROVIDERS[c.provider]))].join(" e ");
    if (!await modal("wide", close => [h("h2", {}, n > 1 ? `Excluir ${n} conversas para sempre?` : "Excluir esta conversa para sempre?"), h("p", {}, "Saem deste computador o histórico e as cópias dos arquivos anexados só para ela" + (n > 1 ? "s" : "") + ". Não vai para a Lixeira. Se só quer tirar da lista, use Arquivar."), h("div.send-list", { tabIndex: 0 }, r.remove.map(c => pair(named(c), [bytes(c.bytes), c.attachments && plural(c.attachments, "cópia anexada", "cópias anexadas")].filter(Boolean).join(" · ")))),
      h("p.note", {}, "Continuam: arquivos do projeto, resultados, conhecimentos aceitos e o login das contas."), own.length > 0 && [h("p.note", {}, "Também continuam os arquivos que o agente escreveu:"), h("div.send-list", { tabIndex: 0 }, own.map(c => h("div.pair", {}, h("span", {}, c.folder), h("b", {}, plural(c.written, "arquivo", "arquivos")))))], h("p.note.amber", {}, `O que já foi enviado continua com a ${makers}, conforme as regras dela${makers.includes(" e ") ? "s" : ""}, e o ${programs} pode guardar um histórico próprio neste computador. O Studio não apaga nenhum dos dois.`), stays(r.kept),
      h("div.dialog-actions", {}, button("Voltar", null, () => close(false)), button(n > 1 ? `Excluir ${n} conversas` : "Excluir conversa", "trash-2", () => close(true), "danger"))]).answer) return;
    const d = await busy(null, () => rf.change("chats.remove", { project: pid, chats: ids, approve: r.approve })); if (!d) { loadList(); return; }
    const late = d.kept.length - r.kept.length; toast(`${d.removed.length === 1 ? "Conversa excluída" : d.removed.length + " conversas excluídas"}.${late > 0 ? ` ${late} ficou, porque estava em uso.` : ""}${d.unfinished.length ? " Uma parte está aberta em outro programa; a próxima exclusão termina de apagar." : ""}`, late > 0 || d.unfinished.length > 0); marked.clear(); picking = false; if (found) for (const i of d.removed) delete found.found[i]; if (pid !== S.current) return; if (d.removed.includes(open)) select(null); loadList();
  };
  const chatRows = c => [["Renomear…", "pencil", () => setTitle(c)], ...(c.started ? [["Continuar em conversa nova", "arrow-right", () => goOn(c)]] : []), c.archived ? ["Restaurar", "archive", () => putAway(null, [c], false)] : ["Arquivar", "archive", () => putAway(null, [c], true)], ["Selecionar várias", "list-checks", () => { picking = true; marked.add(c.id); drawList(); }], null, ["Excluir conversa…", "trash-2", () => erase(null, [c]), true]];
  const choice = (id, label, rows) => { const s = h("select", { id, data: { key: id }, "aria-label": label, onchange: e => { sift[id.slice(2)] = e.target.value; drawList(); } }, rows.map(([v, t]) => h("option", { value: v }, t))); s.value = sift[id.slice(2)]; return s; };
  const drawList = () => window.live(threads, [list, open, archived, finding, picking, [...marked], found, sift], () => {
    find.hidden = pick.hidden = !list.chats.length; find.setAttribute("aria-pressed", String(finding)); pick.setAttribute("aria-pressed", String(picking)); if (!list.chats.length) finding = picking = false; const ids = new Set(list.chats.map(c => c.id)); for (const i of marked) if (!ids.has(i)) marked.delete(i);
    const v = listed(), more = list.chats.filter(c => c.archived).length, chosen = list.chats.filter(c => marked.has(c.id)), any = found || sift.account || sift.agent || sift.state, who = new Map(list.chats.map(c => [c.profile, c.account || PROVIDERS[c.provider] + " (conta removida)"]));
    if (finding && !sieve.firstChild) sieve.append(seek, h("div.sift")); if (finding) $(".sift", sieve).replaceChildren(choice("f-account", "Conta", [["", "Todas as contas"], ...who]), choice("f-agent", "Agente", [["", "Todos os agentes"], ...Object.entries(PROVIDERS)]), choice("f-state", "Situação", Object.entries(FILTER)));
    const line = c => { const [t, tone] = CHAT_STATES[c.state], hit = found && found.found[c.id], row = h("button.job", { type: "button", "aria-current": c.id === open ? "true" : null, data: { key: c.id }, onclick: () => { if (!picking) { select(c.id); return; } marked.has(c.id) ? marked.delete(c.id) : marked.add(c.id); drawList(); }, oncontextmenu: e => menu(e, [named(c), c.account], chatRows(c)) }, h("div.job-icon", { class: c.asks ? "amber" : tone }, icon("message-square")), h("div", {}, h("div.job-title", {}, named(c)), h("div.job-meta", {}, `${c.account || PROVIDERS[c.provider]} · ${ago(Math.max(0, Date.now() / 1000 - c.updated))}${found && c.archived ? " · arquivada" : ""}`), hit && hit.text && h("div.job-meta", {}, hit.text)), h("div.status", {}, h("span", { class: c.asks ? "amber" : tone }, c.asks ? "Esperando você" : c.state === "done" || c.state === "new" ? "" : t)));
      return picking ? h("div.pick-row", {}, h("input", { type: "checkbox", checked: marked.has(c.id), "aria-label": "Selecionar " + named(c), data: { key: "m" + c.id }, onchange: e => { e.target.checked ? marked.add(c.id) : marked.delete(c.id); drawList(); } }), row) : row; };
    return [finding && h("div.pad.finder", {}, sieve), found && found.partial && h("p.note.amber.pad", {}, "A pesquisa parou no limite de tempo. Pode haver mais conversas com estas palavras."),
      picking && h("div.pad.actions.mid", {}, button(v.length && v.every(c => marked.has(c.id)) ? "Limpar" : "Todas", null, () => { const all = v.every(c => marked.has(c.id)); marked.clear(); if (!all) v.forEach(c => marked.add(c.id)); drawList(); }, "small ghost"), chosen.some(c => !c.archived) && button("Arquivar", null, e => putAway(e.currentTarget, chosen.filter(c => !c.archived), true), "small"), chosen.some(c => c.archived) && button("Restaurar", null, e => putAway(e.currentTarget, chosen.filter(c => c.archived), false), "small"), chosen.length > 0 && button(`Excluir (${chosen.length})`, "trash-2", e => erase(e.currentTarget, chosen), "small ghost bin")),
      v.length ? h("div.rows.threads", {}, v.map(line)) : h("p.note.pad", {}, any ? "Nenhuma conversa com esta pesquisa." : archived ? "Nenhuma conversa arquivada." : "As conversas deste projeto aparecem aqui."), !found && (more > 0 || archived) && h("div.pad", {}, button(archived ? "Voltar às conversas" : `Arquivadas (${more})`, null, () => { archived = !archived; marked.clear(); drawList(); }, "ghost"))];
  });
  // Changes go to the engine one after the other, and a message waits for them: it must never run with older permissions than the window shows.
  let saving = Promise.resolve(), pending = 0, failed = false, kept = null, sending = false;
  const update = (what, guess) => {
    const id = open, pid = S.current; if (!pending++ || kept.id !== id) { kept = chat; failed = false; } if (guess) { chat = { ...chat, ...guess }; drawSetup(true); drawTop(); }
    return saving = saving.then(async () => { try { const r = await rf.change("chats.update", { project: pid, chat: id, ...what }); if (kept.id === id) kept = r; } catch (e) { if (kept.id === id) failed = true; oops(e); } if (!--pending && chat && chat.id === kept.id) { chat = kept; drawSetup(true); drawTop(); } });
  };
  const save = change => { if (chat) return update({ settings: change }, { settings: { ...chat.settings, ...change } }); if (open) return; Object.assign(draft.settings, change); drawSetup(true); drawTop(); };
  const select_ = (id, label, rows, value, onchange, more = {}) => [h("label", { htmlFor: id }, label), h("select", { id, onchange: e => onchange(e.target.value), ...more }, rows.map(([v, t, off]) => h("option", { value: v, selected: v === value, disabled: !!off }, t)))];
  const tick = (id, label, note, value, onchange, off) => h("label.check-row", { htmlFor: id }, h("input", { type: "checkbox", id, checked: value, disabled: off, onchange: e => onchange(e.target.checked) }), h("span", {}, label, note && h("small", {}, note)));
  const drawSetup = force => {
    if (!accounts) { setup.replaceChildren(waiting()); return; }
    const s = settings(), a = acc(), o = a && options[a.id], run = !!live || sending, given = !!(a && list && list.consent[a.provider]), key = JSON.stringify([open, s, accounts, o, run, chat && chat.started, given]); if (!force && setup._key === key) return; setup._key = key;
    const models = o && o.models || [], m = models.find(x => x.id === s.model), efforts = (m || models.find(x => x.default) || models[0] || { efforts: [] }).efforts, focus = document.activeElement && setup.contains(document.activeElement) ? document.activeElement.id : null;
    setup.replaceChildren(...[
      select_("c-acc", "Conta", accounts.map(x => [x.id, `${x.name} · ${ACCOUNT_STATES[x.state][0]}`]), a && a.id, pickAccount, { disabled: run || !!(chat && chat.started) }), chat && chat.started && h("p.note", {}, "Cada conversa fica com a conta em que começou."),
      select_("c-model", "Modelo", [["", "Padrão da conta"], ...models.map(x => [x.id, x.name]), ...(s.model && !m ? [[s.model, s.model]] : [])], s.model || "", v => save({ model: v || null, effort: null }), { disabled: run || !models.length }),
      select_("c-effort", "Esforço de raciocínio", [["", "Padrão do modelo"], ...efforts.map(x => [x, EFFORTS[x] || x])], s.effort || "", v => save({ effort: v || null }), { disabled: run || !efforts.length }),
      select_("c-mode", "Permissões", Object.entries(MODE_NAMES).map(([k, [t]]) => [k, t]), s.mode, v => save({ mode: v }), { disabled: run }), h("p.note", {}, MODE_NAMES[s.mode][1]),
      tick("c-data", "Dados do projeto", "Lista de arquivos, tarefas, resultados, logs e workers, só leitura.", s.data, v => save({ data: v, ...(v || s.engine ? {} : { jobs: [] }) }), run),
      tick("c-engine", "Consultar o motor", "Índice dos programas analisados deste projeto, só leitura.", s.engine, v => save({ engine: v, ...(v || s.data ? {} : { jobs: [] }) }), run),
      (s.engine || s.data) && select_("c-web", "Pesquisa na internet", Object.entries(WEB_NAMES), s.web, v => save({ web: v }), { disabled: run }),
      (s.engine || s.data) && s.mode !== "chat" && h("fieldset.choices", {}, h("legend", {}, "Tarefas que o agente pode criar na fila"), Object.keys(TYPES).filter(k => k !== "texture-2x").map(k => tick("c-job-" + k, TYPES[k][0], null, s.jobs.includes(k), v => save({ jobs: v ? [...s.jobs, k] : s.jobs.filter(x => x !== k) }), run)), h("p.note", {}, "Só na fila deste computador, sem Google Drive. Um worker precisa estar iniciado.")),
      (s.engine || s.data) && s.mode === "autonomous" && s.jobs.length > 0 && tick("c-ask", "Perguntar antes de cada tarefa", "Sem isto, o agente cria sozinho as tarefas marcadas acima.", s.ask_jobs, v => save({ ask_jobs: v }), run),
      s.mode !== "chat" && tick("c-cmd", "Pode pedir comandos", a && a.provider === "codex" ? "Roda na área isolada do Codex, que pode ler outros arquivos deste computador. Sair dela pede sua aprovação." : "Cada comando espera a sua aprovação.", s.commands, v => save({ commands: v }), run),
      s.mode !== "chat" && h("div.half.tight", {}, h("div", {}, select_("c-min", "Tempo máximo", [10, 30, 60, 120, 240].map(n => [String(n), n < 60 ? n + " min" : n / 60 + " h"]), String(s.minutes), v => save({ minutes: +v }), { disabled: run })), h("div", {}, select_("c-steps", "Passos", [20, 60, 150, 400].map(n => [String(n), String(n)]), String(s.steps), v => save({ steps: +v }), { disabled: run }))),
      select_("c-ctx", "Contexto", Object.entries(CONTEXTS).map(([k, [t]]) => [k, t]), s.context, v => save({ context: v }), { disabled: run }), h("p.note", {}, CONTEXTS[s.context][1]),
      select_("c-max", "Parar uma resposta depois de", [["", "Sem limite de tokens"], ...[20000, 50000, 100000, 300000].map(n => [String(n), num(n) + " tokens novos"]), ...(s.budget && ![20000, 50000, 100000, 300000].includes(s.budget) ? [[String(s.budget), num(s.budget) + " tokens novos"]] : [])], String(s.budget || ""), v => save({ budget: v ? +v : null }), { disabled: run }), button("Consumo do projeto", "activity", e => projectUse(S.current, e.currentTarget), "ghost"),
      given && h("div.pair", {}, h("span", {}, `Envio para a ${MAKERS[a.provider]} permitido neste projeto`), button("Retirar", null, async e => { sending = send.disabled = true; let said = null; try { const r = await busy(e.currentTarget, () => rf.change("chats.consent", { project: S.current, provider: a.provider, allow: false })); if (r) { said = r.pending ? `Permissão retirada. ${r.pending === 1 ? "Uma resposta ainda está sendo encerrada" : `${r.pending} respostas ainda estão sendo encerradas`}, e o fim ainda não foi confirmado. Veja em Conversas.` : r.stopped ? "Permissão retirada, e a resposta parou. O que já foi enviado não pode ser desfeito." : "Permissão retirada. O que já foi enviado não pode ser desfeito."; await loadList(); } } finally { sending = false; drawTop(); drawSetup(true); } if (said) toast(said); }, "small", { disabled: sending, data: { key: "revoke" } })),
    ].flat().filter(Boolean)); if (focus && $("#" + focus)) $("#" + focus).focus({ preventScroll: true });
  };
  const drawQuota = async () => { const a = acc(); if (!a) return; if (shown !== a.id) { shown = a.id; quotaCard.hidden = true; quota.replaceChildren(); } const mine = ++asked; try { const u = await rf.call("agents.usage", { profile: a.id }); if (mine !== asked || !acc() || acc().id !== a.id || shown !== a.id) return; quotaCard.hidden = !u.windows.length; told = u; quota.replaceChildren(...usageRows(u)); } catch { quotaCard.hidden = true; } };
  const loadOptions = async () => { drawQuota(); const a = acc(); if (!a || a.state !== "subscription" || options[a.id]) return; options[a.id] = { models: [] }; try { options[a.id] = await rf.call("agents.options", { profile: a.id }); } catch { delete options[a.id]; } if (!closed) drawSetup(); };
  const marks = accountMarks(() => { if (closed) return; shown = told = null; quotaCard.hidden = true; quota.replaceChildren(); options = {}; loadAccounts(true).catch(oops); });
  const loadAccounts = async again => { await marks.sync(); const r = await rf.call("agents.list", { again: !!again }); accounts = r.accounts; if (!chat && !(draft && again)) { draft = null; newDraft(); } drawSetup(true); drawTop(); drawWelcome(); loadOptions(); return r; };
  const pickAccount = async v => { if (!chat) { draft.profile = v; Object.assign(draft.settings, { model: null, effort: null }); } else await update({ profile: v }); drawSetup(true); drawTop(); drawWelcome(); loadOptions(); };
  const login = async (a, el) => { if (await signIn(a, el)) { shown = null; quotaCard.hidden = true; delete options[a.id]; loadAccounts(true).catch(oops); } };

  // ---- actions
  // A new conversation that knows a short extract of the old one. The engine makes it, so this step costs no tokens.
  const goOn = async c => { c = c && c.id ? c : chat; if (!c) return; const r = await busy(null, () => rf.change("chats.create", { project: S.current, profile: c.profile, settings: c.settings, before: c.id })); if (!r) return; toast("Conversa nova com um extrato da anterior: primeiro pedido, últimos pedidos e última resposta."); await loadList(); select(r.id); text.focus(); };
  const rename = () => setTitle(chat), archive = e => putAway(e.currentTarget, [chat], !chat.archived);
  const drawChips = () => { chips.hidden = !files.length; chips.replaceChildren(...files.map(f => h("span.tag", {}, icon(f.image ? "image-upscale" : "file"), base(f.path), h("button.ghost", { type: "button", "aria-label": "Tirar " + base(f.path), onclick: () => { files = files.filter(x => x !== f); drawChips(); } }, icon("x"))))); };
  const attach = async el => {
    const r = await busy(el, () => rf.call("files.list", { project: S.current })); if (!r) return; const chosen = new Map(files.map(f => [f.id, f])), rows = h("div.send-list.pick-list", { tabIndex: 0 });
    const draw = v => rows.replaceChildren(...(v.length ? v.slice(0, 200).map(f => h("label.check-row", { htmlFor: "f-" + f.id }, h("input", { type: "checkbox", id: "f-" + f.id, checked: chosen.has(f.id), disabled: f.local === "missing", onchange: e => { e.target.checked ? chosen.set(f.id, f) : chosen.delete(f.id); } }), h("span", {}, base(f.path), h("small", {}, bytes(f.size) + (f.image ? " · imagem" : ""))))) : [h("p.note", {}, "Nenhum arquivo neste projeto ainda.")])); draw(r.files);
    const ok = await modal("wide", close => [h("h2", {}, "Anexar arquivos do projeto"), h("p", {}, `Imagens e textos são enviados para a ${MAKERS[acc().provider]}. De outros arquivos, vão só o nome e o tamanho.`), rows, h("div.dialog-actions", {}, button("Adicionar do computador", "upload", async e => { const ids = await importFiles(S.current, e.currentTarget); if (!ids) return; const n = await rf.call("files.list", { project: S.current }); n.files.filter(f => ids.includes(f.id)).forEach(f => chosen.set(f.id, f)); draw(n.files); }), button("Voltar", null, () => close(false)), button("Anexar", "check", () => close(true), "primary"))]).answer;
    if (ok) { files = [...chosen.values()].slice(0, 20); drawChips(); text.focus(); }
  };
  const consent = async (provider, what) => {
    const p = current(), yes = await ask(what === "data" ? `Permitir também os dados deste projeto para a ${MAKERS[provider]}?` : `Enviar conteúdo deste projeto para a ${MAKERS[provider]}?`, `${what === "data" ? "Você já permitiu o envio de mensagens e anexos. Agora o agente também pode consultar o projeto: " : "Suas mensagens, os anexos e tudo o que o agente ler em "}${what === "data" ? "" : p.title + " vão para o serviço do " + PROVIDERS[provider] + ", com a sua conta. O agente pode consultar "}${DATA_TOLD} ${what === "data" ? "O que ele ler vai para o serviço do " + PROVIDERS[provider] + ". Para não permitir, desmarque Dados do projeto em Esta conversa. " : ""}${p.storage === "local-only" ? "Este projeto fica só neste computador: esta permissão não muda isso para o Google Drive nem para workers na nuvem. " : ""}Vale para este projeto e este agente, até você retirar em Esta conversa.`, "Permitir envio"); return yes && busy(null, () => rf.change("chats.consent", { project: S.current, provider, allow: true }));
  };
  const submit = async () => {
    const t = text.value.trim(); if (!t || live || sending || send.disabled) return; sending = send.disabled = true; drawSetup(true);
    try {
      if (pending) { await saving; if (failed) return; }
      const pid = S.current; if (!chat) { chat = await rf.change("chats.create", { project: pid, profile: draft.profile, settings: draft.settings }); open = chat.id; remember(open); }
      const go = () => rf.change("chats.send", { project: pid, chat: open, text: t, files: files.map(f => f.id) }); let r = await go();
      if (r.status === "needs_consent") { if (!await consent(r.provider, r.what)) return; r = await go(); }
      text.value = ""; grow(); files = []; drawChips(); stick = true; watch(); loadList();
    } catch (e) { oops(e); } finally { sending = false; drawTop(); drawSetup(true); }
  };
  const drawFiles = async () => { const id = open; if (!id) { changesCard.hidden = true; return; } try { const r = await rf.call("chats.files", { project: S.current, chat: id }); if (id !== open) return; changesCard.hidden = !r.files.length; changes.replaceChildren(...r.files.slice(0, 40).map(f => h("div.store-row", {}, h("div", {}, h("b.mono", {}, f.path), h("small", {}, bytes(f.size))), button("Guardar no projeto", "download", async e => { if (await busy(e.currentTarget, () => rf.change("chats.keep", { project: S.current, chat: id, path: f.path }))) { toast("Cópia guardada nos arquivos do projeto."); App.tick(); } }, "small")))); } catch { changesCard.hidden = true; } };

  // ---- follow a conversation
  const watch = async () => {
    const mine = ++turn, pid = S.current, id = open; let rev = null, errors = 0;
    for (;;) {
      let r; try { r = await rf.call("chats.show", { project: pid, chat: id, since: seq, ...(rev === null ? {} : { rev, wait: 10 }) }); errors = 0; } catch (e) { if (mine !== turn || closed || !page.el.isConnected) return; if (++errors > 2 || e.code !== "offline") { oops(e); return; } await new Promise(x => setTimeout(x, 1500)); continue; }
      if (mine !== turn || !page.el.isConnected) return; const ran = !!live; chat = r.chat; live = r.live; total = r.total; append(r.events); drawNow(); drawTop(); drawSetup(); drawWelcome(); down(); if (live && live.asks.length) loadList();
      if (!live) { if (ran) { loadList(); drawFiles(); drawQuota(); App.tick(); } return; } rev = live.rev;
    }
  };
  const older = () => { const first = events.length ? events[0].n : 1; if (first > 1) log.prepend(h("div.center", {}, button("Mostrar mensagens anteriores", null, async e => { const r = await busy(e.currentTarget, () => rf.call("chats.show", { project: S.current, chat: open, before: first })); if (!r) return; const keep = events; const height = feed.scrollHeight; events = []; seq = 0; log.replaceChildren(); tools.clear(); asks.clear(); append([...r.events, ...keep]); older(); feed.scrollTop = feed.scrollHeight - height; }, "ghost"))); };
  const remember = id => { try { id ? sessionStorage.setItem("chat-" + S.current, id) : sessionStorage.removeItem("chat-" + S.current); } catch { /* storage can be off */ } };
  const select = async id => {
    turn++; open = id; chat = null; events = []; seq = total = 0; live = null; tools.clear(); asks.clear(); log.replaceChildren(); now.replaceChildren(); files = []; drawChips(); stick = true; remember(id);
    if (!id) { newDraft(); drawTop(); drawSetup(true); drawWelcome(); drawFiles(); if (list) drawList(); loadOptions(); text.focus(); return; }
    if (list) drawList(); log.replaceChildren(waiting());
    try { const r = await rf.call("chats.show", { project: S.current, chat: id }); if (open !== id) return; log.replaceChildren(); chat = r.chat; live = r.live; total = r.total; append(r.events); older(); drawNow(); drawTop(); drawSetup(true); drawWelcome(); down(); drawFiles(); loadOptions(); if (live) watch(); } catch (e) { log.replaceChildren(problem(e)); }
  };
  const loadList = async () => { const pid = S.current; try { const r = await rf.call("chats.list", { project: pid }); if (pid === S.current) { list = r; drawList(); if (chat || draft) drawSetup(); } } catch (e) { threads._was = null; threads.replaceChildren(problem(e)); } };
  const box = h("form.composer", { onsubmit: e => { e.preventDefault(); submit(); } }, chips, text, h("div.composer-foot", {}, clip, hint, stop, send)); chips.hidden = true; changesCard.hidden = quotaCard.hidden = true;
  const all = h("div.lab.chat", {}, h("section.card.talk", { "aria-label": "Conversa" }, h("div.card-head", {}, title, state), feed, box), h("div.stack", {}, card("Conversas", h("div.actions", {}, find, pick), threads), card("Esta conversa", null, setup), quotaCard, changesCard)), none = h("section.card", { hidden: true });
  const page = { el: h("div.chat-page", {}, heading("Chat com IA", "Claude Code e Codex, com a sua assinatura e a base de conhecimento do projeto.", button("Nova conversa", "plus", () => { if (current()) select(null); }, "primary")), all, none), refresh() {
    marks.check();
    if (told && !quotaCard.hidden && minute !== Math.floor(Date.now() / 60000)) { minute = Math.floor(Date.now() / 60000); quota.replaceChildren(...usageRows(told)); }
    const p = current(), sig = p ? p.id + p.state : S.projects ? "none" : ""; if (sig === was || !S.projects) return; was = sig; all.hidden = !p || p.state !== "ok"; none.hidden = !all.hidden; if (none.hidden === false) { turn++; none.replaceChildren(p ? problem(new Error(p.problem)) : noProject()); return; }
    list = null; finding = picking = false; seek.value = ""; found = null; looking++; marked.clear(); Object.assign(sift, { account: "", agent: "", state: "" }); newDraft(); let id = null; try { id = sessionStorage.getItem("chat-" + p.id); } catch { /* storage can be off */ }
    drawTop(); loadList().then(() => { if (id && list && list.chats.some(c => c.id === id)) select(id); else select(null); }); loadAccounts().catch(e => { setup.replaceChildren(problem(e)); });
  } }; return page;
} };
