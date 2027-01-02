import * as THREE from './vendor/three.module.js';
import {GestureController} from './gestures.js';

const cfg=window.MARK_ENGINEER;
const $=id=>document.getElementById(id);
const viewport=$('viewport'),statusEl=$('status'),nameEl=$('projectName'),editor=$('editor'),empty=$('empty'),dims=$('dims');
const fields=Object.fromEntries(['name','x','y','z','rx','ry','rz'].map(id=>[id,$(id)]));
let state=null,selected=null,objectMap=new Map();

const scene=new THREE.Scene();scene.background=new THREE.Color(0x02070b);
const camera=new THREE.PerspectiveCamera(50,1,.1,100000);camera.position.set(260,220,320);camera.lookAt(0,0,0);
const renderer=new THREE.WebGLRenderer({antialias:true});renderer.setPixelRatio(Math.min(devicePixelRatio,2));viewport.prepend(renderer.domElement);
scene.add(new THREE.HemisphereLight(0xbfefff,0x102030,2));const dir=new THREE.DirectionalLight(0xffffff,2);dir.position.set(200,300,150);scene.add(dir);
scene.add(new THREE.GridHelper(600,30,0x1b7790,0x0b313b));scene.add(new THREE.AxesHelper(120));

let yaw=.7,pitch=.5,zoom=1,drag=false,last={x:0,y:0};
function resize(){const w=viewport.clientWidth,h=viewport.clientHeight;renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix()}new ResizeObserver(resize).observe(viewport);
function updateCamera(){const r=430/zoom,cp=Math.cos(pitch);camera.position.set(r*Math.sin(yaw)*cp,r*Math.sin(pitch),r*Math.cos(yaw)*cp);camera.lookAt(0,0,0)}updateCamera();
renderer.domElement.addEventListener('pointerdown',e=>{drag=true;last={x:e.clientX,y:e.clientY};renderer.domElement.setPointerCapture(e.pointerId)});
renderer.domElement.addEventListener('pointermove',e=>{if(!drag)return;yaw-=(e.clientX-last.x)*.006;pitch=Math.max(-1.35,Math.min(1.35,pitch+(e.clientY-last.y)*.006));last={x:e.clientX,y:e.clientY};updateCamera()});
renderer.domElement.addEventListener('pointerup',()=>drag=false);renderer.domElement.addEventListener('pointercancel',()=>drag=false);
renderer.domElement.addEventListener('wheel',e=>{e.preventDefault();zoom=Math.max(.3,Math.min(4,zoom*Math.exp(-e.deltaY*.001)));updateCamera()},{passive:false});

