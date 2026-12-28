"use strict";
{
// ---- small helpers. Text from the engine is always set as text, never as markup.
const $=s=>document.querySelector(s),main=$("#main");
const h=(tag,props,...kids)=>{
  const [name,...cls]=tag.split("."),e=document.createElement(name);if(cls.length)e.className=cls.join(" ");
  for(const [k,v] of Object.entries(props||{})){if(v==null||v===false)continue;if(k.startsWith("on"))e.addEventListener(k.slice(2),v);else if(k in e&&k!=="list"&&k!=="for")e[k]=v;else e.setAttribute(k,v===true?"":v)}
  e.append(...kids.flat(9).filter(x=>x!=null&&x!==false).map(x=>x instanceof Node?x:String(x)));return e};
let key=sessionStorage.getItem("rf-key"),state=null,lives=[],timer;
const say=(text,ms=9000)=>{const t=$("#toast");t.textContent=text;t.hidden=false;clearTimeout(say.t);say.t=setTimeout(()=>t.hidden=true,ms)};
const size=n=>n>=1e9?(n/1e9).toLocaleString("pt-BR",{maximumFractionDigits:1})+" GB":n>=1e6?Math.round(n/1e6).toLocaleString("pt-BR")+" MB":n>=1e3?Math.round(n/1e3).toLocaleString("pt-BR")+" KB":n+" bytes";
const clock=t=>new Date(t*1000).toLocaleTimeString("pt-BR",{hour:"2-digit",minute:"2-digit"});
async function api(path,body,raw){
  const r=await fetch(path,{method:body===undefined?"GET":"POST",headers:{"X-RF-Key":key||""},body:body===undefined||raw?body:JSON.stringify(body)});
  if(path.startsWith("/api/file")&&r.ok)return r.blob();
  const d=await r.json();if(r.status===403){key=null;locked();}
  if(!r.ok)throw Error(d.error||"Erro "+r.status);return d}
const act=(name,args={})=>api("/api/do/"+name,args);
// A button or form that shows that it works, and says what went wrong.
async function guard(button,f){if(button)button.disabled=true;try{return await f()}catch(e){say(explain(e.message))}finally{if(button)button.disabled=false;refresh()}}
const button=(text,f,cls="")=>h("button"+(cls&&"."+cls),{type:"button",onclick:e=>guard(e.currentTarget,f)},text);
const form=(f,...kids)=>h("form",{onsubmit:e=>{e.preventDefault();guard(e.target.querySelector("[type=submit]"),()=>f(Object.fromEntries(new FormData(e.target)),e.target))}},kids);
const field=(text,props,hint)=>h("label",null,text,h("input",props),hint&&h("small",null,hint));
const check=(text,props)=>h("label.check",null,h("input",{type:"checkbox",value:"yes",...props}),h("span",null,text));
const WORDS=[["No sign-in arrived in time","O login não chegou a tempo. Tente de novo."],["was not enough to work in it","O Google não deixou gravar na pasta escolhida. Você pode repetir usando uma pasta própria do app."],["Select exactly the folder","Marque exatamente a pasta indicada no seletor do Google."],["type Desktop app","O arquivo não é de um cliente OAuth do tipo Desktop app."],["API is not enabled","Ative a Google Drive API no projeto do cliente OAuth."],["not enough free disk","Falta espaço livre no disco."],["These artifacts are private","Estes arquivos são privados. No modo CLOUD, permita que workers na nuvem os leiam ou mude o modo."],["needs a connected Google Drive","O modo CLOUD precisa do Google Drive conectado."],["already running","Isso já está em andamento."],["already has a file","O projeto já tem um arquivo com esse nome."],["File exists","Já existe um projeto com esse nome."],["needs your confirmation","Confirme a autorização para continuar."]];
const explain=m=>{const w=WORDS.find(([a])=>m.includes(a));return w?w[1]:m};
// Parts of a page that follow the state. They are drawn again only when their own data changed, so inputs stay.
function live(pick,draw,tag="div"){const e=h(tag),l={e,pick,draw,old:undefined};lives.push(l);update(l);return e}
function update(l){const d=l.pick(state),j=JSON.stringify(d);if(j===l.old)return;l.old=j;l.e.replaceChildren(...[draw_(l,d)].flat(9).filter(x=>x!=null&&x!==false))}
const draw_=(l,d)=>l.draw(d);
async function refresh(){
  clearTimeout(timer);
  try{state=await api("/api/state");lives=lives.filter(l=>l.e.isConnected||l.fresh);lives.forEach(l=>{l.fresh=false;update(l)});now()}
  catch(e){if(key)$("#now").textContent="O Studio não responde. Abra-o de novo pelo atalho."}
  if(key)timer=setTimeout(refresh,document.hidden?20000:2500)}
const running=()=>state.tasks.filter(t=>t.state==="running"||t.state==="stopping");
function now(){const r=running();$("#now").replaceChildren(r.length?h("a",{href:"#atividade",style:"color:#fff"},r.length===1?TASKS[r[0].name]+"…":r.length+" atividades em andamento"):"Versão "+state.version)}

// ---- words
const TASKS={"setup-tools":"Instalando ferramentas","drive-connect":"Conectando o Google Drive","drive-pilot":"Testando o Google Drive","shared-pilot":"Testando a fila compartilhada","work-here":"Worker deste computador","results-save":"Salvando resultados","results-restore":"Recuperando um resultado","job-fetch":"Buscando um resultado","project-rebuild":"Recriando um projeto","probe-gpu":"Testando a GPU"};
const STATES={queued:"Na fila",running:"Em execução",done:"Concluída",failed:"Falhou",cancelled:"Cancelada",stopped:"Parada",stopping:"Parando"};
const TYPES={inspect:"Inspecionar",decompile:"Descompilar com Ghidra","texture-2x":"Ampliar textura 2×"};
const MODES={local:["LOCAL","Tudo roda neste computador. Nada sai dele, a menos que você escolha guardar resultados no Drive."],hybrid:["HYBRID","Roda aqui ou na nuvem, em quem estiver livre. Arquivos privados ficam neste computador."],cloud:["CLOUD","Só workers na nuvem trabalham. Este computador pode ficar desligado."]};
const KEYS={gemini:"Gemini (nível gratuito)",nexus:"Nexus Mods",github:"GitHub"};
const mood=s=>h("span.state"+(s==="done"?".good":s==="failed"?".bad":""),null,STATES[s]||s);
const task=name=>s=>s.tasks.filter(t=>t.name===name).at(-1)||null;

// ---- one background activity with its log
function activity(name,project){return live(s=>{const t=s.tasks.filter(t=>t.name===name&&(project===undefined||t.project===project)).at(-1);return t&&{id:t.id,state:t.state,last:t.last}},t=>t&&[
  h("p",null,mood(t.state)," ",h("small",null,explain(t.last.replace(/^Error: /,"")))),h("div.row",null,h("a",{href:"#atividade/"+t.id},"Ver detalhes"),t.state==="running"&&button("Parar",()=>api("/api/stop",{id:t.id}),"quiet"))])}

// ---- first setup. Each step looks at what is really there, so it can be left and continued at any time.
const STEPS=[
  {name:"Ferramentas de análise",done:s=>s.tools.ghidra,body:()=>live(s=>s.tools,t=>t.ghidra?h("p.soft",null,"Ghidra e Java estão prontos."):[
    h("p",null,"O Ghidra e o Java servem para descompilar programas. O download tem cerca de 700 MB e ocupa perto de 2 GB. Inspecionar arquivos e ampliar texturas já funciona sem eles."),
    t.can_install?button("Baixar e instalar",()=>act("setup-tools",{authorized:true})):h("p.soft",null,"Esta cópia não foi instalada pelo instalador do Windows. Use scripts/setup-worker.py ou defina GHIDRA_HOME."),activity("setup-tools")])},
  {name:"Google Drive",done:s=>s.drive_connected,body:()=>driveForm()},
  {name:"Teste real do Google Drive",done:s=>!!(s.passed["drive-pilot"]&&s.passed["shared-pilot"]),body:()=>pilots()},
  {name:"Primeiro projeto",done:s=>s.projects.length>0,body:()=>live(s=>s.projects.length,n=>n?h("p",null,h("a",{href:"#projetos"},n===1?"Abrir seu projeto":"Ver seus projetos")):projectForm())}];
function home(){
  const box=live(s=>s.projects.length&&STEPS.every(x=>x.done(s)),ready=>[h("h1",null,ready?"Tudo pronto":"Configuração inicial"),h("p.soft",null,ready?"Escolha um projeto para continuar.":"Siga na ordem que preferir. Você pode fechar e continuar depois; só o último passo é necessário para começar.")]);
  return [box,h("ol.steps",null,STEPS.map((x,i)=>{const li=h("li",null,live(s=>x.done(s),d=>{queueMicrotask(()=>li.classList.toggle("done",d));return h("div.mark",{"aria-label":d?"Concluído":"Pendente"},d?"✓":i+1)}),h("div",null,h("h3",null,x.name),x.body()));return li}))]}
function driveForm(){return live(s=>[s.drive_connected,s.credentials.problem],([on,problem])=>{
  if(on)return h("p.soft",null,"Conectado, só com acesso aos arquivos que o app criou ou que você escolheu.");
  if(problem)return h("p.bad",null,"O cofre de credenciais deste computador não está disponível: ",problem);
  const own=check("Usar uma pasta nova criada pelo app, em vez da minha",{name:"own",onchange:e=>{link.hidden=e.target.checked;link.querySelector("input").required=!e.target.checked}}),link=field("Link da sua pasta no Drive",{name:"folder",type:"url",required:true,autocomplete:"off",placeholder:"https://drive.google.com/drive/folders/…"},"O link fica só neste computador.");
  return [h("p",null,"Guarda resultados e permite que workers na nuvem trabalhem com você. Se quiser, deixe para depois."),form(async(d,f)=>{
    let j;try{j=JSON.stringify(JSON.parse(await f.client.files[0].text()))}catch{throw Error("O arquivo escolhido não é um JSON.")}
    await act("drive-connect",{client:j,authorized:true,...(d.own?{}:{folder:d.folder.trim()})});say("O navegador vai abrir o login do Google. Marque a pasta no seletor e confirme.",20000)},
    field("Arquivo JSON do cliente OAuth",{type:"file",name:"client",accept:".json,application/json",required:true},"O arquivo é usado uma vez. Depois de conectar, você pode apagá-lo."),link,own,h("div",null,h("button",{type:"submit"},"Conectar"))),activity("drive-connect")]})}
function pilots(){return live(s=>[s.drive_connected,s.pilots,s.passed],([on,can,passed])=>{
  if(!on)return h("p.soft",null,"Pendente. Conecte o Google Drive primeiro.");
  if(!can)return h("p.soft",null,"Os testes precisam da pasta completa do programa.");
  const one=(name,title,text)=>h("div.zone",null,h("h3",null,title),h("p",null,passed[name]?"Aprovado em "+passed[name].split("-").reverse().join("/")+".":text),button(passed[name]?"Repetir":"Testar agora",()=>act(name,{authorized:true}),passed[name]?"quiet":""),activity(name));
  return [one("drive-pilot","Upload, retomada, integridade, download e cache","Envia 40 MB de dados aleatórios, confere tudo e põe a pasta do teste na lixeira do Drive."),one("shared-pilot","Fila compartilhada","Cria uma tarefa pequena e faz um segundo worker executá-la pelo Drive.")]})}
const slug=t=>t.normalize("NFD").replace(/[\u0300-\u036f]/g,"").toLowerCase().replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"").slice(0,60).replace(/-$/,"");
function modeChoice(value){return h("fieldset.modes",{"aria-label":"Onde as tarefas rodam"},Object.entries(MODES).map(([k,[n,t]])=>h("label",null,h("b",null,h("input",{type:"radio",name:"mode",value:k,checked:k===value,required:true}),n),t)))}
function projectForm(){return form(async d=>{const name=slug(d.title);if(!name)throw Error("Use letras ou números no nome.");
    await act("project-init",{name,title:d.title.trim(),authorized:d.ok==="yes"});if(d.mode!=="local")await act("project-mode",{project:name,mode:d.mode});location.hash="projeto/"+name},
  field("Nome do projeto",{name:"title",required:true,maxLength:150,autocomplete:"off"}),modeChoice("local"),check("Tenho direito de analisar os programas deste projeto.",{name:"ok",required:true}),h("div",null,h("button",{type:"submit"},"Criar projeto")))}

