import * as THREE from './vendor/three.module.js';
import {mobiusPoint, tesseractVertices, tesseractEdges, keplerState} from './lab_math.js';
import {GestureController} from './gestures.js';

const $ = id => document.getElementById(id);
const base = new URL('./', location.href);
const defaults = {
  mobius:{width:.36,twists:1,speed:.35},
  tesseract:{angle:.6,speed:.3},
  orbit:{a:1,e:.0167,mass:1,speed:.12}
};
const info = {
  mobius:{category:'EXPERIMENT 01 / GEOMETRY',title:'One surface.\nA different perspective.',subtitle:'A continuous strip with an odd number of half-twists.',name:'Möbius surface',tag:'MATHEMATICAL MODEL',note:'This explores a geometric surface. It does not model time travel or establish a physical mechanism.',fields:[
    ['width','Strip half-width',.1,.65,.01,'units'],['twists','Half-twists',[1,3]],['speed','Turn rate',0,2,.05,'rad/s']]},
  tesseract:{category:'EXPERIMENT 02 / HIGHER-DIMENSIONAL GEOMETRY',title:'A fourth dimension.\nProjected into view.',subtitle:'Sixteen vertices, thirty-two edges, and a changing perspective.',name:'Tesseract projection',tag:'4D MATHEMATICAL SPACE',note:'A perspective projection of a four-dimensional hypercube. The fourth coordinate is a spatial variable here; it is not a measurement of time or evidence of another physical dimension.',fields:[
    ['angle','X–W starting angle',0,6.283185307,.01,'rad'],['speed','4D rotation rate',0,2,.05,'rad/s']]},
  orbit:{category:'EXPERIMENT 03 / ORBITAL MECHANICS',title:'Change an orbit.\nWatch the consequence.',subtitle:'An ideal test particle around a fixed central mass.',name:'Kepler orbit',tag:'IDEAL TWO-BODY MODEL',note:'Analytic Kepler motion in AU, years and solar masses. No other bodies, relativity or collisions are included. Body sizes are exaggerated; this is not a prediction of a real mission.',fields:[
    ['a','Semi-major axis · a',.4,4,.05,'AU'],['e','Eccentricity · e',0,.85,.01,''],['mass','Central mass',.2,4,.1,'M☉'],['speed','Time scale',0,2,.01,'yr/s']]}
};
const clone = obj => JSON.parse(JSON.stringify(obj));
let state = null, authoritative = null, pending = {}, sending = false, flushTimer = null;
let serverOnline = false, stopped = false, toastTimer = null;
let renderer, scene, camera, modelGroup, animationGroup, sceneObjects = {};
let modelSignature = '', controlScene = '', phase = 0, simYears = 0, previousAngle = null;
let lastRender = 0, lastMetrics = 0, frameMs = 33.3, lastGesture = 'idle';
let media = null, worker = null, workerLoaded = false, cameraStarting = false;
let cameraGeneration = 0, rejectWorkerReady = null, inFlightFrame = false;
let lastCameraFrame = -1, lastInference = 0, inferenceMs = 0, handsSeen = 0;
const gestures = new GestureController();
const handLinks = [[0,1],[1,2],[2,3],[3,4],[0,5],[5,6],[6,7],[7,8],[5,9],[9,10],[10,11],[11,12],[9,13],[13,14],[14,15],[15,16],[13,17],[0,17],[17,18],[18,19],[19,20]];

function toast(message, error=false) {
  $('toast').textContent = message;
  $('toast').classList.toggle('error',error);
  $('toast').classList.remove('hidden');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(()=>$('toast').classList.add('hidden'),5000);
}

async function api(path, body) {
  const abort = new AbortController();
  const timeout = setTimeout(()=>abort.abort(),1800);
  try {
    const response = await fetch(new URL('api/'+path,base), {
      method:body===undefined?'GET':'POST',cache:'no-store',credentials:'omit',
      headers:body===undefined?{}:{'Content-Type':'application/json'},
      body:body===undefined?undefined:JSON.stringify(body),signal:abort.signal
    });
    const data = await response.json();
    if (!response.ok && response.status!==409) throw new Error('Local session returned '+response.status);
    return {data,status:response.status};
  } finally {clearTimeout(timeout);}
}

