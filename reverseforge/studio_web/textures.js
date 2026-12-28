// Comparison of two pictures: divider or side by side, with the same zoom and position on both.
import {h,put,icon,iconButton,api,say,explain,size,many} from "/ui.js";
const cache=new Map();
export async function picture(path){if(!cache.has(path)){if(cache.size>40){const [k,v]=cache.entries().next().value;cache.delete(k);v.then(b=>b.close(),()=>{})}cache.set(path,api(path).then(b=>createImageBitmap(b)));cache.get(path).catch(()=>cache.delete(path))}return cache.get(path)}
export const beforeURL=(project,id)=>"/api/picture?"+new URLSearchParams({project,id}),afterURL=(project,job,path)=>"/api/file?"+new URLSearchParams({project,job,path});
export function thumb(path,label){const c=h("canvas",{width:112,height:112,role:"img","aria-label":label});picture(path).then(b=>{const g=c.getContext("2d"),k=Math.max(112/b.width,112/b.height);g.imageSmoothingQuality="high";g.drawImage(b,(112-b.width*k)/2,(112-b.height*k)/2,b.width*k,b.height*k)},()=>{});return c}
// Only the transparency, as gray.
function alpha(b){const c=new OffscreenCanvas(b.width,b.height),g=c.getContext("2d",{willReadFrequently:true});g.drawImage(b,0,0);const d=g.getImageData(0,0,b.width,b.height),p=d.data;for(let i=0;i<p.length;i+=4){p[i]=p[i+1]=p[i+2]=p[i+3];p[i+3]=255}g.putImageData(d,0,0);return c}
export function viewer(){
  let a=null,b=null,names=["Original","Resultado"],split=.5,mode="split",zoom=1,cx=.5,cy=.5,smooth=true,back="checker",masks={},fit=true;
  const canvas=h("canvas",{tabIndex:0,role:"img","aria-label":"Comparação de texturas"}),range=h("input.split",{type:"range",min:0,max:1000,value:500,"aria-label":"Divisor da comparação",oninput:()=>{split=range.value/1000;draw()}}),left=h("span.label.left"),right=h("span.label.right"),read=h("span.zoom"),stage=h("div.stage",null,canvas,left,right),info=h("div.compare-info");
  const ratio=()=>devicePixelRatio||1,panes=()=>mode==="side"?2:1,W=()=>canvas.width/panes(),H=()=>canvas.height;
  const toFit=()=>b?Math.min(W()/b.width,H()/b.height):1;
  const clamp=()=>{const rx=W()/(b.width*zoom)/2,ry=H()/(b.height*zoom)/2;cx=rx>=.5?.5:Math.min(1-rx,Math.max(rx,cx));cy=ry>=.5?.5:Math.min(1-ry,Math.max(ry,cy))};
  function draw(){
    const g=canvas.getContext("2d");g.setTransform(1,0,0,1,0,0);g.fillStyle="#090c12";g.fillRect(0,0,canvas.width,canvas.height);if(!b)return;
    if(fit)zoom=toFit();clamp();const w=b.width*zoom,k=b.height*zoom,x=W()/2-cx*w,y=H()/2-cy*k;
    const one=(im,from,to,ox)=>{g.save();g.beginPath();g.rect(from,0,to-from,H());g.clip();const X=ox+x;g.beginPath();g.rect(X,y,w,k);g.clip();
      if(back==="alpha")im=masks[im===a?"a":"b"]??=alpha(im);else if(back==="checker"){const q=12*ratio();g.fillStyle="#2b3140";g.fillRect(X,y,w,k);g.fillStyle="#1c212d";for(let j=Math.floor(Math.max(0,y)/q);j*q<Math.min(H(),y+k);j++)for(let i=Math.floor(Math.max(from,X)/q);i*q<Math.min(to,X+w);i++)if((i+j)%2)g.fillRect(i*q,j*q,q,q)}else{g.fillStyle=back;g.fillRect(X,y,w,k)}
      g.imageSmoothingEnabled=smooth&&im.width*0+zoom*b.width/im.width!==1;g.imageSmoothingQuality="high";g.drawImage(im,X,y,w,k);g.restore()};
    if(mode==="side"){one(a,0,W(),0);one(b,W(),2*W(),W());g.fillStyle="#263143";g.fillRect(W()-ratio(),0,2*ratio(),H())}
    else{const m=mode==="a"?W():mode==="b"?0:split*W();one(a,0,m,0);one(b,m,W(),0);if(mode==="split"){const d=ratio(),hy=H()/2;g.shadowColor="#000";g.shadowBlur=12*d;g.fillStyle="#fff";g.fillRect(m-d,0,2*d,H());g.fillStyle="#f5f1ff";g.beginPath();g.arc(m,hy,18*d,0,7);g.fill();g.shadowBlur=0;g.strokeStyle="#151323";g.lineWidth=2*d;g.lineCap=g.lineJoin="round";g.beginPath();for(const q of [-1,1]){g.moveTo(m+q*4*d,hy-5*d);g.lineTo(m+q*9*d,hy);g.lineTo(m+q*4*d,hy+5*d)}g.stroke()}}
    left.hidden=mode==="b";right.hidden=mode==="a";read.textContent=Math.round(zoom*100)+"%"}
  const at=(z,px,py)=>{if(!b)return;z=Math.min(32,Math.max(toFit()/2,z));px??=W()/2;py??=H()/2;const u=cx+(px-W()/2)/(b.width*zoom),v=cy+(py-H()/2)/(b.height*zoom);fit=false;zoom=z;cx=u-(px-W()/2)/(b.width*z);cy=v-(py-H()/2)/(b.height*z);draw()};
  const pos=e=>{const r=canvas.getBoundingClientRect();return [((e.clientX-r.left)*ratio())%W(),(e.clientY-r.top)*ratio()]};
  let drag=null;canvas.onpointerdown=e=>{if(!b)return;canvas.setPointerCapture(e.pointerId);const [x]=pos(e);drag={div:mode==="split"&&(Math.abs(x-split*W())<28*ratio()||fit&&e.button===0),x:e.clientX,y:e.clientY};if(drag.div)move(e);else canvas.classList.add("grab")};
  const move=e=>{if(!drag){canvas.classList.toggle("over",mode==="split"&&Math.abs(pos(e)[0]-split*W())<28*ratio());return}if(drag.div){const r=canvas.getBoundingClientRect();split=Math.min(1,Math.max(0,(e.clientX-r.left)/r.width));range.value=split*1000}else{fit=false;cx-=(e.clientX-drag.x)*ratio()/(b.width*zoom);cy-=(e.clientY-drag.y)*ratio()/(b.height*zoom);drag.x=e.clientX;drag.y=e.clientY}draw()};
  canvas.onpointermove=move;canvas.onpointerup=canvas.onpointercancel=()=>{drag=null;canvas.classList.remove("grab")};
  canvas.addEventListener("wheel",e=>{if(!b)return;e.preventDefault();at(zoom*2**(-e.deltaY/400),...pos(e))},{passive:false});
  canvas.ondblclick=e=>{if(fit)at(1,...pos(e));else{fit=true;draw()}};
  canvas.onkeydown=e=>{const step=.06,f={"+":()=>at(zoom*1.25),"=":()=>at(zoom*1.25),"-":()=>at(zoom/1.25),"0":()=>{fit=true;draw()},"1":()=>at(1),ArrowLeft:()=>{cx-=step/zoom;draw()},ArrowRight:()=>{cx+=step/zoom;draw()},ArrowUp:()=>{cy-=step/zoom;draw()},ArrowDown:()=>{cy+=step/zoom;draw()}}[e.key];if(f&&b){e.preventDefault();f()}};
  const seg=(label,rows,now,f)=>{const box=h("div.segments",{role:"group","aria-label":label});const paint=v=>put(box,rows.map(([k,t])=>h("button"+(k===v?".on":""),{type:"button","aria-pressed":String(k===v),onclick:()=>{f(k);paint(k)}},t)));paint(now);return box};
  const tools=h("div.tools",null,seg("Forma de comparar",[["split","Divisor"],["side","Lado a lado"],["a","Original"],["b","Resultado"]],mode,k=>{mode=k;range.disabled=k!=="split";draw()}),
    h("div.row.tight",null,iconButton("zoom-out","Diminuir",()=>at(zoom/1.5)),read,iconButton("zoom-in","Aumentar",()=>at(zoom*1.5)),h("button.square",{type:"button",title:"Um pixel da imagem em um pixel da tela",onclick:()=>at(1)},"1:1"),iconButton("maximize","Ajustar à área",()=>{fit=true;draw()}),iconButton("monitor","Tela cheia",()=>stage.requestFullscreen?.().catch(()=>{}))),
    seg("Fundo",[["checker","Transparência"],["#000","Preto"],["#fff","Branco"],["alpha","Só alfa"]],back,k=>{back=k;draw()}),
    h("label.check",null,h("input",{type:"checkbox",checked:true,onchange:e=>{smooth=e.target.checked;draw()}}),h("span",null,"Suavizar")));
  new ResizeObserver(()=>{const r=stage.getBoundingClientRect(),q=ratio();canvas.width=Math.max(1,Math.round(r.width*q));canvas.height=Math.max(1,Math.round(r.height*q));draw()}).observe(stage);
  const show=async(first,second,labels,bytes)=>{stage.classList.add("busy");try{const [x,y]=await Promise.all([first,second]);a=x;b=y;masks={};fit=true;cx=cy=.5;names=labels||names;put(left,names[0]);put(right,names[1]);
      const same=Math.abs(a.width/a.height-b.width/b.height)<.01;put(info,h("span",null,`${names[0]}: ${a.width} × ${a.height}`,bytes&&`, ${size(bytes[0])}`),icon("arrow-right"),h("span",null,`${names[1]}: ${b.width} × ${b.height}`,bytes&&`, ${size(bytes[1])}`),!same&&h("span.warn",null,"As proporções são diferentes."));draw()}catch(e){say(explain(e.message),true)}finally{stage.classList.remove("busy")}};
  return {element:h("div.viewer",null,tools,stage,range,info),show}}