// ---- projects
function projects(){return [h("h1",null,"Projetos"),live(s=>[s.projects,s.workspace],([ps,where])=>[h("p.soft",null,"Ficam em ",where),ps.length?h("ul.list",null,ps.map(p=>h("li",null,p.problem?h("p.bad",null,p.name,": ",p.problem):h("a.item",{href:"#projeto/"+p.name},h("b",null,p.title),h("small",null,p.name))))):h("p",null,"Você ainda não tem projetos.")]),
  h("h2",null,"Novo projeto"),projectForm(),
  h("h2",null,"Trazer um projeto do Google Drive"),h("p.soft",null,"Recria aqui a lista de arquivos de um projeto feito em outro computador. O conteúdo vem quando for necessário."),
  form(d=>act("project-rebuild",{name:d.name,authorized:true,...(d.id?{id:d.id.trim()}:{})}),field("Nome da pasta neste computador",{name:"name",required:true,pattern:"[a-z0-9][a-z0-9\\-]*",maxLength:64,autocomplete:"off"},"Letras minúsculas, números e hífens."),field("Código do projeto",{name:"id",pattern:"\\s*[0-9a-f]{32}\\s*",autocomplete:"off"},"Só é necessário se houver mais de um projeto no Drive."),h("div",null,h("button.quiet",{type:"submit"},"Trazer"))),activity("project-rebuild")]}