function connection(online) {
  serverOnline = online;
  $('server-dot').classList.toggle('online',online);
  $('server-dot').classList.toggle('error',!online);
  $('server-status').textContent=online?'Local session connected':'Local session disconnected';
  $('save-status').textContent=online?'Parameters are temporary · Export to keep a record':'Session stopped · Camera released · Export retains the visible parameters';
  if (!online && (media || cameraStarting || worker)) stopCamera('Camera stopped: local session unavailable.');
}

function applyPatch(current, patch) {
  const next=clone(current);
  if (patch.scene && patch.scene!==next.scene) {next.scene=patch.scene;next.params=clone(defaults[patch.scene]);}
  if (patch.params) next.params={...next.params,...patch.params};
  if (patch.view) next.view={...next.view,...patch.view};
  if (typeof patch.paused==='boolean') next.paused=patch.paused;
  return next;
}

function update(patch) {
  if (!state || !serverOnline) return;
  if (patch.scene && patch.scene!==state.scene) pending={scene:patch.scene};
  for (const [key,value] of Object.entries(patch)) pending[key]=['params','view'].includes(key)?{...pending[key],...value}:value;
  state=applyPatch(state,patch);
  syncUI();
  queueFlush(130);
}

function queueFlush(delay) {
  if(flushTimer===null) flushTimer=setTimeout(()=>{flushTimer=null;flush();},delay);
}

async function flush() {
  clearTimeout(flushTimer);flushTimer=null;
  if (sending || !Object.keys(pending).length || !authoritative || !serverOnline) return;
  const patch=pending;
  pending={};sending=true;
  try {
    const response=await api('state',{expected_revision:authoritative.revision,patch});
    authoritative=response.data;
    if (response.status===409) {
      pending={};gestures.reset();
      state=clone(authoritative);
      toast('The scene changed in another controller. The latest state is now shown.');
    } else state=applyPatch(authoritative,pending);
    connection(true);syncUI();
  } catch {
    pending={};connection(false);
    toast('The local server is unavailable. Reopen the lab from JARVIS to reconnect.',true);
  } finally {
    sending=false;
    if(Object.keys(pending).length) queueFlush(50);
  }
}

async function poll() {
  if(stopped) return;
  try {
    const {data}=await api('state');
    connection(true);
    if (!sending && !Object.keys(pending).length && (!state || data.revision>authoritative?.revision)) {
      authoritative=data;state=clone(data);syncUI();
    }
    await api('heartbeat',{camera_active:Boolean(media),tracking_active:Boolean(media&&workerLoaded),hands:handsSeen});
  } catch {connection(false);}
  finally {if(!stopped) setTimeout(poll,1000);}
}

function parameterText(value,unit='') {
  const digits=Number.isInteger(value)?0:2;
  return Number(value).toFixed(digits)+(unit?' '+unit:'');
}

function buildControls() {
  const model=info[state.scene];
  const controls=$('parameter-controls');controls.replaceChildren();
  for(const spec of model.fields) {
    const [key,label,min,max,step,unit]=spec;
    const row=document.createElement('div');row.className='parameter';
    const labelEl=document.createElement('label');labelEl.htmlFor='param-'+key;labelEl.append(label);
    const output=document.createElement('output');output.id='value-'+key;labelEl.append(output);row.append(labelEl);
    const input=document.createElement(Array.isArray(min)?'select':'input');input.id='param-'+key;
    if(Array.isArray(min)) {
      for(const value of min) {const option=document.createElement('option');option.value=value;option.textContent=value===1?'1 · classic Möbius strip':'3 · three half-twists';input.append(option);}
    } else {input.type='range';input.min=min;input.max=max;input.step=step;}
    input.value=state.params[key];
    input.addEventListener('input',()=>update({params:{[key]:Number(input.value)}}));
    row.append(input);
    if(!Array.isArray(min)) {
      const limits=document.createElement('div');limits.className='range-labels';
      const lo=document.createElement('span'),hi=document.createElement('span');lo.textContent=String(min);hi.textContent=String(max);limits.append(lo,hi);row.append(limits);
    }
    controls.append(row);
  }
}

