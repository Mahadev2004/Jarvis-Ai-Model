import {atlas,model,backdrop,metric,labs} from './universe.js';
import {camera} from './hands.js';
const el=id=>document.getElementById(id),sky=el('sky'),ctx=sky.getContext('2d'),bg=document.createElement('canvas');
const v={selected:-1},limit=(x,a,b)=>Math.max(a,Math.min(x,b));
let w,h,dpr,time=0,last=0,paused=false,inside=false,nodes=[],n,dirty=true;
function center(){
 Object.assign(v,{yaw:inside?.2:0,pitch:inside?(v.selected===2?.32:.44):.18,dx:0,dy:0,scale:1});
 dirty=true
}
function resize(){
 w=innerWidth;h=innerHeight;dpr=Math.min(1.5,devicePixelRatio,1800/w);
 sky.width=bg.width=w*dpr;sky.height=bg.height=h*dpr;
 const b=bg.getContext('2d');b.scale(dpr,dpr);backdrop(b,w,h);ctx.setTransform(dpr,0,0,dpr,0,0);center()
}
function select(id,enter=false){
 window.speechSynthesis?.cancel();
 const leaving=inside;
 v.selected=id;inside=enter&&id>=0;dirty=true;
 if(inside||leaving||id===-1){time=0;center()}
 const lab=labs[id],show=!!lab;
 el('atlas').classList.toggle('inside',inside);
 el('tray').hidden=!show;el('go').hidden=inside;
 for(const key of ['parameter','variable','amount'])el(key).hidden=!inside;
 el('atlasInfo').hidden=!inside;
 el('universe').hidden=!show;
 el('explain').hidden=!inside||!window.speechSynthesis;
 if(!show)return;
 el('tag').textContent=id===6?'JARVIS / CORE':'EXPLORER  0'+(id+1);
 el('topic').textContent=lab[0];el('details').textContent=lab[5];el('formula').textContent=lab[6];
 el('go').textContent='Explore '+lab[0]+'  ↗';
 el('parameter').textContent=lab[1];n=lab[4];
 Object.assign(el('variable'),{min:lab[2],max:lab[3],value:n});el('amount').value=n
}
function draw(now){
 requestAnimationFrame(draw);
 if(document.hidden||el('atlas').hidden||now-last<32||(paused&&!dirty))return;
 if(!paused)time+=Math.min(.065,(now-last)/1000);last=now;dirty=false;
 ctx.drawImage(bg,0,0,w,h);
 if(!inside)nodes=atlas(ctx,w,h,time,v);
 else{
  let small=w<900;
  model(ctx,v.selected,n,time,w*(small?.5:.61)+v.dx,h*(small?.565:.47)+v.dy,Math.min(w*.31,h*(small?.178:.253))*v.scale,v.yaw,v.pitch);
  el('reading').textContent=metric(v.selected,n,time)
 }
}
function change(dir){select(v.selected<0?(dir>0?0:6):(v.selected+dir+7)%7,inside)}
function zoom(f){v.scale=limit(v.scale*f,.42,2.8);dirty=true}
function rotate(dx,dy){v.yaw+=dx;v.pitch=limit(v.pitch+dy,-1.24,1.24);dirty=true}
function pick(x,y,enter=false){
 if(inside)return;
 const hit=nodes.find(p=>Math.hypot(p.x-x,p.y-y)<Math.max(24,p.r*1.54));
 if(hit)select(hit.id,enter||hit.id===v.selected);
}
function play(){paused=!paused;dirty=true;el('pauseSky').textContent=paused?'Resume':'Pause'}
let dragging=false, sending=false;
const token=new URLSearchParams(location.hash.slice(1)).get('vision');
if(token)history.replaceState(null,'',location.pathname);
async function mirror({mode,dx,dy,zoomFactor}){
 if(!token||!['rotate','zoom','drag','two','fist','palm'].includes(mode))return;
 if(sending&&['rotate','zoom','drag'].includes(mode))return;
 sending=true;
 try{
  const res=await fetch('/api/vision',{method:'POST',headers:{'Content-Type':'application/json','X-Vision':token},body:JSON.stringify({mode,dx,dy,zoomFactor})});
  if(!res.ok)throw Error()
 }catch{el('poseInfo').textContent='Desktop link unavailable'}finally{sending=false}
}
if(token)el('atlasHelp').querySelectorAll('p')[1].textContent='Palm interrupts JARVIS. Two fingers switch desktop and lab views. Fist pauses the core and lab. Pinch, drag and zoom also move the desktop core. Thumbs up opens only the selected experiment. Switching tabs stops the camera.';
function gesture(g){
 if(el('atlasHelp').open)return;
 mirror(g);
 const cursor=el('finger');
 cursor.hidden=!g.cursor;
 if(g.cursor)Object.assign(cursor.style,{left:g.cursor.x*w+'px',top:g.cursor.y*h+'px'});
 if(g.mode==='drag'){
  if(!dragging&&!inside)pick(g.cursor.x*w,g.cursor.y*h,true);
  v.dx=limit(v.dx-g.dx*w,-w*.35,w*.35);v.dy=limit(v.dy+g.dy*h,-h*.32,h*.32);dirty=true;
 }
 dragging=g.mode==='drag';
 switch(g.mode){
  case 'rotate':rotate(-g.dx*5,g.dy*4);break;
  case 'zoom':zoom(g.zoomFactor);break;
  case 'palm':window.speechSynthesis?.cancel();break;
  case 'fist':play();break;
  case 'two':select(inside?-1:(v.selected<0?6:v.selected),!inside);break;
  case 'thumb':if(!inside&&v.selected>=0)select(v.selected,true);break;
  case 'left':case 'right':change(g.mode==='left'?-1:1);break
 }
}
const cam=camera(gesture,(message,on)=>{
 el('cam').textContent=on?'Gestures on':'Gestures off';el('cam').setAttribute('aria-pressed',String(on));
 el('poseInfo').textContent=message;if(!on)el('finger').hidden=true
});
function stop(){cam.stop();window.speechSynthesis?.cancel()}
function bench(){stop();el('atlas').hidden=true;el('atlasBack').hidden=false}
window.addEventListener('workbench',bench);
window.addEventListener('pagehide',stop);
document.addEventListener('visibilitychange',()=>{if(document.hidden)stop()});
window.addEventListener('resize',resize);
el('atlasBack').onclick=()=>{el('atlas').hidden=false;el('atlasBack').hidden=true;resize()};
el('toLab').onclick=bench;el('guide').onclick=()=>el('atlasHelp').showModal();el('guideClose').onclick=()=>el('atlasHelp').close();
el('universe').onclick=()=>select(-1);el('prev').onclick=()=>change(-1);el('next').onclick=()=>change(1);
el('cam').onclick=()=>{if(!el('cam').hidden)cam.start()};el('pauseSky').onclick=play;el('recenter').onclick=center;
el('go').onclick=()=>select(v.selected,true);
el('variable').oninput=e=>{n=+e.target.value;el('amount').value=n;time=0;dirty=true};
el('present').onclick=async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()}catch{el('poseInfo').textContent='Fullscreen unavailable'}};
document.addEventListener('fullscreenchange',()=>el('present').textContent=document.fullscreenElement?'Exit full screen':'Full screen');
el('picture').onclick=()=>{let a=document.createElement('a');a.href=sky.toDataURL();a.download='Jarvis-'+(labs[v.selected]?.[0]||'Universe')+'.png';a.click()};
el('explain').onclick=()=>{speechSynthesis.cancel();speechSynthesis.speak(new SpeechSynthesisUtterance(labs[v.selected][5]))};
const pointers=new Map(),span=()=>{let [a,b]=pointers.values();return Math.max(1,Math.hypot(a.x-b.x,a.y-b.y))};
let moved=false;
sky.onpointerdown=e=>{sky.setPointerCapture(e.pointerId);pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});moved=pointers.size>1};
sky.onpointermove=e=>{
 let p=pointers.get(e.pointerId);if(!p)return;
 const dx=e.clientX-p.x,dy=e.clientY-p.y;
 if(!moved&&Math.hypot(dx,dy)<4)return;
 moved=true;let old=pointers.size===2?span():0;p.x=e.clientX;p.y=e.clientY;
 if(old)zoom(span()/old);else rotate(dx*.006,dy*.005)
};
sky.onpointerup=e=>{if(!moved)pick(e.clientX,e.clientY);pointers.delete(e.pointerId)};
sky.onpointercancel=e=>pointers.delete(e.pointerId);
sky.onwheel=e=>{e.preventDefault();zoom(Math.exp(-.001*e.deltaY))};
window.addEventListener('keydown',e=>{
 if(el('atlas').hidden||el('atlasHelp').open||e.target.tagName==='INPUT'||e.ctrlKey||e.metaKey||e.altKey)return;
 const fn={g:el("cam").onclick,r:center,'+':()=>zoom(1.15),'=':()=>zoom(1.15),'-':()=>zoom(1/1.15),arrowleft:()=>change(-1),arrowright:()=>change(1),escape:()=>select(-1),enter:()=>select(v.selected,true)}[e.key.toLowerCase()];
 if(fn&&!(e.key==='Enter'&&e.target.tagName==='BUTTON')){e.preventDefault();if(!e.repeat||e.key.toLowerCase()!=='g')fn()}
});
resize();select(-1);
if(location.hash==='#phone'){
 el('toLab').textContent='Close lab';el('toLab').onclick=()=>parent.postMessage('close-jarvis-lab','*');
 for(const id of ['cam','present','picture'])el(id).hidden=true;
 el('atlasHelp').innerHTML='<h2>Explore by touch</h2>Tap a world twice to enter. Drag to rotate, pinch to zoom and move the slider to change the model. <button id="done">Close</button>';
 el('done').onclick=()=>el('atlasHelp').close();
}
requestAnimationFrame(draw);
