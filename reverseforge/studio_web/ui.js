// Small building blocks: elements, live regions, charts, dialogs. Text from the engine is always set as text.
const SVG="http://www.w3.org/2000/svg";
export const $=s=>document.querySelector(s);
const set=(e,props)=>{for(const [k,v] of Object.entries(props||{})){if(v==null||v===false)continue;if(k.startsWith("on"))e.addEventListener(k.slice(2),v);else if(k==="vars")for(const [n,x] of Object.entries(v))e.style.setProperty("--"+n,x);else if(!(e instanceof SVGElement)&&k in e&&k!=="list")e[k]=v;else e.setAttribute(k,v===true?"":v)}return e};
const kids=(e,list)=>{e.append(...list.flat(9).filter(x=>x!=null&&x!==false&&x!=="").map(x=>x instanceof Node?x:String(x)));return e};
export const h=(tag,props,...c)=>{const [n,...cls]=tag.split("."),e=document.createElement(n);if(cls.length)e.className=cls.join(" ");return kids(set(e,props),c)};
export const s=(tag,props,...c)=>kids(set(document.createElementNS(SVG,tag),props),c);
export const icon=name=>s("svg",{class:"icon","aria-hidden":"true"},s("use",{href:"/icons.svg#"+name}));
export const put=(e,...c)=>{e.replaceChildren();return kids(e,c)};

// ---- state of the whole program, and regions that follow it
export const store={state:null,hardware:null,offline:false};
let lives=[],turn=0;
export function live(pick,draw,tag="div",props){const e=h(tag,props),l={e,pick,draw,old:undefined,fresh:true};lives.push(l);one(l);return e}
function one(l){let d;try{d=l.pick()}catch(e){console.error(e);return}const j=JSON.stringify(d)??"";if(j===l.old)return;l.old=j;const focus=l.e.contains(document.activeElement)&&document.activeElement.dataset.key;put(l.e,l.draw(d));if(focus)[...l.e.querySelectorAll("[data-key]")].find(x=>x.dataset.key===focus)?.focus()}
export function paint(){lives=lives.filter(l=>l.e.isConnected||l.fresh);for(const l of [...lives]){if(l.e.isConnected)l.fresh=false;one(l)}}
export const newPage=()=>{lives=lives.filter(l=>!l.fresh&&l.e.isConnected&&!$("#main").contains(l.e));return ++turn};
// Repeat a question while this page is open; slower while the window is hidden.
export function poll(f,ms){const t=turn;let timer;const go=async()=>{clearTimeout(timer);try{await f()}catch(e){if(t===turn&&!store.offline)console.warn(e.message)}if(t===turn){paint();if(ms)timer=setTimeout(go,document.hidden?Math.max(ms,20000):ms)}};go();return go}

// ---- connection to the engine
let key=sessionStorage.getItem("rf-key");
export const access={get key(){return key},set key(v){key=v;v?sessionStorage.setItem("rf-key",v):sessionStorage.removeItem("rf-key")},lost:()=>{}};
export async function api(path,body,raw){
  const r=await fetch(path,{method:body===undefined?"GET":"POST",headers:{"X-RF-Key":key||""},body:body===undefined||raw?body:JSON.stringify(body)});
  if(r.ok&&/^\/api\/(file|picture)/.test(path))return r.blob();
  const d=await r.json();if(r.status===403){access.key=null;access.lost()}
  if(!r.ok)throw Error(d.error||"Erro "+r.status);return d}
export const act=(name,args={})=>api("/api/do/"+name,args);