function syncUI() {
  if(!state) return;
  const model=info[state.scene];
  if(controlScene!==state.scene) {
    controlScene=state.scene;phase=0;simYears=0;previousAngle=null;gestures.reset();
    $('scene-category').textContent=model.category;$('scene-title').textContent=model.title;
    $('scene-subtitle').textContent=model.subtitle;$('inspector-title').textContent=model.name;
    $('model-tag').textContent=model.tag;$('model-note').textContent=model.note;
    document.querySelectorAll('[data-scene]').forEach(button=>{
      const active=button.dataset.scene===state.scene;button.classList.toggle('active',active);button.setAttribute('aria-pressed',String(active));
    });
    buildControls();
  }
  if(state.scene==='tesseract' && previousAngle!==state.params.angle) {phase=0;previousAngle=state.params.angle;}
  for(const [key,label,min,max,step,unit] of model.fields) {
    const input=$('param-'+key);if(document.activeElement!==input) input.value=state.params[key];
    $('value-'+key).textContent=parameterText(state.params[key],Array.isArray(min)?'':unit);
  }
  $('zoom-value').textContent=Math.round(state.view.zoom*100)+'%';
  $('toggle-animation').textContent=state.paused?'▶':'Ⅱ';
  $('toggle-animation').title=state.paused?'Resume animation':'Pause animation';
  $('toggle-animation').setAttribute('aria-label',$('toggle-animation').title);
  if(renderer) rebuildModel();
}

function disposeModel() {
  if(!modelGroup) return;
  modelGroup.traverse(object=>{object.geometry?.dispose();if(object.material){for(const material of Array.isArray(object.material)?object.material:[object.material]) material.dispose();}});
  animationGroup.remove(modelGroup);sceneObjects={};
}

function addLine(points,color,opacity=1) {
  const geometry=new THREE.BufferGeometry().setFromPoints(points.map(p=>new THREE.Vector3(p.x,p.y,p.z)));
  const line=new THREE.Line(geometry,new THREE.LineBasicMaterial({color,transparent:opacity<1,opacity}));
  modelGroup.add(line);return line;
}

function rebuildModel() {
  const signature=JSON.stringify([state.scene,state.scene==='mobius'?[state.params.width,state.params.twists]:state.scene==='orbit'?[state.params.a,state.params.e,state.params.mass]:null]);
  if(signature===modelSignature) return;
  modelSignature=signature;disposeModel();modelGroup=new THREE.Group();animationGroup.add(modelGroup);
  if(state.scene==='mobius') {
    const nu=160,nv=18,positions=[],colors=[],indices=[];
    for(let i=0;i<=nu;i++) for(let j=0;j<=nv;j++) {
      const p=mobiusPoint(i/nu*2*Math.PI,(j/nv*2-1)*state.params.width,state.params.twists);
      positions.push(p.x,p.y,p.z);
      const color=new THREE.Color().setHSL(.45+.10*Math.sin(i/nu*Math.PI*2),.43,.46+.18*j/nv);colors.push(color.r,color.g,color.b);
      if(i<nu && j<nv){const a=i*(nv+1)+j,b=a+nv+1;indices.push(a,b,a+1,b,b+1,a+1);}
    }
    const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(positions,3));geometry.setAttribute('color',new THREE.Float32BufferAttribute(colors,3));geometry.setIndex(indices);geometry.computeVertexNormals();
    const surface=new THREE.Mesh(geometry,new THREE.MeshStandardMaterial({vertexColors:true,side:THREE.DoubleSide,metalness:.45,roughness:.32}));modelGroup.add(surface);
    for(const side of [-1,1]) addLine(Array.from({length:321},(_,i)=>mobiusPoint(i/320*2*Math.PI,side*state.params.width,state.params.twists)),0xb3fff0,.75);
    const wire=new THREE.LineSegments(new THREE.WireframeGeometry(geometry),new THREE.LineBasicMaterial({color:0x80c3be,transparent:true,opacity:.10}));modelGroup.add(wire);
    modelGroup.scale.setScalar(1.25);
  } else if(state.scene==='tesseract') {
    const edges=tesseractEdges();
    const geometry=new THREE.BufferGeometry();geometry.setAttribute('position',new THREE.Float32BufferAttribute(new Float32Array(edges.length*6),3));
    const edgeColors=[];for(const [a,b] of edges){const c=new THREE.Color((a^b)===8?0xab9ef2:0x79dfd3);edgeColors.push(c.r,c.g,c.b,c.r,c.g,c.b);}
    geometry.setAttribute('color',new THREE.Float32BufferAttribute(edgeColors,3));
    const lines=new THREE.LineSegments(geometry,new THREE.LineBasicMaterial({vertexColors:true,transparent:true,opacity:.9}));lines.frustumCulled=false;modelGroup.add(lines);
    const dotsGeometry=new THREE.BufferGeometry();dotsGeometry.setAttribute('position',new THREE.Float32BufferAttribute(new Float32Array(48),3));
    const dots=new THREE.Points(dotsGeometry,new THREE.PointsMaterial({color:0xc7fff1,size:.052,sizeAttenuation:true}));dots.frustumCulled=false;modelGroup.add(dots);
    sceneObjects={lines,dots,edges};modelGroup.scale.setScalar(.78);
  } else {
    const period=Math.sqrt(state.params.a**3/state.params.mass);
    addLine(Array.from({length:257},(_,i)=>keplerState(i/256*period,state.params)),0x638e9f,.5);
    const star=new THREE.Mesh(new THREE.SphereGeometry(.105,24,16),new THREE.MeshBasicMaterial({color:0xf2c07d}));modelGroup.add(star);
    const halo=new THREE.Mesh(new THREE.SphereGeometry(.17,20,14),new THREE.MeshBasicMaterial({color:0xe8ab64,transparent:true,opacity:.09,depthWrite:false}));modelGroup.add(halo);
    const planet=new THREE.Mesh(new THREE.SphereGeometry(.07,20,14),new THREE.MeshStandardMaterial({color:0x8ad8cf,roughness:.4,metalness:.3}));modelGroup.add(planet);
    const radius=addLine([{x:0,y:0,z:0},{x:1,y:0,z:0}],0xc59f65,.35);
    const trail=addLine(Array.from({length:65},()=>({x:0,y:0,z:0})),0x9be5d9,.85);
    radius.frustumCulled=false;trail.frustumCulled=false;
    const factor=1.8/(state.params.a*(1+state.params.e));modelGroup.scale.setScalar(factor);
    star.scale.setScalar(1/factor);halo.scale.setScalar(1/factor);planet.scale.setScalar(1/factor);
    sceneObjects={star,planet,radius,trail};
  }
}