const ray=new THREE.Raycaster(),mouse=new THREE.Vector2();
renderer.domElement.addEventListener('click',async e=>{const r=renderer.domElement.getBoundingClientRect();mouse.x=((e.clientX-r.left)/r.width)*2-1;mouse.y=-((e.clientY-r.top)/r.height)*2+1;ray.setFromCamera(mouse,camera);const hits=ray.intersectObjects([...objectMap.values()],false);if(hits[0])await post({action:'select',part_id:hits[0].object.userData.partId})});
function materialFor(id){return new THREE.MeshStandardMaterial({color:selected===id?0x52ff9b:0x18b7d9,metalness:.15,roughness:.55,transparent:true,opacity:.92})}
function rebuild(){for(const o of objectMap.values()){scene.remove(o);o.geometry.dispose();o.material.dispose()}objectMap.clear();if(!state)return;selected=state.selection;for(const p of state.parts){const d=p.dimensions;let g;if(p.kind==='box')g=new THREE.BoxGeometry(d.length,d.height,d.width);else g=new THREE.CylinderGeometry(d.radius,d.radius,d.height,48);const m=new THREE.Mesh(g,materialFor(p.id));m.userData.partId=p.id;m.position.set(p.transform.x,p.transform.y,p.transform.z);m.rotation.set(THREE.MathUtils.degToRad(p.transform.rx),THREE.MathUtils.degToRad(p.transform.ry),THREE.MathUtils.degToRad(p.transform.rz));scene.add(m);objectMap.set(p.id,m)}renderEditor()}
function renderEditor(){const p=state?.parts.find(x=>x.id===selected);empty.hidden=!!p;editor.hidden=!p;if(!p)return;fields.name.value=p.name;for(const k of ['x','y','z','rx','ry','rz'])fields[k].value=p.transform[k];dims.innerHTML='';for(const [k,v] of Object.entries(p.dimensions)){const l=document.createElement('label');l.textContent=k;const i=document.createElement('input');i.type='number';i.step='0.1';i.value=v;i.dataset.dim=k;l.appendChild(i);dims.appendChild(l)}}
async function fetchState(){try{const r=await fetch(`/api/state?token=${encodeURIComponent(cfg.token)}`,{cache:'no-store'});if(!r.ok)return;const next=await r.json();if(!state||next.revision!==state.revision){state=next;nameEl.textContent=`${state.name} · rev ${state.revision}`;statusEl.textContent=`parts: ${state.parts.length}\nselected: ${state.selection||'none'}\nproject: ${state.slug}`;rebuild()}}catch{}}
async function post(body){const r=await fetch(`/api/part?token=${encodeURIComponent(cfg.token)}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});if(r.ok){state=await r.json();selected=state.selection;rebuild()}}
$('apply').onclick=async()=>{const p=state.parts.find(x=>x.id===selected);if(!p)return;const transform={};for(const k of ['x','y','z','rx','ry','rz'])transform[k]=Number(fields[k].value);const dimensions={};for(const i of dims.querySelectorAll('input[data-dim]'))dimensions[i.dataset.dim]=Number(i.value);await post({action:'modify',part_id:p.id,patch:{name:fields.name.value,transform,dimensions}})};
$('reset').onclick=()=>{yaw=.7;pitch=.5;zoom=1;updateCamera()};$('fullscreen').onclick=()=>document.documentElement.requestFullscreen?.();

// ----- Camera preview + local hand tracking -----
const CAMERA_PREF_KEY='mark-spatial-engineer-camera-v2';
const handLinks=[[0,1],[1,2],[2,3],[3,4],[0,5],[5,6],[6,7],[7,8],[5,9],[9,10],[10,11],[11,12],[9,13],[13,14],[14,15],[15,16],[13,17],[0,17],[17,18],[18,19],[19,20]];
let media=null,worker=null,workerReady=false,cameraStarting=false,cameraGeneration=0,inFlight=false,lastCameraFrame=-1,lastInference=0,handsSeen=0,inferenceMs=0;
const gestures=new GestureController();

function cameraScore(label){const t=String(label||'').toLowerCase();let score=0;if(/integrated|internal|built[- ]?in|lenovo|hd user facing|usb2\.0|webcam/.test(t))score+=30;if(/phone|android|connected camera|link to windows|mobile/.test(t))score-=50;return score}
function selectedCameraId(){return $('camera-select')?.value||''}
async function refreshCameras({preferSaved=true}={}){if(!navigator.mediaDevices?.enumerateDevices)return[];const devices=(await navigator.mediaDevices.enumerateDevices()).filter(d=>d.kind==='videoinput');const select=$('camera-select'),previous=select.value,saved=preferSaved?(localStorage.getItem(CAMERA_PREF_KEY)||''):'';const list=devices.map((d,i)=>({id:d.deviceId,label:d.label||`Camera ${i+1}`}));select.replaceChildren(new Option('Default camera',''));for(const d of list)select.add(new Option(d.label,d.id));const ids=new Set(list.map(d=>d.id));let chosen='';if(previous&&ids.has(previous))chosen=previous;else if(saved&&ids.has(saved))chosen=saved;else{const ranked=[...list].sort((a,b)=>cameraScore(b.label)-cameraScore(a.label));if(ranked[0]&&cameraScore(ranked[0].label)>0)chosen=ranked[0].id}select.value=chosen;return list}
function cameraConstraints(){const id=selectedCameraId();const video={width:{ideal:640},height:{ideal:480},frameRate:{ideal:24,max:30}};if(id)video.deviceId={exact:id};else video.facingMode='user';return{audio:false,video}}
function activeCameraLabel(stream){const t=stream?.getVideoTracks?.()[0];return t?.label||'selected camera'}
function cameraUI(message,error=false){const active=Boolean(media);$('camera-button-label').textContent=cameraStarting?'Cancel camera setup':active?'Stop hand control':'Enable hand control';$('camera-status').textContent=message||(active?`Tracking · ${activeCameraLabel(media)}`:'Mouse controls available');$('camera-dot').classList.toggle('online',active);$('camera-dot').classList.toggle('error',error);$('camera-placeholder').classList.toggle('hidden',active);$('camera-video').classList.toggle('active',active);$('gesture-status').classList.toggle('hidden',!active);$('vision-metrics').classList.toggle('hidden',!active);$('hand-count').textContent=active?`${handsSeen}/2`:'—'}
function clearOverlay(){const c=$('hand-overlay'),ctx=c.getContext('2d');ctx.clearRect(0,0,c.width,c.height)}
function stopHands(message='Camera is off'){cameraGeneration++;cameraStarting=false;if(media)for(const t of media.getTracks())t.stop();media=null;$('camera-video').srcObject=null;worker?.terminate();worker=null;workerReady=false;inFlight=false;lastCameraFrame=-1;lastInference=0;handsSeen=0;gestures.reset();clearOverlay();$('gesture-mode').textContent='IDLE';$('inference-ms').textContent='— ms';cameraUI(message)}
function startWorker(generation){return new Promise((resolve,reject)=>{const timeout=setTimeout(()=>reject(new Error('Hand model did not initialise within 45 seconds.')),45000);worker=new Worker(new URL('./hand_worker.js',import.meta.url));worker.onerror=()=>{clearTimeout(timeout);reject(new Error('Hand tracking worker stopped.'))};worker.onmessage=({data})=>{if(generation!==cameraGeneration)return;if(data.type==='ready'){clearTimeout(timeout);workerReady=true;resolve()}else if(data.type==='status')cameraUI(data.message);else if(data.type==='error'){clearTimeout(timeout);stopHands('Tracking stopped');visionDialog('Hand tracking stopped: '+data.message)}else if(data.type==='result'){inFlight=false;inferenceMs=data.milliseconds||0;applyHands(data.landmarks||[],data.timestamp)}};worker.postMessage({type:'init'})})}
async function startHands(){if(!navigator.mediaDevices?.getUserMedia){visionDialog('Camera access is unavailable in this browser.');return}cameraStarting=true;const generation=++cameraGeneration;cameraUI('Loading local hand model…');try{await startWorker(generation);if(generation!==cameraGeneration)return;cameraUI('Allow camera in browser');await refreshCameras();const requested=selectedCameraId();const stream=await navigator.mediaDevices.getUserMedia(cameraConstraints());if(generation!==cameraGeneration){for(const t of stream.getTracks())t.stop();return}media=stream;const video=$('camera-video');video.srcObject=stream;await video.play();if(requested)localStorage.setItem(CAMERA_PREF_KEY,requested);await refreshCameras({preferSaved:false});const actual=stream.getVideoTracks()[0]?.getSettings?.().deviceId||requested;if(actual&&[...$('camera-select').options].some(o=>o.value===actual))$('camera-select').value=actual;$('camera-detail').textContent=`Preview: ${activeCameraLabel(stream)} · local hand landmarks only; frames are not sent to JARVIS.`;for(const t of stream.getVideoTracks())t.addEventListener('ended',()=>{if(generation===cameraGeneration)stopHands('Camera disconnected')});cameraStarting=false;cameraUI();$('gesture-status').textContent='Show one or two hands'}catch(e){if(generation!==cameraGeneration)return;const msg={NotAllowedError:'Camera permission was denied.',NotFoundError:'No camera was found.',NotReadableError:'Camera is busy or unavailable.'}[e.name]||String(e?.message||e);stopHands(msg);cameraUI(msg,true);visionDialog(msg)}}
async function scheduleInference(now){const video=$('camera-video');if(!media||!workerReady||!worker||inFlight||video.readyState<2||video.currentTime===lastCameraFrame||now-lastInference<1000/12)return;inFlight=true;lastCameraFrame=video.currentTime;lastInference=now;try{const frame=await createImageBitmap(video);worker.postMessage({type:'frame',frame,timestamp:now},[frame])}catch{inFlight=false}}
function drawHands(landmarks){const video=$('camera-video'),canvas=$('hand-overlay'),ctx=canvas.getContext('2d');canvas.width=video.videoWidth||640;canvas.height=video.videoHeight||480;ctx.clearRect(0,0,canvas.width,canvas.height);ctx.lineWidth=2;ctx.strokeStyle='#68ffe0';for(const hand of landmarks.slice(0,2)){if(hand.length!==21)continue;ctx.beginPath();for(const [a,b] of handLinks){ctx.moveTo((1-hand[a].x)*canvas.width,hand[a].y*canvas.height);ctx.lineTo((1-hand[b].x)*canvas.width,hand[b].y*canvas.height)}ctx.stroke();hand.forEach((p,i)=>{ctx.beginPath();ctx.arc((1-p.x)*canvas.width,p.y*canvas.height,i===4||i===8?4:2.3,0,Math.PI*2);ctx.fillStyle=i===4||i===8?'#ffd487':'#d6fff6';ctx.fill()})}}
function applyHands(landmarks,timestamp){handsSeen=Math.min(2,landmarks.length);const video=$('camera-video'),d=Math.max(video.videoWidth,video.videoHeight)||640;const corrected=landmarks.slice(0,2).map(hand=>hand.map(p=>({x:.5+(p.x-.5)*video.videoWidth/d,y:.5+(p.y-.5)*video.videoHeight/d,z:p.z*video.videoWidth/d})));const action=gestures.update(corrected,timestamp);if(action.mode==='rotate'){yaw-=action.dx*4;pitch=Math.max(-1.35,Math.min(1.35,pitch+action.dy*4));updateCamera()}else if(action.mode==='zoom'&&action.zoomFactor!==1){zoom=Math.max(.3,Math.min(4,zoom*action.zoomFactor));updateCamera()}$('gesture-mode').textContent=action.mode.toUpperCase();$('inference-ms').textContent=`${Math.round(inferenceMs)} ms`;$('gesture-status').textContent=action.mode==='rotate'?'PINCH · ROTATING':action.mode==='zoom'?'TWO PINCHES · ZOOMING':handsSeen?'Hand detected · pinch to control':'No hand detected';cameraUI();drawHands(landmarks)}

$('hands').onclick=async()=>{if(media||cameraStarting||worker)stopHands();else await startHands()};
$('camera-select').addEventListener('change',()=>{const id=selectedCameraId();if(id)localStorage.setItem(CAMERA_PREF_KEY,id);else localStorage.removeItem(CAMERA_PREF_KEY);if(media||cameraStarting||worker)stopHands('Camera changed. Enable hand control again.')});
$('refresh-cameras').onclick=async()=>{try{await refreshCameras()}catch(e){cameraUI('Could not list cameras',true)}};
navigator.mediaDevices?.addEventListener?.('devicechange',()=>refreshCameras().catch(()=>{}));refreshCameras().catch(()=>{});
addEventListener('beforeunload',()=>stopHands());document.addEventListener('visibilitychange',()=>{if(document.hidden&&media)stopHands('Camera paused while tab is hidden.')});

let lastRender=performance.now();
function animate(now){requestAnimationFrame(animate);renderer.render(scene,camera);if(now-lastRender>75){lastRender=now;scheduleInference(now)}}
animate(performance.now());setInterval(fetchState,500);fetchState();cameraUI();

function visionDialog(message){
  return new Promise(resolve=>{
    const box=document.createElement('dialog'),copy=document.createElement('div'),buttons=document.createElement('div');
    copy.textContent=message;buttons.className='jarvis-choice';
    const choices=[['Close','no']];
    for(const [label,value] of choices){
      const b=document.createElement('button');b.type='button';b.textContent=label;
      b.onclick=()=>box.close(value);buttons.append(b);
    }
    box.append(copy,buttons);document.body.append(box);
    box.addEventListener('close',()=>{box.remove();resolve(box.returnValue==='yes')},{once:true});
    box.showModal();
  });
}