// ---- messages
const WORDS=[["No sign-in arrived in time","O login não chegou a tempo. Tente de novo."],["was not enough to work in it","O Google não deixou gravar na pasta escolhida. Repita usando uma pasta própria do app."],["Select exactly the folder","Marque exatamente a pasta indicada no seletor do Google."],["type Desktop app","O arquivo não é de um cliente OAuth do tipo Desktop app."],["API is not enabled","Ative a Google Drive API no projeto do cliente OAuth."],["not enough free disk","Falta espaço livre no disco."],["These artifacts are private","Estes arquivos são privados. Permita que workers na nuvem os leiam ou mude o modo."],["needs a connected Google Drive","O modo CLOUD precisa do Google Drive conectado."],["already running","Isso já está em andamento."],["already has a file","O projeto já tem um arquivo com esse nome."],["File exists","Já existe um projeto com esse nome."],["already exists","Já existe um projeto com esse nome."],["needs your confirmation","Confirme a autorização para continuar."],["Failed to fetch","O Studio não responde. Abra-o de novo pelo atalho."],["Export folder failed","Falha ao exportar."],["stale revision","Outra pessoa mudou esta lista. Ela foi atualizada; tente de novo."],["Use image files","Escolha só imagens para ampliar."],["exceeds 4096","A ampliação 2× aceita imagens de até 2048 pixels de lado."]];
export const explain=m=>{m=String(m||"").replace(/^Error: /,"");const w=WORDS.find(([a])=>m.includes(a));return w?w[1]:m};
export function say(text,bad){const t=h("div.toast"+(bad?".bad":""),null,icon(bad?"circle-alert":"circle-check"),h("span",null,text));$("#toasts").append(t);setTimeout(()=>{t.classList.add("out");setTimeout(()=>t.remove(),250)},bad?9000:5000)}
export let refresh=async()=>{};export const onRefresh=f=>refresh=f;
export async function guard(b,f){if(b){b.disabled=true;b.classList.add("wait")}try{return await f()}catch(e){say(explain(e.message),true)}finally{if(b){b.disabled=false;b.classList.remove("wait")}await refresh()}}
export const button=(text,f,cls="",ic)=>h("button"+(cls&&"."+cls),{type:"button","data-key":text,onclick:e=>guard(e.currentTarget,f)},ic&&icon(ic),text);
export const iconButton=(ic,label,f,props)=>h("button.square",{type:"button",title:label,"aria-label":label,onclick:f,...props},icon(ic));
export const go=(text,to,ic="arrow-right")=>h("a.go",{href:"#"+to},text,icon(ic));
export const form=(f,...c)=>h("form",{onsubmit:e=>{e.preventDefault();guard(e.target.querySelector("[type=submit]"),()=>f(Object.fromEntries(new FormData(e.target)),e.target))}},c);
export const submit=(text,ic)=>h("button.primary",{type:"submit"},ic&&icon(ic),text);
export const field=(text,props,hint)=>h("label.field",null,h("span",null,text),props instanceof Node?props:h("input",{autocomplete:"off",...props}),hint&&h("small",null,hint));
export const select=(props,options,value)=>h("select",props,options.map(([v,t,off])=>h("option",{value:v,selected:v===value,disabled:off},t)));
export const check=(text,props)=>h("label.check",null,h("input",{type:"checkbox",value:"yes",...props}),h("span",null,text));

// ---- numbers and words
export const size=n=>n==null?"—":n>=1e12?(n/1e12).toLocaleString("pt-BR",{maximumFractionDigits:1})+" TB":n>=1e9?(n/1e9).toLocaleString("pt-BR",{maximumFractionDigits:1})+" GB":n>=1e6?(n/1e6).toLocaleString("pt-BR",{maximumFractionDigits:n<1e7?1:0})+" MB":n>=1e3?Math.round(n/1e3).toLocaleString("pt-BR")+" KB":n+" bytes";
export const gib=n=>n==null?"—":(n/2**30).toLocaleString("pt-BR",{maximumFractionDigits:1});
export const many=(n,a,b)=>`${n.toLocaleString("pt-BR")} ${n===1?a:b}`;
export const ago=t=>{const x=Date.now()/1000-t;return x<60?"agora":x<3600?`há ${Math.round(x/60)} min`:x<86400?`há ${Math.round(x/3600)} h`:`há ${many(Math.round(x/86400),"dia","dias")}`};
export const when=t=>new Date(typeof t==="number"?t*1000:t).toLocaleString("pt-BR",{day:"2-digit",month:"2-digit",hour:"2-digit",minute:"2-digit"});

// ---- parts of a page
export const heading=(title,text,...actions)=>h("div.heading",null,h("div",null,h("h1",null,title),text&&h("p",null,text)),actions.length>0&&h("div.row",null,actions));
export const card=(title,side,...c)=>h("section.card",null,h("div.card-head",null,h("h2",null,title),side),h("div.card-body",null,c));
export const tag=(text,tone,ic)=>h("span.tag"+(tone?"."+tone:""),null,ic?icon(ic):h("i.dot"),text);
export const stat=(title,ic,value,unit,note,tone)=>h("div.card.stat",null,h("div.stat-title",null,title,icon(ic)),h("strong"+(tone?"."+tone:""),null,value,unit&&h("small",null," ",unit)),h("div.note",null,note));
export const bar=(ratio,tone,label,moving)=>h("div.progress"+(tone?"."+tone:"")+(moving?".moving":""),{role:"progressbar","aria-label":label,"aria-valuemin":0,"aria-valuemax":100,"aria-valuenow":ratio==null?null:Math.round(ratio*100)},h("i",{vars:{at:(ratio==null?0:Math.max(0,Math.min(1,ratio))*100)+"%"}}));
export const meter=(label,text,ratio,tone)=>h("div.metric",null,h("div.pair",null,h("span",null,label),h("b",null,text)),ratio==null?null:bar(ratio,tone,label));
export const empty=(ic,title,text,...actions)=>h("div.empty",null,h("div.badge",null,icon(ic)),h("h3",null,title),h("p",null,text),actions.length>0&&h("div.row",null,actions));
export const note=(text,tone,ic)=>h("div.notice"+(tone?"."+tone:""),null,icon(ic||(tone==="bad"?"circle-alert":tone==="warn"?"triangle-alert":"info")),h("div",null,text));