function setRows(rows) {
  const target=$('measurements');
  if(target.children.length!==rows.length) target.replaceChildren(...rows.map(()=>{const row=document.createElement('div');row.className='measurement-row';row.append(document.createElement('span'),document.createElement('strong'));return row;}));
  rows.forEach(([label,value],index)=>{target.children[index].children[0].textContent=label;target.children[index].children[1].textContent=value;});
}

function draw(now) {
  if(stopped) return;
  requestAnimationFrame(draw);
  if(document.hidden || !renderer || !state) {lastRender=now;return;}
  if(now-lastRender<1000/30-1) return;
  const dt=Math.min((now-lastRender)/1000,.1);frameMs=.9*frameMs+.1*(now-lastRender);lastRender=now;
  if(!state.paused){phase+=dt*state.params.speed;if(state.scene==='orbit') simYears+=dt*state.params.speed;}
  animationGroup.rotation.set(state.view.pitch,state.view.yaw+(state.scene==='mobius'?phase:0),0,'YXZ');
  camera.zoom=state.view.zoom*Math.min(1,camera.aspect/1.05);camera.updateProjectionMatrix();
  if(state.scene==='tesseract') {
    const vertices=tesseractVertices(state.params.angle+phase),line=sceneObjects.lines.geometry.attributes.position,points=sceneObjects.dots.geometry.attributes.position;
    sceneObjects.edges.forEach(([a,b],index)=>{const p=vertices[a],q=vertices[b];line.setXYZ(index*2,p.x,p.y,p.z);line.setXYZ(index*2+1,q.x,q.y,q.z);});line.needsUpdate=true;
    vertices.forEach((p,i)=>points.setXYZ(i,p.x,p.y,p.z));points.needsUpdate=true;
  } else if(state.scene==='orbit') {
    const orbit=keplerState(simYears,state.params);sceneObjects.planet.position.set(orbit.x,0,orbit.z);
    const radius=sceneObjects.radius.geometry.attributes.position;radius.setXYZ(1,orbit.x,0,orbit.z);radius.needsUpdate=true;
    const trail=sceneObjects.trail.geometry.attributes.position;
    for(let i=0;i<65;i++){const p=keplerState(simYears-(64-i)/64*orbit.period*.17,state.params);trail.setXYZ(i,p.x,0,p.z);}trail.needsUpdate=true;
  }
  renderer.render(scene,camera);
  if(now-lastMetrics>250) {
    lastMetrics=now;
    if(state.scene==='mobius') setRows([['Surface','Non-orientable'],['Boundary components','1'],['Half-twists',String(state.params.twists)],['Model type','Geometry']]);
    if(state.scene==='tesseract') setRows([['Vertices / edges','16 / 32'],['Projection distance','3.00'],['X–W angle',((state.params.angle+phase)%(Math.PI*2)).toFixed(2)+' rad'],['Model type','4D geometry']]);
    if(state.scene==='orbit') {const p=keplerState(simYears,state.params);setRows([['Orbital period',p.period.toFixed(3)+' yr'],['Current distance',p.r.toFixed(3)+' AU'],['Elapsed model time',simYears.toFixed(2)+' yr'],['Specific energy',p.energy.toFixed(3)+' AU²/yr²']]);}
    $('frame-status').textContent=Math.round(1000/frameMs)+' FPS'+(media?' · '+Math.round(inferenceMs)+' MS / HAND FRAME':' · LOCAL RENDERER');
  }
  scheduleInference(now);
}