function project(name){
  let data=null,online=null,opened=null,asked=0;const page=h("div",null,h("p",null,"Carregando…")),parts=[];
  const part=(pick,draw)=>{const p={e:h("div"),pick,draw,old:undefined};parts.push(p);return p.e},fill=()=>parts.forEach(p=>{const j=JSON.stringify(p.pick());if(j!==p.old){p.old=j;p.e.replaceChildren(...[p.draw(p.pick())].flat(9).filter(x=>x!=null&&x!==false))}});
  async function load(){if(!page.isConnected&&data)return;const first=!data;try{data=await api("/api/project?name="+encodeURIComponent(name))}catch(e){if(first)page.replaceChildren(h("h1",null,"Projeto não encontrado"),h("p",null,explain(e.message)));return}
    if(first)build();fill();if(data.settings.mode!=="local"&&data.drive_connected&&Date.now()-asked>60000)more();setTimeout(load,document.hidden?20000:3000)}
  async function more(){asked=Date.now();try{online=(await act("project-overview",{project:name})).shared}catch(e){online={problem:e.message}}fill()}
  function build(){page.replaceChildren(h("h1",null,data.title),h("p.soft",null,data.path),
    part(()=>[data.files,data.cache_bytes,data.results,data.settings,data.drive_connected],()=>[h("div.figures",null,h("div",null,h("b",null,MODES[data.settings.mode][0]),"modo"),h("div",null,h("b",null,data.items.length),"arquivos"),h("div",null,h("b",null,data.results),"resultados aqui"),h("div",null,h("b",null,size(data.cache_bytes)),"em cache, limite de "+size(data.settings.cache_bytes))),data.settings.mode!=="local"&&!data.drive_connected&&h("p.bad",null,data.settings.mode==="hybrid"?"O Google Drive não está conectado. Por enquanto, as tarefas ficam neste computador.":"O modo CLOUD só funciona com o Google Drive conectado.")]),
    h("h2",null,"Arquivos"),part(()=>data.items,files),h("details",null,h("summary",null,"Adicionar um arquivo"),addForm()),
    h("h2",null,"Nova tarefa"),part(()=>data.items.map(x=>[x.id,x.path]),jobForm),
    h("h2",null,"Tarefas"),part(()=>[data.jobs,online],jobsTable),part(()=>opened,x=>x&&detail(x)),
    h("h2",null,"Worker deste computador"),part(()=>data.settings.mode,m=>m==="cloud"?h("p",null,"No modo CLOUD, este computador não executa tarefas."):[h("p.soft",null,"Executa as tarefas da fila e guarda os resultados. Para com o Studio."),button("Iniciar worker",()=>act("work-here",{project:name,authorized:true}))]),activity("work-here",name),
    h("h2",null,"Modo e armazenamento"),part(()=>data.settings,settingsForm),activity("results-save",name))}
  const files=rows=>rows.length?h("div.scroll",null,h("table",null,h("thead",null,h("tr",null,["Arquivo","Tamanho","Acesso","Onde está"].map(x=>h("th",null,x)))),h("tbody",null,rows.map(f=>h("tr",null,h("td",null,f.path,h("br"),h("small",null,f.origin)),h("td",null,size(f.size)),h("td",null,f.sensitivity==="private"?"Privado":"Compartilhável"),h("td",null,[f.here&&"aqui",f.stored&&"armazenamento"].filter(Boolean).join(" e ")||"em falta")))))):h("p",null,"Nenhum arquivo ainda.");
  const addForm=()=>form(async(d,f)=>{const x=f.file.files[0],q=new URLSearchParams({project:name,file:x.name,origin:d.origin.trim(),private:d.shareable?"no":"yes",authorized:d.ok});await api("/api/upload?"+q,x,true);f.reset();say("Arquivo adicionado.");await load()},
    field("Arquivo",{type:"file",name:"file",required:true},"É copiado para o projeto e nunca é executado."),field("De onde veio",{name:"origin",required:true,maxLength:300,placeholder:"Meu programa, versão 1.2"}),check("Pode ser lido por workers na nuvem.",{name:"shareable"}),check("Tenho direito de analisar este arquivo.",{name:"ok",required:true}),h("div",null,h("button",{type:"submit"},"Adicionar")));
  const jobForm=rows=>rows.length?form(async(d,f)=>{const ids=[...f.querySelectorAll("[name=id]:checked")].map(x=>x.value);const r=await act("job-start",{project:name,type:d.type,ids,authorized:true});say(r.queue==="shared"?"Tarefa enviada para a fila compartilhada.":r.status==="unchanged"?"Esta tarefa já existe.":"Tarefa na fila deste computador."+(r.reason?" Arquivos privados ou sem Drive ficam aqui.":""));asked=0;await load()},
    h("label",null,"O que fazer",h("select",{name:"type"},Object.entries(TYPES).map(([k,v])=>h("option",{value:k},v)))),h("div",{role:"group","aria-label":"Arquivos"},data.items.map((x,i)=>check(x.path.replace(/^inputs\//,""),{name:"id",value:x.id,checked:data.items.length===1}))),h("div",null,h("button",{type:"submit"},"Criar tarefa"))):h("p.soft",null,"Adicione um arquivo primeiro.");
  const jobsTable=()=>{const rows=[...data.jobs.map(j=>({...j,shared:false})),...((online&&online.jobs)||[]).map(j=>({...j,shared:true}))];return [online&&online.problem&&h("p.bad",null,"A fila compartilhada não respondeu: ",online.problem),rows.length?h("div.scroll",null,h("table",null,h("thead",null,h("tr",null,["Tarefa","Fila","Estado",""].map(x=>h("th",null,x)))),h("tbody",null,rows.map(j=>h("tr",null,h("td",null,TYPES[j.type]||"Tarefa",h("br"),h("small",null,j.job_id)),h("td",null,j.shared?"Compartilhada":"Deste computador"),h("td",null,mood(j.state),j.progress&&j.state==="running"&&h("small",null," ",j.progress.done," de ",j.progress.total),j.error&&[h("br"),h("small",null,explain(j.error))]),h("td",null,h("div.row",null,
      ["queued","running"].includes(j.state)&&button("Cancelar",async()=>{await act("job-cancel",{project:name,job:j.job_id,shared:j.shared});asked=0;await load()},"text"),["failed","cancelled"].includes(j.state)&&button("Repetir",async()=>{await act("job-retry",{project:name,job:j.job_id,shared:j.shared});asked=0;await load()},"text"),j.state==="done"&&j.shared&&button("Trazer resultado",()=>act("job-fetch",{project:name,job:j.job_id}),"text"),!j.shared&&button("Detalhes",async()=>{opened=await act("job-show",{project:name,job:j.job_id});fill()},"text")))))))):h("p",null,"Nenhuma tarefa ainda."),data.settings.mode!=="local"&&data.drive_connected&&button("Atualizar do Drive",more,"quiet"),
      online&&online.workers&&online.workers.length>0&&h("p.soft",null,"Workers vistos: ",online.workers.map(w=>`${w.location==="cloud"?"nuvem":"local"} (${w.os}, ${w.on?"ativo":"inativo"})`).join(", "))]};
  function detail(j){const view=h("div.preview");const show=async f=>{const b=await api("/api/file?"+new URLSearchParams({project:name,job:j.job_id,path:f.path}));if(/\.(png|jpe?g|webp)$/i.test(f.path)){const u=URL.createObjectURL(new Blob([b],{type:"image/"+(f.path.split(".").pop().toLowerCase().replace("jpg","jpeg"))}));view.replaceChildren(h("img",{src:u,alt:f.path,onload:()=>URL.revokeObjectURL(u)}))}else view.replaceChildren(h("pre",null,(await b.text()).slice(0,200000)))};
    return h("div.zone",null,h("div.row",null,h("h3",null,TYPES[j.spec.type]||j.spec.type),mood(j.state),button("Fechar",async()=>{opened=null;fill()},"text")),j.error&&h("p.bad",null,explain(j.error)),j.result_problem&&[h("p",null,"Parte do resultado não está neste computador."),button("Recuperar arquivos",()=>act("results-restore",{project:name,job:j.job_id,authorized:true}),"quiet"),activity("results-restore",name)],
      j.result&&h("ul.list",null,j.result.files.slice(0,200).map(f=>h("li",null,h("div.row",null,h("span",null,f.path),h("small",null,size(f.size)),f.size<=4194304&&button("Ver",()=>show(f),"text"))))),view,j.log_end&&h("details",null,h("summary",null,"Registro"),h("pre",null,j.log_end)))}
  const settingsForm=s=>[form(async d=>{await act("project-mode",{project:name,mode:d.mode,store:d.store||d.mode!=="local"?"gdrive:":"none",cache_gb:Number(d.cache),share_private:d.share==="yes"});say("Configuração salva.");asked=0;await load()},modeChoice(s.mode),check("Guardar resultados no Google Drive e manter aqui só o que couber no limite.",{name:"store",checked:s.store==="gdrive:"}),field("Limite do cache neste computador, em GB",{name:"cache",type:"number",min:0,max:4000,required:true,value:Math.round(s.cache_bytes/1e9)},"Remove só cópias já conferidas no Drive. Seus arquivos originais nunca são removidos."),check("Permitir que workers na nuvem leiam arquivos privados.",{name:"share",checked:s.share_private}),h("div",null,h("button",{type:"submit"},"Salvar"))),
    s.store&&h("div.row",null,button(s.mode==="local"?"Guardar resultados agora":"Trazer e guardar resultados agora",()=>act("results-save",{project:name,fetch:s.mode!=="local",authorized:true}),"quiet"))];
  load();return [page]}

// ---- other areas
function drivePage(){let info=null;const box=h("div");return [h("h1",null,"Google Drive"),driveForm(),live(s=>s.drive_connected,on=>on&&h("div.row",null,button("Ver espaço e pastas",async()=>{info=await act("drive-status");box.replaceChildren(h("div.figures",null,h("div",null,h("b",null,info.folder),"pasta escolhida"),h("div",null,h("b",null,size(info.used_bytes)),info.limit_bytes?"usados de "+size(info.limit_bytes):"usados")),h("p",null,info.project_folders.length?"Projetos: "+info.project_folders.join(", "):"Nenhum projeto guardado ainda."))},"quiet"),button("Desconectar",async()=>{if(!confirm("Encerrar o acesso ao Google Drive? Os arquivos no Drive ficam."))return;const r=await act("drive-disconnect");box.replaceChildren();say(r.permission_ended?"Acesso encerrado.":r.note)},"text"))),box,h("h2",null,"Teste real"),pilots()]}
function keys(){return [h("h1",null,"Chaves"),h("p.soft",null,"Ficam no cofre do sistema e nunca são mostradas. Use só chaves gratuitas; o Studio não ativa cobranças."),live(s=>s.credentials,c=>c.problem?h("p.bad",null,"O cofre não está disponível: ",c.problem):Object.entries(KEYS).map(([k,n])=>{const has=JSON.stringify(c).includes(`"${k}"`)&&saved(c,k);return h("div.zone",null,h("h3",null,n),h("p",null,has?"Salva.":"Não definida."),has?h("div.row",null,button("Conferir",async()=>say(n+": "+({ok:"aceita",accepted:"aceita",refused:"recusada"}[(await act("credential-check",{name:k})).status]||"sem resposta clara")),"quiet"),button("Apagar",async()=>{if(confirm("Apagar esta chave deste computador?"))await act("credential-delete",{name:k})},"text")):form(async(d,f)=>{await act("credential-set",{name:k,value:d.value.trim()});f.reset();say("Chave salva.")},field("Chave",{type:"password",name:"value",required:true,autocomplete:"off",minLength:8}),h("div",null,h("button",{type:"submit"},"Salvar"))))}))]}
const saved=(c,k)=>{const r=(c.credentials||[]).find(x=>x.name===k);return !!(r&&r.set)};
function computer(){return [h("h1",null,"Computador"),live(s=>({...s.computer,disk_free_bytes:Math.round(s.computer.disk_free_bytes/1e9)*1e9}),c=>[h("div.figures",null,h("div",null,h("b",null,c.cpus),"núcleos lógicos"),h("div",null,h("b",null,c.ram_bytes?size(c.ram_bytes):"?"),"memória"),h("div",null,h("b",null,size(c.disk_free_bytes)),"livres no disco")),h("h2",null,"Placa de vídeo"),c.gpus.length?c.gpus.map(g=>h("p",null,h("b",null,g.name),g.vram_bytes?", "+size(g.vram_bytes):"",", driver ",g.driver)):h("p",null,"Nenhuma placa NVIDIA encontrada."),h("p.soft",null,"Aparecer aqui não prova que os programas conseguem usá-la. O teste faz um cálculo real com o PyTorch, se ele estiver instalado."),h("h2",null,"Ferramentas encontradas"),h("p",null,[...c.tools,...c.packages].join(", ")||"Nenhuma.")]),button("Testar a GPU",()=>act("probe-gpu"),"quiet"),activity("probe-gpu"),h("h2",null,"Encerrar o Studio"),h("p.soft",null,"Workers iniciados aqui param e devolvem a tarefa à fila."),button("Encerrar",async()=>{if(running().length&&!confirm("Há atividades em andamento. Parar tudo e encerrar?"))return;await api("/api/quit",{stop:true});key=null;sessionStorage.removeItem("rf-key");main.replaceChildren(h("h1",null,"Studio encerrado"),h("p",null,"Você pode fechar esta janela."))},"quiet")]}
function tasks(id){if(!id)return [h("h1",null,"Atividade"),live(s=>s.tasks.map(({last,...t})=>t),ts=>ts.length?h("ul.list",null,[...ts].reverse().map(t=>h("li",null,h("a.item",{href:"#atividade/"+t.id},h("span",null,h("b",null,TASKS[t.name]||t.name),t.project?h("small",null," ",t.project):null),h("span",null,mood(t.state),h("small",null," ",clock(t.started))))))):h("p",null,"Nada foi iniciado desde que o Studio abriu."))];
  const log=h("pre",{tabIndex:0}),title=h("h1",null,"Atividade"),info=h("p");const load=async()=>{let t;try{t=await api("/api/task?id="+encodeURIComponent(id))}catch(e){info.textContent=e.message;return}title.textContent=TASKS[t.name]||t.name;info.replaceChildren(mood(t.state));log.textContent=t.log.join("\n")||"Sem mensagens ainda.";if(log.isConnected&&t.state==="running"||t.state==="stopping")setTimeout(load,1500)};setTimeout(load);
  return [title,info,log,h("div.row",null,button("Copiar",async()=>{await navigator.clipboard.writeText(log.textContent);say("Copiado.")},"quiet"),h("a",{href:"#atividade"},"Todas as atividades"))]}

// ---- navigation
const AREAS=[["inicio","Início",home],["projetos","Projetos",projects],["drive","Google Drive",drivePage],["chaves","Chaves",keys],["computador","Computador",computer],["atividade","Atividade",tasks]];
function go(){if(!key||!state)return;const [area,arg]=location.hash.slice(1).split("/");lives=[];const a=AREAS.find(x=>x[0]===area)||AREAS[0],page=area==="projeto"?project(arg):a[2](arg);lives.forEach(l=>l.fresh=true);main.replaceChildren(...page.flat(9).filter(Boolean));
  $("#nav").replaceChildren(...AREAS.map(x=>h("a",{href:"#"+x[0],"aria-current":x===(area==="projeto"?AREAS[1]:a)?"page":null},x[1])));document.title=(area==="projeto"?"Projeto":a[1])+" · ReverseForge Studio";main.scrollTop=0;now()}
const locked=()=>{sessionStorage.removeItem("rf-key");main.replaceChildren(h("h1",null,"Abra pelo atalho"),h("p",null,"Por segurança, esta página só funciona na janela que o ReverseForge Studio abriu."))};
addEventListener("hashchange",go);document.addEventListener("visibilitychange",()=>{if(!document.hidden&&key)refresh()});
(async()=>{const start=location.hash.slice(1);
  if(start.length>30&&!start.includes("/")){history.replaceState(null,"","/");try{key=(await api("/api/session",{launch:start})).key;sessionStorage.setItem("rf-key",key)}catch{return locked()}}
  if(!key)return locked();
  await refresh();if(state)go()})();
}