// ---- one measured series over the last minutes, with a crosshair
export function chart({label,max,text,points,slots=90,seconds=2}){
  const W=600,H=140,box=h("div.chart",{tabIndex:0,role:"img"}),line=s("path",{class:"line"}),area=s("path",{class:"area"}),cross=s("line",{class:"cross",y1:0,y2:H,visibility:"hidden"}),tip=h("div.tip",{hidden:true}),dot=h("i.point",{hidden:true});
  box.append(s("svg",{viewBox:`0 0 ${W} ${H}`,preserveAspectRatio:"none","aria-hidden":"true"},[.25,.5,.75].map(y=>s("line",{class:"grid",x1:0,x2:W,y1:H*y,y2:H*y})),area,line,cross),h("span.axis.top",null,text(max())),h("span.axis.low",null,`últimos ${Math.round(slots*seconds/60)} min`),dot,tip);
  let p=[],at=null;const x=i=>W-(p.length-1-i)*W/(slots-1),y=v=>H-4-Math.min(1,v/max())*(H-8);
  const show=()=>{const on=at!=null&&p[at];tip.hidden=dot.hidden=!on;cross.setAttribute("visibility",on?"visible":"hidden");if(!on)return;const px=x(at)/W*100;cross.setAttribute("x1",x(at));cross.setAttribute("x2",x(at));dot.style.left=tip.style.left=px+"%";dot.style.top=y(p[at].v)/H*100+"%";tip.classList.toggle("flip",px>70);put(tip,h("b",null,text(p[at].v)),h("span",null,new Date(p[at].at*1000).toLocaleTimeString("pt-BR")))};
  box.onpointermove=e=>{const r=box.getBoundingClientRect(),i=Math.round(p.length-1-(1-(e.clientX-r.left)/r.width)*(slots-1));at=p.length?Math.max(0,Math.min(p.length-1,i)):null;show()};box.onpointerleave=box.onblur=()=>{at=null;show()};
  box.onkeydown=e=>{const d={ArrowLeft:-1,ArrowRight:1}[e.key];if(d&&p.length){e.preventDefault();at=Math.max(0,Math.min(p.length-1,(at??p.length)+d));show()}};
  const draw=()=>{p=points().filter(q=>q.v!=null).slice(-slots);const d=p.map((q,i)=>`${i?"L":"M"}${x(i).toFixed(1)} ${y(q.v).toFixed(1)}`).join("");line.setAttribute("d",d);area.setAttribute("d",p.length>1?`${d}L${W} ${H}L${x(0).toFixed(1)} ${H}Z`:"");box.setAttribute("aria-label",p.length?`${label}: ${text(p.at(-1).v)} agora`:`${label}: sem medida`);box.querySelector(".top").textContent=text(max());show()};
  box.append(live(()=>store.hardware?.now.at,()=>{queueMicrotask(draw);return null},"span"));return box}
// Shares of a whole, with names and numbers beside the colors.
export function shares(rows){const all=rows.reduce((a,r)=>a+r.n,0);return h("div",null,h("div.shares",{"aria-hidden":"true"},rows.filter(r=>r.n).map(r=>h("i."+r.tone,{title:`${r.name}: ${r.n}`,vars:{part:r.n/all}}))),h("div.legend",null,rows.map(r=>h("span",null,h("i."+r.tone),r.name,h("b",null,r.n.toLocaleString("pt-BR"))))))}

// ---- dialogs
export function dialog(cls,title,...c){const d=h("dialog"+(cls&&"."+cls),{"aria-label":title,onclick:e=>{if(e.target===d)close()}});const close=()=>{d.classList.add("out");setTimeout(()=>{d.close();d.remove()},matchMedia("(prefers-reduced-motion:reduce)").matches?0:160)};d.oncancel=e=>{e.preventDefault();close()};
  kids(d,[h("div.dialog-head",null,h("h2",null,title),iconButton("x","Fechar",close)),h("div.dialog-body",null,c)]);document.body.append(d);d.showModal();return close}
export const ask=(title,text,yes,danger)=>new Promise(done=>{const close=dialog("small",title,h("p",null,text),h("div.row.end",null,h("button",{type:"button",onclick:()=>{done(false);close()}},"Cancelar"),h("button."+(danger?"danger":"primary"),{type:"button",onclick:()=>{done(true);close()}},yes)))});