function setupScene() {
  try {
    const canvas=document.createElement('canvas');
    const gl=canvas.getContext('webgl2',{antialias:true,alpha:false});
    if(!gl) throw new Error('WebGL 2 is unavailable. Try a current Chrome browser with hardware acceleration enabled. The lab does not require a VR headset.');
    renderer=new THREE.WebGLRenderer({canvas,context:gl,antialias:true,alpha:false});
    renderer.setPixelRatio(Math.min(devicePixelRatio,1.5));renderer.setClearColor(0x0c131a);renderer.outputColorSpace=THREE.SRGBColorSpace;
    $('viewport').append(renderer.domElement);
    scene=new THREE.Scene();scene.fog=new THREE.FogExp2(0x0c131a,.045);
    camera=new THREE.PerspectiveCamera(38,1,.1,70);camera.position.set(0,1.8,7.3);camera.lookAt(0,.18,0);
    scene.add(new THREE.HemisphereLight(0xb8e4e5,0x1c2530,2.1));
    const key=new THREE.DirectionalLight(0xc1fff2,3.6);key.position.set(3,6,4);scene.add(key);
    const rim=new THREE.DirectionalLight(0x8e8eff,3);rim.position.set(-4,2,-3);scene.add(rim);
    const grid=new THREE.GridHelper(16,32,0x2d4b55,0x1a303c);grid.position.y=-1.85;grid.material.transparent=true;grid.material.opacity=.5;scene.add(grid);
    const ring=new THREE.Mesh(new THREE.RingGeometry(2.15,2.16,128),new THREE.MeshBasicMaterial({color:0x365963,side:THREE.DoubleSide,transparent:true,opacity:.5}));ring.rotation.x=-Math.PI/2;ring.position.y=-1.83;scene.add(ring);
    animationGroup=new THREE.Group();animationGroup.position.y=-.1;scene.add(animationGroup);
    const resize=()=>{const box=$('viewport').getBoundingClientRect();if(!box.width||!box.height)return;renderer.setSize(box.width,box.height,false);camera.aspect=box.width/box.height;camera.updateProjectionMatrix();};
    new ResizeObserver(resize).observe($('viewport'));resize();
    $('renderer-status').textContent='WEBGL 2 / LIVE';
    renderer.domElement.addEventListener('webglcontextlost',event=>{event.preventDefault();stopCamera('3D context lost.');$('scene-error-detail').textContent='The graphics context was interrupted. Reload this local page to restore the scene.';$('scene-error').classList.remove('hidden');});
    setupPointer();
  } catch(error) {
    $('scene-error-detail').textContent=error.message;$('scene-error').classList.remove('hidden');
    $('renderer-status').textContent='WEBGL 2 UNAVAILABLE';$('enable-camera').disabled=true;
    renderer=null;
  }
}

function setupPointer() {
  let pointer=null;
  const element=renderer.domElement;
  element.addEventListener('pointerdown',event=>{if(event.button!==0)return;pointer={id:event.pointerId,x:event.clientX,y:event.clientY};element.setPointerCapture(event.pointerId);});
  element.addEventListener('pointermove',event=>{
    if(!pointer || event.pointerId!==pointer.id || !state)return;
    const dx=event.clientX-pointer.x,dy=event.clientY-pointer.y;pointer={id:event.pointerId,x:event.clientX,y:event.clientY};
    update({view:{yaw:state.view.yaw+dx*.007,pitch:THREE.MathUtils.clamp(state.view.pitch+dy*.006,-1.4,1.4)}});
  });
  const release=()=>{pointer=null;flush();};element.addEventListener('pointerup',release);element.addEventListener('pointercancel',release);
  element.addEventListener('wheel',event=>{event.preventDefault();if(state)update({view:{zoom:THREE.MathUtils.clamp(state.view.zoom*Math.exp(-event.deltaY*.001),.6,2.5)}});},{passive:false});
}

