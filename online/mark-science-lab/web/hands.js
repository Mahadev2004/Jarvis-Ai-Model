import {GestureController} from './gestures.js';
const gap2d=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
export function pose(h){
 if(h?.length!==21 || !h.every(p=>p&&Number.isFinite(p.x+p.y+p.z)))return 'idle';
 const scale=gap2d(h[0],h[9]);
 if(scale<.035)return 'idle';
 const bits=[8,12,16,20].map(i=>Number(gap2d(h[i],h[0])>gap2d(h[i-2],h[0])*1.19)).join('');
 if(bits==='0000')return h[4].y<h[3].y-.19*scale && h[4].y<h[5].y-.24*scale?'thumb':'fist';
 return {'1111':'palm','1000':'point','1100':'two'}[bits]||'idle'
}
export class Hands{
 constructor(){this.pinch=new GestureController();this.last=-Infinity;this.reset()}
 reset(){this.pinch.reset();this.kind='';this.fired=false;this.cursor=null;this.drag=false}
 update(hands,t){
  if(t-this.last>260||t<=this.last||!hands.length)this.reset();
  this.last=t;
  const g=this.pinch.update(hands,t),h=hands[0];
  if(g.mode!=='idle'){
   if(this.kind==='point'&&g.mode==='rotate'&&this.cursor)this.drag=true;
   if(g.mode==='zoom')this.drag=false;
   this.kind=g.mode;
   return {...g,mode:this.drag?'drag':g.mode,cursor:this.cursor};
  }
  this.drag=false;
  let kind=hands.length===1?pose(h):'idle';
  if(kind!==this.kind){this.kind=kind;this.start=t;this.fired=false;this.base=h?.[9];this.cursor=null}
  if(kind==='point'){
   const x=1-h[8].x,y=h[8].y,p=this.cursor||{x,y};
   this.cursor={x:p.x*.52+x*.48,y:p.y*.52+y*.48};
   return {mode:'point',cursor:this.cursor}
  }
  if(!this.fired&&kind==='palm'&&t-this.start<480&&Math.abs(h[9].x-this.base.x)>.19&&Math.abs(h[9].y-this.base.y)<.14){
   this.fired=true;return {mode:h[9].x<this.base.x?'right':'left'}
  }
  if(!this.fired&&kind!=='idle'&&t-this.start>=(kind==='palm'?510:420)){
   this.fired=true;return {mode:kind}
  }
  return {mode:'idle'}
 }
}
export function camera(emit,feedback){
 let worker,video,frame,waiting=false,old=-1,next=0,watch;
 const recognizer=new Hands();
 function stop(msg='Gestures off'){
  cancelAnimationFrame(frame);clearTimeout(watch);worker?.terminate();worker=null;
  video?.srcObject?.getTracks().forEach(t=>t.stop());video=null;feedback(msg,false);
 }
 async function step(now){
  if(!worker)return;
  frame=requestAnimationFrame(step);
  if(waiting||now<next||!video||video.readyState<2||video.currentTime===old)return;
  next=now+66;old=video.currentTime;waiting=true;
  try{
   const bitmap=await createImageBitmap(video);
   if(!worker){bitmap.close();return}
   worker.postMessage({type:'frame',timestamp:now,frame:bitmap},[bitmap])
  }catch{stop('Camera frame unavailable')}
 }
 async function start(){
  if(worker)return stop();
  feedback('Loading hand tracker…',true);
  try{
   worker=new Worker('./hand_worker.js');
   const current=worker;
   watch=setTimeout(()=>stop('Tracker timed out. Run python jarvis.py hands.'),25000);
   worker.onerror=()=>stop('Tracker unavailable. Run python jarvis.py hands.');
   worker.onmessage=async({data})=>{
    if(worker!==current)return;
    if(data.type==='error')return stop('Run python jarvis.py hands to install hand tracking.');
    if(data.type==='ready'){
     clearTimeout(watch);
     try{
      feedback('Allow camera access',true);
      const stream=await navigator.mediaDevices.getUserMedia({video:{width:640,height:480},audio:false});
      if(worker!==current||document.hidden){stream.getTracks().forEach(t=>t.stop());return}
      video=document.createElement('video');video.muted=true;video.playsInline=true;video.srcObject=stream;
      stream.getVideoTracks()[0].onended=()=>stop('Camera disconnected');
      await video.play();if(worker!==current)return;
      feedback('Show your hand',true);frame=requestAnimationFrame(step)
     }catch{if(worker===current)stop('Camera unavailable or permission denied')}
    }
    if(data.type==='result'){
     waiting=false;
     if(data.milliseconds>60)next=performance.now()+48;
     const g=recognizer.update(data.landmarks,data.timestamp);
     emit(g);if(g.mode!=='idle'||!data.landmarks.length)feedback(data.landmarks.length?g.mode:'Show your hand',true);
    }
   };
   worker.postMessage({type:'init'})
  }catch{stop('Camera needs the local lab server')}
 }
 return {start,stop}
}
