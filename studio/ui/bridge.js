"use strict";
// The only way from the window to the engine. The shell gives call(method, params) and pick(kind); tests give the same.
class EngineError extends Error {
  constructor(code, message, op) { super(message); this.code = code; this.op = op; }
}
const MESSAGES = [
  [/^This work is being carried out/, "O plano deste trabalho está em execução. Pare antes de mudar."],
  [/^The jobs of this plan wait, but no worker/, "As tarefas estão na fila, mas nenhum worker as pega. Abra a Fila de tarefas e veja o motivo."],
  [/^A build needs the DLLs of the game/, "A compilação usa as DLLs do jogo. Vincule o jogo em Mods & jogos primeiro."],
  [/^This game has no DLLs that a C# mod/, "Não há DLLs que um mod em C# possa usar. Em jogos IL2CPP, abra o jogo uma vez com o loader e leia a pasta de novo."],
  [/^The loader that this source uses/, "O loader que este código usa não está na pasta do jogo. Instale o loader primeiro."],
  [/^The .NET SDK is not installed/, "Falta o SDK do .NET neste computador."],
  [/^The compiler found/, "O compilador achou erros no código."],
  [/^These files hold several C# projects/, "Há mais de um projeto C# aqui. Escolha os arquivos de um só."],
  [/^This source asks the compiler to open a key/, "Este código pede ao compilador um arquivo de chave. Retire AssemblyKeyFile ou AssemblyKeyName."],
  [/^There is no C# source code/, "Não há código C# nestes arquivos."],
  [/^No program on this computer opens 7z/, "Nenhum programa deste computador abre 7z ou RAR. O Windows 11 atualizado já abre; o 7-Zip também serve."],
  [/^The package could not be opened/, "O pacote não abriu. Pode estar danificado ou ter senha."],
  [/^The package (contains a link|holds too much)/, "O pacote tem atalhos inseguros ou arquivos demais, e não foi aberto."],
  [/^Unknown result. Search again/, "Este resultado não está mais guardado. Pesquise de novo."],
  [/^The \w+ looks like it has an address, a key or a folder/, "Estas palavras parecem conter um endereço, uma chave ou uma pasta pessoal. A pesquisa vai para serviços públicos: escreva sem isso."],
  [/^Write the \w+ in one line/, "Escreva em uma linha, com poucas palavras."],
  [/limits requests now/, "Este site limita os pedidos agora. Tente mais tarde."],
  [/^This page is only for the browser/, "Esta página só abre no navegador."],
  [/^The subscription of this account is at its limit/, "A assinatura desta conta está no limite. Espere a renovação, transfira para outro agente ou escolha continuar mesmo assim."],
  [/^This checkpoint is damaged/, "Este checkpoint está danificado e não foi usado. Escolha outro."],
  [/^(This checkpoint does not exist|There is no whole checkpoint)/, "Este checkpoint não existe mais."],
  [/^Files of this checkpoint are missing or damaged/, "Faltam arquivos deste checkpoint, ou eles estão danificados. Nada foi mudado. Escolha outro."],
  [/^Not enough free disk space for a checkpoint/, "Não há espaço livre no disco para um checkpoint."],
  [/^Another task made its own version of/, "Outra tarefa fez a própria versão de um destes arquivos. Junte as versões ou diga que as duas ficam."],
  [/^The other version is not text/, "A outra versão não é texto ou mudou. Junte à mão, ou mantenha as duas."],
  [/^The warning has to come before the stop/, "O aviso precisa vir antes da parada."],
  [/^This step has ended/, "Esta etapa já terminou. Para mudar, peça para repetir."],
  [/^This row is not in the log any more/, "Este registro já saiu do limite de espaço."],
  [/^This package is not here any more/, "Este pacote não está mais aqui. Prepare de novo."],
  [/^(This report is not here any more|Unknown (row|place|part))/, "Este registro não está mais aqui."],
  [/^The files of this game are not indexed yet/, "Os arquivos deste jogo ainda não foram indexados."],
  [/^The folder of this game is not there now/, "A pasta do jogo não está neste computador agora. O disco pode estar desligado, ou o jogo foi movido."],
  [/^Choose the folder of a game or its program/, "Escolha a pasta de um jogo ou o executável dele (.exe)."],
  [/^This folder is too general/, "Esta pasta é geral demais. Escolha a pasta do jogo."],
  [/^The project and the game must be/, "O projeto e o jogo precisam ficar em pastas diferentes."],
  [/^(Unknown game|Invalid game|The record of this game is damaged)/, "Este vínculo com o jogo não pôde ser lido. O jogo não mudou."],
  [/^(Not in the index of this game|These files are too large together)/, "Um arquivo não está mais no índice, ou são grandes demais juntos. Atualize o índice ou escolha menos."],
  [/^(The files of this game are being indexed|This game is being indexed|Another window is indexing)/, "Os arquivos deste jogo estão sendo indexados. Espere ou pare o índice."],
  [/^This game is not being indexed/, "O índice já terminou."],
  [/^At most \d+ games/, "Um projeto pode ter até 20 jogos vinculados."],
  [/^A mod is not on this computer now/, "O arquivo deste mod não está neste computador agora."],
  [/^The engine is working on this now/, "O Studio está trabalhando neste pedido. Pare antes de mudar."],
  [/^This work has ended/, "Este trabalho foi encerrado."],
  [/^(This work is damaged|Unknown work|Invalid work)/, "Este trabalho não pôde ser lido. Os arquivos do projeto não mudaram."],
  [/^Describe first what you want|^Describe the goal/, "Descreva o objetivo em até 8.000 letras."],
  [/^Name the game or program/, "Escreva o nome do jogo ou programa para pesquisar. Só a análise não precisa dele."],
  [/^Nothing is running for this work/, "Nada está em andamento neste trabalho."],
  [/^No site knows this game/, "Nenhum site conhece o jogo por este nome. Tente o nome em inglês, como na loja."],
  [/^The agent named no searches/, "O agente não disse buscas que pudessem ser lidas. As áreas foram usadas no lugar."],
  [/^No site answered/, "Nenhum site respondeu. Isso não diz nada sobre existir ou não um mod."],
  [/^The recommendation names no mod/, "A recomendação não cita nenhum mod que foi achado."],
  [/^(No recommendation could be read|The recommendation has no valid)/, "A resposta do agente não trazia uma recomendação que pudesse ser lida."],
  [/^The permission to send this project was taken back/, "A permissão de enviar este projeto foi retirada."],
  [/^The agent ended with/, "O agente não terminou a resposta."],
  [/^Analyse and search first/, "Analise e pesquise antes de montar o plano."],
  [/^Choose the mod to use/, "Escolha qual mod utilizar."],
  [/^Choose a found mod or bring files/, "Inclua um mod na decisão ou traga arquivos para trabalhar."],
  [/^An original work uses no other mod/, "Um trabalho original não usa outros mods. Tire os incluídos ou mude o caminho."],
  [/^Permission needed/, "Um mod incluído ainda não permite alterações. Registre a permissão do autor antes."],
  [/^The plan changed since it was shown/, "O plano mudou. Veja a versão nova antes de aprovar."],
  [/^Choose at least one step/, "Marque ao menos uma etapa do plano."],
  [/^This step was not approved/, "Esta etapa não foi aprovada."],
  [/^A team needs at least who builds/, "Uma equipe precisa de quem executa e de quem revisa."],
  [/^Choose at most \d+ recorded files/, "São até 1.000 arquivos, e todos precisam estar no projeto."],
  [/^Links are not followed/, "A pasta tem um atalho ou link, que não é seguido. Escolha outros arquivos."],
  [/^Invalid file name in this folder/, "Um arquivo da pasta tem um nome que não pode ser copiado."],
  [/^Choose 2 to \d+ mods/, "Escolha de 2 a 20 mods."],
  [/^A mod is not on this computer now/, "Um destes ZIPs não está neste computador agora."],
  [/cannot be compared: /, "Um destes arquivos não pode ser comparado. Só ZIPs comuns podem."],
  [/^These mods are too large to compare/, "Estes mods são grandes demais para comparar aqui."],
  [/^Decide first which mod wins/, "Escolha antes qual mod vale em cada arquivo."],
  [/^The trial takes mods with up to/, "O ensaio aceita mods com até 256 arquivos, 16 MB por arquivo e 64 MB juntos."],
  [/^HTTP 429|provider limits requests/, "O site pediu uma pausa. Tente de novo mais tarde."],
  [/^A key for .+ is needed/, "Este site pede uma chave sua. Veja Integrações e APIs."],
  [/^HTTP \d+; the service does not accept/, "O serviço não aceitou a chave guardada. Teste ou troque em Integrações e APIs."],
  [/^This credential is not set/, "Esta chave não está mais guardada."],
  [/^HTTP \d+; no automatic/, "O site recusou a pesquisa. Nada foi tentado de novo."],
  [/^Network unavailable or timed out/, "O site não respondeu. Confira a internet e tente de novo."],
  [/^Unexpected (answer|response)|^Response exceeds/, "O site respondeu de um jeito que o Studio não conhece. Ele pode ter mudado."],
  [/^Choose the game for each source|^Choose at least one source/, "Escolha o jogo em cada site marcado."],
  [/^Supply at least two letters/, "Este site só procura com pelo menos duas letras no texto."],
  [/^Too many saved searches/, "Há pesquisas salvas demais. Exclua uma antes."],
  [/signed in or out meanwhile/, "O login desta conta mudou enquanto o uso era consultado. Verifique de novo."],
  [/account is answering now/, "Esta conta está respondendo agora, ou outra janela está mudando o login. Pare a resposta antes."],
  [/account is signing in or out/, "Esta conta está entrando ou saindo agora. Espere terminar."],
  [/changed after it was added to the project/, "Um arquivo anexado mudou depois de entrar no projeto. Adicione-o de novo."],
  [/conversation could not be saved/i, "Não foi possível salvar a conversa. Confira o espaço livre no disco. Nada novo foi enviado."],
  [/not enough free disk space/i, "Não há espaço livre suficiente no disco."],
  [/this project is not open/i, "Este projeto não está aberto no Studio."],
  [/expected a real project directory|unsafe ledger|malformed project|No such file|FileNotFound/i, "Esta pasta não é um projeto do ReverseForge ou não existe mais."],
  [/FileExists|File exists/i, "Já existe uma pasta com este nome nesse lugar."],
  [/lowercase slug/i, "Use só letras minúsculas, números e hífen no nome da pasta."],
  [/this project is local-only/i, "Este projeto está só neste computador. Mude a política dele em Armazenamento para usar o Google Drive."],
  [/approval belongs to another|list changed since/i, "A lista de arquivos mudou. Confira de novo antes de aprovar."],
  [/cloud mode needs a connected|Google Drive is not connected/i, "O modo Cloud precisa do Google Drive conectado. Conecte em Armazenamento ou escolha outro modo."],
  [/in cloud mode, jobs run only/i, "No modo Cloud, as tarefas não rodam neste computador. Escolha Local ou Hybrid."],
  [/the store to gdrive/i, "O modo Cloud usa o Google Drive como armazenamento do projeto."],
  [/only failed or cancelled/i, "Só tarefas com falha ou canceladas podem ser repetidas."],
  [/is not here or was changed/i, "Um arquivo desta tarefa não está mais neste computador ou foi alterado."],
  [/fewer than 30 usable frames/i, "A captura tem menos de 30 quadros utilizáveis."],
  [/worker (ended|did not start)/i, "O worker não conseguiu iniciar."],
  [/cannot be shown|too large for a preview/i, "Esta imagem não pode ser mostrada."],
  [/not an android|unsupported.*package|Expected.*ZIP|bad zip/i, "O arquivo não é um APK que o motor consiga ler."],
  [/pillow is not installed/i, "Falta o pacote de imagens (Pillow) neste computador. Veja Configurações."],
  [/PresentMon|columns/i, "O arquivo não é uma captura do PresentMon reconhecida."],
  [/gcloud\) is not on the PATH/, "O programa gcloud (Google Cloud CLI) não foi encontrado neste computador."],
  [/gcloud is not signed in/, "O gcloud não está conectado. Abra o PowerShell e use: gcloud auth login"],
  [/no cloud worker would get a job/, "Este projeto está no modo Local, então um worker na nuvem não receberia tarefas. Mude para Cloud ou Hybrid."],
  [/above what is left of your limit/, "A estimativa passa do limite que você definiu. Escolha menos horas ou mude o limite com: reverseforge cloud-limit --usd VALOR"],
  [/already has a machine/, "Este projeto já tem uma máquina. Remova-a antes de criar outra."],
  [/earlier try left parts/, "Uma criação anterior parou no meio com outras opções. Use as mesmas para continuar, ou remova tudo antes."],
  [/main branch has version/, "A versão deste programa não é a mesma do GitHub. Atualize o programa antes de criar um worker."],
  [/invalid google cloud project/i, "Confira o ID do projeto: letras minúsculas, números e hífen, como em meu-projeto-123."],
  [/cannot use the GPU/, "O PyTorch deste ambiente não conseguiu calcular na placa. O ambiente não foi escolhido."],
  [/no Python environment/, "Esta pasta não tem um ambiente Python. Escolha a pasta do ambiente, por exemplo venv-texturas."],
  [/Python 3\.11 or newer/, "Este Python é antigo. É preciso o 3.11 ou mais novo."],
  [/Python of the worker/, "O Python deste ambiente não respondeu. Ele não foi escolhido."],
  [/Choose a folder outside/, "Escolha uma pasta fora da pasta do projeto."],
  [/Choose a folder that exists/, "Esta pasta não existe mais."],
  [/No program on this computer opens/, "Nenhum programa deste computador abre este tipo de arquivo. Instale um visualizador ou abra a pasta."],
  [/Files of this type are not opened/, "Este tipo de arquivo não é aberto pelo Studio. Use a pasta dele."],
  [/list changed since it was shown/, "A lista mudou depois de aberta. Nada foi excluído. Confira de novo."],
  [/not on this computer now|result file is not here/, "Este arquivo não está mais neste computador."],
  [/more than 1000 files/, "Este resultado tem mais de 1000 arquivos. Abra a pasta de saída e copie por lá."],
  [/Another account has this name/, "Outra conta já tem este nome. Escolha um nome diferente."],
  [/Unknown conversation/, "Esta conversa não existe mais. Ela pode ter sido excluída em outra janela."],
  [/package with this name and version exists/, "Já existe um pacote com este identificador e esta versão. Mude a versão."],
  [/file of this package is open/, "Um arquivo deste pacote está aberto em outro programa. Feche-o e tente de novo."],
  [/More than 2 GB/, "São mais de 2 GB. Divida em pacotes menores ou use o comando mod-package-parts."],
  [/hash mismatch|digest mismatch|member mismatch|archive cannot be read|Invalid ZIP|Unexpected ZIP/i, "o conteúdo não confere com os hashes do recibo."],
  [/Unsafe archive|Archive absent|no receipt/, "falta o arquivo ZIP ou o recibo."],
  [/Potential secret file/, "Um arquivo parece ter uma senha ou chave e não entra em um pacote."],
  [/Conflicting archive paths|Unsafe package path|Invalid relative package path/, "Um nome de arquivo não pode ser usado dentro do pacote."],
  [/declare the AI/, "O pacote tem texturas feitas com IA, e isso precisa ser declarado."],
  [/no analysis|knowledge index|import .* first|nothing.*indexed/i, "Este projeto ainda não tem um índice de funções."],
];
const CODES = { offline: "O motor não está respondendo.", needs_confirmation: "Esta ação precisa da sua confirmação.", not_found: "Não encontrado.", no_store: "O cofre de credenciais do sistema não está disponível.", system: "O sistema recusou a operação.", internal: "O motor encontrou um erro interno.", invalid: "O motor recusou o pedido." };
function explain(e) {
  const raw = String(e && e.message || e), hit = MESSAGES.find(([r]) => r.test(raw));
  return { text: hit ? hit[1] : CODES[e && e.code] || CODES.internal, detail: raw === CODES.offline ? "" : raw };
}
const rf = (() => {
  const shell = window.__rfShell || (window.__TAURI__ && { call: (method, params) => window.__TAURI__.core.invoke("engine_call", { method, params }), pick: kind => window.__TAURI__.core.invoke("pick", { kind }), restart: () => window.__TAURI__.core.invoke("engine_restart"), open: url => window.__TAURI__.core.invoke("open_page", { url }), fault: error => window.__TAURI__.core.invoke("page_fault", { error }), rescue: () => window.__TAURI__.core.invoke("rescue_package") });
  let online = null; const listeners = [];
  const set = v => { if (v !== online) { online = v; listeners.forEach(f => f(v)); } };
  async function call(method, params = {}) {
    if (!shell) { set(false); throw new EngineError("offline", CODES.offline); }
    let answer, timer;
    try { answer = await Promise.race([shell.call(method, params), new Promise((_, no) => { timer = setTimeout(() => no(new Error("timeout")), 120000); })]); }
    catch { set(false); throw new EngineError("offline", CODES.offline); }
    finally { clearTimeout(timer); }
    set(true);
    if (answer.error) throw new EngineError(answer.error.code, answer.error.message, answer.error.op);
    return answer.result;
  }
  // A fault of the page itself goes to the log: through the engine, or through the shell while the engine is away.
  function fault(where, e) {
    const error = { where, type: String(e && e.name || "Error"), text: String(e && e.message || e).slice(0, 2000), stack: String(e && e.stack || "").slice(0, 8000), page: document.title.split(" · ")[0] };
    call("diagnostics.report", { error }).catch(() => shell && shell.fault && shell.fault(error)).catch(() => {});
  }
  addEventListener("error", e => fault("script", e.error || e.message)); addEventListener("unhandledrejection", e => fault("promise", e.reason));
  return { fault, rescue: () => shell && shell.rescue ? shell.rescue() : Promise.reject(new EngineError("offline", CODES.offline)), open: url => shell && shell.open ? shell.open(url) : Promise.resolve(false), call, change: (method, params = {}) => call(method, { ...params, confirmed: true }), pick: kind => shell ? shell.pick(kind) : Promise.resolve([]), restart: () => shell && shell.restart ? shell.restart() : Promise.resolve(), onOnline: f => listeners.push(f), get online() { return online; } };
})();