const CAMERA_PREF_KEY='mark-spatial-lab-camera-device-v1';
function cameraScore(label) {
  const text=String(label||'').toLowerCase();
  if(!text)return 0;
  let score=0;
  if(/integrated|internal|built[- ]?in|lenovo|hd user facing|usb2\.0|webcam/.test(text))score+=30;
  if(/phone|android|connected camera|link to windows|mobile/.test(text))score-=50;
  return score;
}
function selectedCameraId(){return $('camera-select')?.value||'';}
async function refreshCameras({preferSaved=true}={}) {
  const select=$('camera-select');
  if(!select||!navigator.mediaDevices?.enumerateDevices)return [];
  const devices=(await navigator.mediaDevices.enumerateDevices()).filter(device=>device.kind==='videoinput');
  const previous=select.value;
  const saved=preferSaved?localStorage.getItem(CAMERA_PREF_KEY)||'':'';
  const labeled=devices.map((device,index)=>({id:device.deviceId,label:device.label||`Camera ${index+1}`}));
  select.replaceChildren(new Option('Default camera',''));
  for(const device of labeled)select.add(new Option(device.label,device.id));
  const ids=new Set(labeled.map(device=>device.id));
  let chosen='';
  if(previous&&ids.has(previous))chosen=previous;
  else if(saved&&ids.has(saved))chosen=saved;
  else if(labeled.some(device=>device.label&&!/^Camera \d+$/.test(device.label))) {
    const ranked=[...labeled].sort((a,b)=>cameraScore(b.label)-cameraScore(a.label));
    if(ranked[0]&&cameraScore(ranked[0].label)>0)chosen=ranked[0].id;
    else chosen=(labeled.find(device=>cameraScore(device.label)>=0)||{}).id||'';
  }
  select.value=chosen;
  return labeled;
}
function cameraConstraints(){
  const deviceId=selectedCameraId();
  const video={width:{ideal:640},height:{ideal:480},frameRate:{ideal:24,max:30}};
  if(deviceId)video.deviceId={exact:deviceId}; else video.facingMode='user';
  return {audio:false,video};
}
function activeCameraLabel(stream){
  const track=stream?.getVideoTracks?.()[0];
  return track?.label||track?.getSettings?.().deviceId||'selected camera';
}
function cameraUI(message) {
  const active=Boolean(media),busy=cameraStarting;
  $('enable-camera').classList.toggle('active',active||busy);
  $('camera-button-label').textContent=busy?'Cancel camera setup':active?'Stop hand control':'Enable hand control';
  $('camera-status').textContent=message||(active?'Local hand tracking · '+activeCameraLabel(media):'Mouse controls available');
  $('camera-dot').classList.toggle('online',active);
  $('camera-placeholder').classList.toggle('hidden',active);
  $('camera-video').classList.toggle('active',active);
  $('gesture-status').classList.toggle('hidden',!active);
  $('hand-count').textContent=active?String(handsSeen)+'/2':'—';
}

function stopCamera(message) {
  cameraGeneration++;cameraStarting=false;
  if(media) for(const track of media.getTracks()) track.stop();
  media=null;$('camera-video').srcObject=null;
  rejectWorkerReady?.(new Error('Camera setup cancelled'));rejectWorkerReady=null;
  worker?.terminate();worker=null;workerLoaded=false;inFlightFrame=false;
  handsSeen=0;lastGesture='idle';gestures.reset();lastCameraFrame=-1;lastInference=0;
  const canvas=$('hand-overlay');canvas.getContext('2d').clearRect(0,0,canvas.width,canvas.height);
  cameraUI(message);
  if(serverOnline) api('heartbeat',{camera_active:false,tracking_active:false,hands:0}).catch(()=>{});
}

function startWorker(generation) {
  return new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>rejectWorkerReady?.(new Error('The local tracking model did not initialise within 45 seconds.')),45000);
    rejectWorkerReady=error=>{clearTimeout(timer);rejectWorkerReady=null;reject(error);};
    try {worker=new Worker(new URL('./hand_worker.js',import.meta.url));}
    catch(error){rejectWorkerReady(error);return;}
    worker.onerror=()=>{
      if(generation!==cameraGeneration)return;
      const error=new Error('The local hand-tracking worker stopped. Check that the complete lab pack was extracted.');
      if(!workerLoaded) rejectWorkerReady?.(error);
      else {stopCamera('Tracking stopped');toast(error.message,true);}
    };
    worker.onmessage=({data})=>{
      if(generation!==cameraGeneration)return;
      if(data.type==='ready'){clearTimeout(timer);rejectWorkerReady=null;workerLoaded=true;resolve();}
      else if(data.type==='status') cameraUI(data.message);
      else if(data.type==='error') {
        if(!workerLoaded) rejectWorkerReady?.(new Error(data.message));
        else {stopCamera('Tracking stopped');toast('Hand tracking stopped: '+data.message,true);}
      } else if(data.type==='result') {
        inFlightFrame=false;inferenceMs=data.milliseconds;applyHands(data.landmarks,data.timestamp);
      }
    };
    worker.postMessage({type:'init'});
  });
}

async function startCamera() {
  if(!serverOnline){toast('Open an active local lab session first.',true);return;}
  if(!navigator.mediaDevices?.getUserMedia){toast('Camera access needs a supported browser on the local 127.0.0.1 address.',true);return;}
  cameraStarting=true;const generation=++cameraGeneration;cameraUI('Loading local model…');
  try {
    await startWorker(generation);
    if(generation!==cameraGeneration)return;
    cameraUI('Allow camera in your browser');
    await refreshCameras();
    const requestedId=selectedCameraId();
    const stream=await navigator.mediaDevices.getUserMedia(cameraConstraints());
    if(generation!==cameraGeneration){for(const track of stream.getTracks())track.stop();return;}
    media=stream;const video=$('camera-video');video.srcObject=stream;await video.play();
    if(requestedId)localStorage.setItem(CAMERA_PREF_KEY,requestedId);
    await refreshCameras({preferSaved:false});
    const currentId=stream.getVideoTracks()[0]?.getSettings?.().deviceId||requestedId;
    if(currentId&&[...$('camera-select').options].some(option=>option.value===currentId))$('camera-select').value=currentId;
    $('camera-detail').textContent='Preview: '+activeCameraLabel(stream)+' · frames stay local to this browser.';
    if(generation!==cameraGeneration)return;
    for(const track of stream.getVideoTracks())track.addEventListener('ended',()=>{if(generation===cameraGeneration)stopCamera('Camera device disconnected.');});
    cameraStarting=false;cameraUI();$('gesture-status').textContent='Show one or two hands';
    toast('Hand control is on. Pinch and move to rotate.');
  } catch(error) {
    if(generation!==cameraGeneration)return;
    const messages={NotAllowedError:'Camera access was not allowed. Mouse controls still work.',NotFoundError:'No camera was found. Connect one or use the mouse.',NotReadableError:'The camera is busy or unavailable. Close another camera preview and try again.'};
    stopCamera('Camera is off');toast(messages[error.name]||String(error.message).slice(0,230),true);
  }
}

async function scheduleInference(now) {
  const video=$('camera-video');
  if(!media||!workerLoaded||!worker||inFlightFrame||video.readyState<2||video.currentTime===lastCameraFrame||now-lastInference<1000/12)return;
  const generation=cameraGeneration;
  inFlightFrame=true;lastCameraFrame=video.currentTime;lastInference=now;
  let frame=null;
  try {
    frame=await createImageBitmap(video);
    if(generation!==cameraGeneration||!worker){frame.close();return;}
    worker.postMessage({type:'frame',frame,timestamp:now},[frame]);
  } catch {frame?.close();if(generation===cameraGeneration){inFlightFrame=false;stopCamera('Camera frame unavailable');toast('This browser could not provide camera frames. Mouse controls remain available.',true);}}
}

function applyHands(landmarks,timestamp) {
  if(!media || !Array.isArray(landmarks))return;
  handsSeen=Math.min(2,landmarks.length);cameraUI();
  const video=$('camera-video'),d=Math.max(video.videoWidth,video.videoHeight)||640;
  const corrected=landmarks.slice(0,2).map(hand=>hand.map(p=>({x:.5+(p.x-.5)*video.videoWidth/d,y:.5+(p.y-.5)*video.videoHeight/d,z:p.z*video.videoWidth/d})));
  const action=gestures.update(corrected,timestamp);lastGesture=action.mode;
  if(action.mode==='rotate' && state) update({view:{yaw:state.view.yaw-action.dx*5,pitch:THREE.MathUtils.clamp(state.view.pitch+action.dy*4,-1.4,1.4)}});
  if(action.mode==='zoom' && state)update({view:{zoom:THREE.MathUtils.clamp(state.view.zoom*action.zoomFactor,.6,2.5)}});
  $('gesture-status').textContent=action.mode==='rotate'?'PINCH · ROTATING':action.mode==='zoom'?'TWO PINCHES · ZOOMING':handsSeen?'Release to hold · Pinch to move':'Show a hand to begin';
  const canvas=$('hand-overlay'),context=canvas.getContext('2d');
  canvas.width=video.videoWidth||640;canvas.height=video.videoHeight||480;
  context.clearRect(0,0,canvas.width,canvas.height);context.lineWidth=2;context.strokeStyle='#85e5d4';
  for(const hand of landmarks.slice(0,2)) {
    if(hand.length!==21)continue;
    context.beginPath();for(const [a,b] of handLinks){context.moveTo((1-hand[a].x)*canvas.width,hand[a].y*canvas.height);context.lineTo((1-hand[b].x)*canvas.width,hand[b].y*canvas.height);}context.stroke();
    hand.forEach((p,index)=>{context.beginPath();context.arc((1-p.x)*canvas.width,p.y*canvas.height,index===4||index===8?4:2.3,0,Math.PI*2);context.fillStyle=index===4||index===8?'#f4ce91':'#c7fff0';context.fill();});
  }
}

document.querySelectorAll('[data-scene]').forEach(button=>button.addEventListener('click',()=>update({scene:button.dataset.scene})));
$('toggle-animation').addEventListener('click',()=>{if(state)update({paused:!state.paused});});
$('reset-view').addEventListener('click',()=>{phase=0;simYears=0;update({view:{yaw:.35,pitch:.25,zoom:1}});});
$('zoom-in').addEventListener('click',()=>{if(state)update({view:{zoom:Math.min(2.5,state.view.zoom*1.15)}});});
$('zoom-out').addEventListener('click',()=>{if(state)update({view:{zoom:Math.max(.6,state.view.zoom/1.15)}});});
$('fullscreen').addEventListener('click',async()=>{try{if(document.fullscreenElement)await document.exitFullscreen();else await $('stage').requestFullscreen();}catch{toast('Fullscreen is unavailable in this browser window.',true);}});
$('camera-select').addEventListener('change',()=>{
  const id=selectedCameraId();
  if(id)localStorage.setItem(CAMERA_PREF_KEY,id); else localStorage.removeItem(CAMERA_PREF_KEY);
  if(media||cameraStarting||worker){stopCamera('Camera changed. Enable hand control to start the selected camera.');}
});
$('refresh-cameras').addEventListener('click',async()=>{
  try {const devices=await refreshCameras();toast(devices.length?`Found ${devices.length} camera device${devices.length===1?'':'s'}.`:'No camera devices were listed.');}
  catch(error){toast('Could not list cameras: '+String(error?.message||error).slice(0,180),true);}
});
navigator.mediaDevices?.addEventListener?.('devicechange',()=>refreshCameras().catch(()=>{}));
refreshCameras().catch(()=>{});
$('enable-camera').addEventListener('click',()=>{if(media||cameraStarting||worker)stopCamera();else startCamera();});
$('export-scene').addEventListener('click',()=>{
  if(!state)return;
  const record={format:'mark-spatial-lab-scene-v1',exported_at:new Date().toISOString(),state:clone(state),observation:{elapsed_model_years:state.scene==='orbit'?simYears:null,animation_phase:phase},note:'Data-only scene record; not experimental evidence. Camera frames and hand landmarks are not included.'};
  const url=URL.createObjectURL(new Blob([JSON.stringify(record,null,2)+'\n'],{type:'application/json'}));
  const a=document.createElement('a');a.href=url;a.download='jarvis-lab-'+state.scene+'-'+Date.now()+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);toast('Scene parameters exported as JSON.');
});
document.addEventListener('visibilitychange',()=>{if(document.hidden&&(media||cameraStarting||worker))stopCamera('Camera paused while this tab is hidden.');});
window.addEventListener('pagehide',()=>{stopCamera();stopped=true;clearTimeout(flushTimer);renderer?.dispose();});
window.addEventListener('pageshow',event=>{if(event.persisted) location.reload();});

setupScene();
await poll();
if(state) syncUI();
requestAnimationFrame(draw);
