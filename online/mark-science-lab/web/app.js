import { LABS, DEFAULTS, cloneDefaults, makePhysics, stepPhysics, physicsMetrics,
  dnaMetrics, cleanSequence, makeAstronomy, stepAstronomy, astronomyMetrics,
  makeQuantum, applyGate, qubitProbabilities, measureQubit, quantumMetrics, round } from './simulations.js';
import { fitCanvas, drawPhysics, drawDNA, drawAstronomy, drawQuantum, drawChart } from './visuals.js';

const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];
const escapeHtml = str => String(str).replace(/[&<>"']/g, char => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[char]));
const clamp = (n,a,b) => Math.max(a,Math.min(b,n));

const params = Object.fromEntries(Object.keys(LABS).map(lab => [lab,cloneDefaults(lab)]));
const models = {
  physics: makePhysics(params.physics),
  dna: { t:0 },
  astronomy: makeAstronomy(params.astronomy),
  quantum: makeQuantum(),
};
const cameras = {
  physics:{yaw:0,pitch:0,zoom:1},
  dna:{yaw:.56,pitch:.04,zoom:1},
  astronomy:{yaw:.33,pitch:1.07,zoom:1},
  quantum:{yaw:.66,pitch:.38,zoom:1},
};
const notes = {physics:'',dna:'',astronomy:'',quantum:''};
let currentLab='physics',playing=true,lastFrame=0,physicsAccumulator=0,lastDiagnostics=0;
let healthOK=false,toastTimer=null,externalCursor=0,externalPollInFlight=false;
const clientId = `lab_${crypto.randomUUID().replaceAll('-','')}`;
const moduleNode=$('#mainContent');
const chartCanvas=$('#chartCanvas');
const stageCanvas=$('#stageCanvas');

const meta = LABS[currentLab];
function formatTime(seconds) {
  const minutes=Math.floor(seconds/60),s=seconds%60;
  return `${String(minutes).padStart(2,'0')}:${s.toFixed(2).padStart(5,'0')}`;
}
function readClock(){
  if(currentLab==='physics')return models.physics.t;
  if(currentLab==='astronomy')return models.astronomy.t*365.25;
  if(currentLab==='dna')return models.dna.t;
  return models.quantum.t||0;
}
function showToast(message) {
  const node=$('#toast');node.textContent=message;node.classList.add('show');
  window.clearTimeout(toastTimer);toastTimer=window.setTimeout(()=>node.classList.remove('show'),3100);
}
function setPlaying(value) {
  playing=Boolean(value);
  $('#playPauseIcon use').setAttribute('href',playing?'#ico-pause':'#ico-play');
  $('#playPauseBtn').setAttribute('aria-label',playing?'Pause simulation':'Resume simulation');
  $('#simStatusText').textContent=playing?'SIMULATING':'PAUSED';
  $('.stage-status').classList.toggle('paused',!playing);
}
function resetModel(lab=currentLab) {
  if(lab==='physics'){models.physics=makePhysics(params.physics);physicsAccumulator=0;}
  if(lab==='astronomy')models.astronomy=makeAstronomy(params.astronomy);
  if(lab==='dna')models.dna={t:0};
  if(lab==='quantum'){models.quantum=makeQuantum();models.quantum.t=0;}
  lastDiagnostics=0;
  updateDiagnostics();
}
function setLab(lab) {
  if(!LABS[lab])return;
  notes[currentLab]=$('#notesField').value;
  currentLab=lab;
  const info=LABS[lab];
  $('#breadcrumbCurrent').textContent=info.name.replace(' Lab','');
  $('#labEyebrow').textContent=`${info.number} / ${info.eyebrow}`;
  $('#labTitle').innerHTML=`${escapeHtml(info.title)} <span class="title-star">✳</span>`;
  $('#labDescription').textContent=info.description;
  $('#modelAssumption').textContent=info.model;
  $('#vizTag').textContent=info.tag;
  $('#notesField').value=notes[lab];
  $('#notesField').dispatchEvent(new Event('input'));
  $('#stageViewport').classList.toggle('drag-enabled',lab!=='physics');
  $('#vizInteractionHint').textContent=lab==='physics'?'RK4 numerical integration': 'Drag to orbit · Scroll to zoom';
  $('#engineLabel').textContent=({physics:'RK4 INTEGRATOR',dna:'GEOMETRIC HELIX',astronomy:'LEAPFROG N-BODY',quantum:'STATE VECTOR'})[lab];
  const chartTitle={physics:'Angular displacement',dna:'Base composition',astronomy:'Orbital distance from Sun',quantum:'Measurement probabilities'};
  $('#chartTitle').textContent=chartTitle[lab];
  const legend={physics:[['Arm 1','violet'],['Arm 2','teal']],dna:[['A / T bases','teal'],['G / C bases','violet']],astronomy:[['Earth','blue'],['Mars','orange']],quantum:[['|0⟩','blue'],['|1⟩','violet']]};
  $('#chartLegend').innerHTML=legend[lab].map(([label,color])=>`<span><i class="legend-dot ${color}"></i>${escapeHtml(label)}</span>`).join('');
  for(const elem of $$('[data-lab]')) {
    elem.classList.toggle('active',elem.dataset.lab===lab);
    elem.setAttribute('aria-pressed',String(elem.dataset.lab===lab));
  }
  $('#sequenceField').classList.toggle('hidden',lab!=='dna');
  if(lab==='dna')$('#sequenceInput').value=params.dna.sequence;
  renderControls();renderQuickActions();updateDiagnostics();
}

function numberString(value,step){
  const decimals=step<.1?2:step<1?1:0;
  return Number(value).toFixed(decimals);
}
function renderControls(){
  const info=LABS[currentLab];
  const wrap=$('#parameterList');wrap.style.setProperty('--accent',info.accent);
  wrap.innerHTML=info.controls.map(item=>{
    const current=params[currentLab][item.key];
    const pct=(current-item.min)/(item.max-item.min)*100;
    return `<div class="param-item" data-param="${item.key}">
       <div class="param-heading"><label for="range-${item.key}">${escapeHtml(item.label)}</label>
       <div class="param-numeric"><input type="number" data-number="${item.key}" aria-label="${escapeHtml(item.label)}" min="${item.min}" max="${item.max}" step="${item.step}" value="${numberString(current,item.step)}"><span class="param-unit">${escapeHtml(item.unit)}</span></div></div>
       <input class="param-range" id="range-${item.key}" type="range" data-range="${item.key}" min="${item.min}" max="${item.max}" step="${item.step}" value="${current}" style="--progress:${pct}%">
       <div class="param-limits"><span>${numberString(item.min,item.step)} ${escapeHtml(item.unit)}</span><span>${numberString(item.max,item.step)} ${escapeHtml(item.unit)}</span></div></div>`;
  }).join('');
  wrap.querySelectorAll('[data-range]').forEach(el=>el.addEventListener('input',()=>updateParameter(el.dataset.range,Number(el.value))));
  wrap.querySelectorAll('[data-number]').forEach(el=>{
    el.addEventListener('change',()=>{if(el.value.trim())updateParameter(el.dataset.number,Number(el.value));else syncControl(el.dataset.number);});
  });
}
function syncControl(key){
  const control=LABS[currentLab].controls.find(c=>c.key===key);
  if(!control)return;
  const value=params[currentLab][key];
  const range=$(`[data-range="${key}"]`),num=$(`[data-number="${key}"]`);
  if(range){range.value=value;range.style.setProperty('--progress',`${100*(value-control.min)/(control.max-control.min)}%`);}
  if(num)num.value=numberString(value,control.step);
}
function updateParameter(key,value){
  const control=LABS[currentLab].controls.find(x=>x.key===key);
  if(!control || !Number.isFinite(value))return false;
  const next=clamp(value,control.min,control.max);
  params[currentLab][key]=next;
  syncControl(key);
  if(currentLab==='physics'||currentLab==='astronomy')resetModel();
  updateDiagnostics();
  return true;
}
function updateSequence(sequence){
  const clean=cleanSequence(sequence);
  params.dna.sequence=clean;
  $('#sequenceInput').value=clean;
  updateDiagnostics();
}
function preset(values){
  for(const [key,value] of Object.entries(values))params[currentLab][key]=value;
  renderControls();resetModel();showToast('Preset applied — simulation restarted');
}
function renderQuickActions(){
  const node=$('#quickActions');
  if(currentLab==='quantum'){
    node.innerHTML=`<div class="quick-title">APPLY QUANTUM GATES</div><div class="quick-row">${['H','X','Y','Z','S','T'].map(g=>`<button type="button" class="quick-action" data-gate="${g}">${g}</button>`).join('')}</div>
      <div class="quick-title" style="margin-top:18px">MEASUREMENT</div><div class="sample-row"><button type="button" class="quick-action" data-sample="yes">Sample ${params.quantum.shots} shots</button><button type="button" class="quick-action" data-reset-qubit="yes">Reset |0⟩</button></div><div class="quick-caption" id="gateHistory">Prepared state: |0⟩. Ideal, noiseless single-qubit gates.</div>`;
  } else {
    let presets=[];
    if(currentLab==='physics')presets=[['Gentle swing','gentle'],['Chaotic','chaos'],['Equal arms','equal']];
    if(currentLab==='dna')presets=[['Balanced','balanced'],['GC-rich','gc'],['AT-rich','at']];
    if(currentLab==='astronomy')presets=[['Circular','circular'],['Elliptical','elliptical'],['Heavy star','heavy']];
    node.innerHTML=`<div class="quick-title">QUICK PRESETS</div><div class="quick-row">${presets.map(([name,key])=>`<button type="button" class="quick-action" data-preset="${key}">${name}</button>`).join('')}</div>
      <div class="quick-caption">Presets create repeatable starting conditions. You can edit any parameter after selecting one.</div>`;
  }
}
function handlePreset(key){
  if(currentLab==='physics'){
    if(key==='gentle')preset({angle1:25,angle2:12,speed:1});
    if(key==='chaos')preset({angle1:127,angle2:61,speed:1});
    if(key==='equal')preset({length1:1,length2:1});
  } else if(currentLab==='astronomy'){
    if(key==='circular')preset({eccentricity:0});
    if(key==='elliptical')preset({eccentricity:.18});
    if(key==='heavy')preset({starMass:1.5});
  } else if(currentLab==='dna'){
    if(key==='balanced')updateSequence('ATGCTAGCGTACGATCGGTACGTTAGCG');
    if(key==='gc')updateSequence('GCGCGCCGGCGCGCCGCGGCGCGCCGCG');
    if(key==='at')updateSequence('ATATTAATATAATTATATATTAATATAT');
    showToast('DNA sequence preset applied');
  }
}
function applyQubitGate(gate){
  if(currentLab!=='quantum')setLab('quantum');
  applyGate(models.quantum,gate);
  updateDiagnostics();showToast(`${gate} gate applied`);
}
function sampleQubit(){
  const counts=measureQubit(models.quantum,params.quantum.shots);
  updateDiagnostics();showToast(`Sampled ${counts.shots} preparations: ${counts.zero} × |0⟩, ${counts.one} × |1⟩`);
  return counts;
}
function getMetrics(){
  switch(currentLab){
    case 'physics':return physicsMetrics(models.physics,params.physics);
    case 'dna':return dnaMetrics(params.dna);
    case 'astronomy':return astronomyMetrics(models.astronomy);
    case 'quantum':return quantumMetrics(models.quantum);
  }
}
function metric(label,value,unit=''){return {label,value,unit};}
function updateDiagnostics(){
  const m=getMetrics(),result=[];
  if(currentLab==='physics'){
    result.push(metric('UPPER ANGLE',round(m.angle1,1),'°'),metric('LOWER ANGLE',round(m.angle2,1),'°'),
      metric('TOTAL ENERGY',round(m.energy,2),'J'),metric('ENERGY DRIFT',round(m.drift,4),'%'));
    $('#vizMetricLabel').textContent='LOWER ARM ANGLE';$('#vizMetricValue').textContent=`${round(m.angle2,1)}°`;
    $('#metricFooter').textContent='Energy should stay almost constant in an ideal, undamped system.';
  } else if(currentLab==='dna'){
    result.push(metric('BASE PAIRS',String(m.length),'bp'),metric('GC CONTENT',round(m.gc,1),'%'),
      metric('HELIX TURNS',round(m.turns,2),'turns'),metric('HELIX HEIGHT',round(m.height,1),'Å'));
    $('#vizMetricLabel').textContent='GC COMPOSITION';$('#vizMetricValue').textContent=`${round(m.gc,1)}%`;
    $('#metricFooter').textContent='Geometry is schematic; it does not predict stability or atomic interactions.';
  } else if(currentLab==='astronomy'){
    result.push(metric('SIMULATED TIME',round(m.days,1),'days'),metric('EARTH DISTANCE',round(m.earthAU,3),'AU'),
      metric('MARS DISTANCE',round(m.marsAU,3),'AU'),metric('ENERGY DRIFT',round(m.drift,4),'%'));
    $('#vizMetricLabel').textContent='EARTH TO SUN';$('#vizMetricValue').textContent=`${round(m.earthAU,3)} AU`;
    $('#metricFooter').textContent='Initial orbit model is approximate; distances are not live positions.';
  } else if(currentLab==='quantum'){
    result.push(metric('P( |0⟩ )',round(m.p0*100,1),'%'),metric('P( |1⟩ )',round(m.p1*100,1),'%'),
      metric('BLOCH Z',round(m.z,3),''),metric('GATES APPLIED',String(m.appliedGates),''));
    $('#vizMetricLabel').textContent='STATE PROBABILITY |0⟩';$('#vizMetricValue').textContent=`${round(m.p0*100,1)}%`;
    $('#metricFooter').textContent='Measurements sample repeatedly prepared copies; the displayed state does not collapse.';
    const history=$('#gateHistory');
    if(history)history.textContent=models.quantum.gates.length?`Gate history: |0⟩ → ${models.quantum.gates.join(' → ')}`:'Prepared state: |0⟩. Ideal, noiseless single-qubit gates.';
    const sampleBtn=$('[data-sample]');if(sampleBtn)sampleBtn.textContent=`Sample ${params.quantum.shots} shots`;
  }
  $('#metricGrid').innerHTML=result.map(item=>`<div class="metric"><div class="metric-name">${escapeHtml(item.label)}</div><div class="metric-value">${escapeHtml(item.value)}<span class="metric-unit">${escapeHtml(item.unit)}</span></div></div>`).join('');
  const clock=readClock();
  $('#elapsedTime').textContent=currentLab==='astronomy'?`${round(clock,1)} d`:formatTime(clock);
  const chartView=fitCanvas(chartCanvas);
  drawChart(chartView,currentLab,params[currentLab],models[currentLab]);
}

function exportRun(){
  const payload={
    format:'mark-science-lab/experiment-v1',exportedAt:new Date().toISOString(),
    module:currentLab,model:LABS[currentLab].model,parameters:structuredClone(params[currentLab]),
    metrics:getMetrics(),notes:$('#notesField').value,
    observations:models[currentLab].samples||null,
    quantumState:currentLab==='quantum'?models.quantum.vector:null,
    units:currentLab==='astronomy'?{length:'AU',time:'years',mass:'solar masses'}:
      currentLab==='physics'?{length:'m',time:'s',gravity:'m/s^2',angle:'degrees'}:null,
  };
  const blob=new Blob([JSON.stringify(payload,null,2)],{type:'application/json'});
  const url=URL.createObjectURL(blob);
  const a=document.createElement('a');a.href=url;a.download=`jarvis-lab-${currentLab}-${new Date().toISOString().slice(0,10)}.json`;
  document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
  showToast('Experiment data exported as JSON');
}
async function saveRun(){
  try{
    notes[currentLab]=$('#notesField').value;
    const payload={module:currentLab,name:`${LABS[currentLab].title} · ${new Date().toLocaleString()}`,
      parameters:structuredClone(params[currentLab]),metrics:getMetrics(),notes:notes[currentLab]};
    const response=await fetch('/api/runs',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    const data=await response.json();if(!response.ok)throw Error(data.error||'Unable to save run');
    showToast(`Saved experiment #${data.run.id} to your local workspace`);
    await refreshRunCount();
    return data.run;
  }catch(error){showToast(`Save failed: ${error.message}`);return false;}
}
async function refreshRunCount(){
  try{
    const result=await fetch('/api/runs?limit=100');if(!result.ok)throw Error('Unable to load runs');
    const json=await result.json();$('#savedCount').textContent=json.runs.length;
    return json.runs;
  }catch(error){return [];}
}
function restoreRun(run){
  if(!LABS[run.module])return;
  const next=cloneDefaults(run.module);
  for(const control of LABS[run.module].controls){
    const saved=run.parameters?.[control.key];
    if(typeof saved==='number' && Number.isFinite(saved))next[control.key]=clamp(saved,control.min,control.max);
  }
  if(run.module==='dna')next.sequence=cleanSequence(run.parameters?.sequence??next.sequence);
  const target=run.module;
  params[target]=next;
  // First record whatever the current editor contains. Then switch and restore saved notes.
  notes[currentLab]=$('#notesField').value;
  setLab(target);
  notes[target]=run.notes||'';
  resetModel(target);
  $('#notesField').value=notes[target];
  $('#notesField').dispatchEvent(new Event('input'));
  closeDrawer();showToast(`Loaded experiment #${run.id} — parameters restored`);
}
async function listSaved(){
  const list=$('#savedList');list.innerHTML='<div class="saved-empty"><p>Loading your local experiment history…</p></div>';
  try{
    const response=await fetch('/api/runs?limit=100');if(!response.ok)throw Error('Could not load experiments');
    const data=await response.json();const runs=data.runs;$('#savedCount').textContent=runs.length;
    if(!runs.length){list.innerHTML='<div class="saved-empty"><h3>No experiments yet</h3><p>Run a simulation and select <strong>Save run</strong> to keep its parameters, metrics and notes.</p></div>';return;}
    list.innerHTML=runs.map(run=>`<article class="saved-entry" data-id="${run.id}"><div class="saved-entry-top"><div><span class="saved-module">${escapeHtml(run.module.toUpperCase())} / RUN ${run.id}</span><h3>${escapeHtml(run.name)}</h3><span class="saved-date">${escapeHtml(new Date(run.created_at).toLocaleString())}</span></div></div>${run.notes?`<p class="saved-note">${escapeHtml(run.notes)}</p>`:''}<div class="saved-buttons"><button type="button" data-restore="${run.id}">Load parameters</button><button class="delete-btn" type="button" data-delete="${run.id}">Delete</button></div></article>`).join('');
    list.querySelectorAll('[data-restore]').forEach(button=>button.addEventListener('click',()=>{
      const run=runs.find(x=>x.id===Number(button.dataset.restore));if(run)restoreRun(run);
    }));
    list.querySelectorAll('[data-delete]').forEach(button=>button.addEventListener('click',async()=>{
      if(!await visionDialog('Delete this saved run? This cannot be undone.'))return;
      const res=await fetch(`/api/runs/${button.dataset.delete}`,{method:'DELETE'});
      if(res.ok){showToast('Saved run deleted');listSaved();}else showToast('Delete failed');
    }));
  }catch(error){list.innerHTML=`<div class="saved-empty"><h3>History unavailable</h3><p>${escapeHtml(error.message)}</p></div>`;}
}
function openDrawer(which){
  closeDrawer();$('#overlay').classList.remove('hidden');$('#overlay').setAttribute('aria-hidden','false');
  (which==='saved'?$('#savedDrawer'):$('#markDrawer')).classList.remove('hidden');
  document.body.style.overflow='hidden';
  if(which==='saved')listSaved(); else setTimeout(()=>$('#markInput').focus(),80);
}
function closeDrawer(){
  $('#overlay').classList.add('hidden');$('#overlay').setAttribute('aria-hidden','true');
  $('#savedDrawer').classList.add('hidden');$('#markDrawer').classList.add('hidden');
  document.body.style.overflow='';
}
function postChatMessage(speaker,message){
  const div=document.createElement('div');div.className='chat-message '+(speaker==='you'?'from-you':'from-mark');
  const label=document.createElement('span');label.className='chat-speaker';label.textContent=speaker==='you'?'YOU':'JARVIS LAB CONTROLLER';
  const p=document.createElement('p');p.textContent=message;
  div.append(label,p);$('#chatStream').append(div);
  $('#chatStream').scrollTop=$('#chatStream').scrollHeight;
}
function liveSnapshot(){
  return {module:currentLab,playing,parameters:structuredClone(params[currentLab]),metrics:getMetrics()};
}
async function reportLiveState(){
  if(!healthOK)return;
  const response=await fetch('/api/mark/state',{method:'POST',headers:{'Content-Type':'application/json'},
    body:JSON.stringify({client_id:clientId,state:liveSnapshot()})});
  if(!response.ok)throw Error('Could not register browser state');
}
async function applyIntent(intent){
  window.dispatchEvent(new Event("workbench"));
  let extra='',details={};
  switch(intent.action){
    case 'select_module':setLab(intent.module);break;
    case 'set_parameter':{
      if(intent.module&&intent.module!==currentLab)setLab(intent.module);
      const ctrl=LABS[currentLab].controls.find(x=>x.key===intent.parameter);
      if(!ctrl)throw Error(`Unsupported parameter ${intent.parameter}`);
      if(!updateParameter(intent.parameter,intent.value))throw Error('Parameter update failed');
      if(intent.value<ctrl.min||intent.value>ctrl.max)extra=` Value limited to supported range ${ctrl.min}–${ctrl.max}.`;
      break;
    }
    case 'set_sequence':setLab('dna');updateSequence(intent.sequence);break;
    case 'reset':resetModel();break;
    case 'play':setPlaying(true);break;
    case 'pause':setPlaying(false);break;
    case 'save':{
      const saved=await saveRun();
      if(!saved)throw Error('Experiment save did not succeed');
      details={saved_run:saved};
      break;
    }
    case 'apply_gate':applyQubitGate(intent.gate);break;
    case 'measure':{
      if(currentLab!=='quantum')setLab('quantum');
      details={counts:sampleQubit()};break;
    }
    default:throw Error(`Unsupported action ${intent.action}`);
  }
  return {extra,details};
}
async function runCommand(command){
  if(!command.trim())return;
  postChatMessage('you',command);
  try{
    const res=await fetch('/api/mark/command',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({command,current_module:currentLab})});
    const response=await res.json();if(!res.ok)throw Error(response.error||'Command service unavailable');
    if(response.action==='help'||response.action==='unrecognized'||response.action==='error'){
      postChatMessage('mark',response.message);return;
    }
    const applied=await applyIntent(response);
    postChatMessage('mark',response.message+applied.extra);
  }catch(error){postChatMessage('mark',`Local command error: ${error.message}`);}
}
async function pollExternalCommands(){
  if(!healthOK||externalPollInFlight)return;
  externalPollInFlight=true;
  try{
    const res=await fetch(`/api/mark/events?after=${externalCursor}&client_id=${encodeURIComponent(clientId)}`,{cache:'no-store'});
    if(!res.ok)throw Error('Unable to read command events');
    const data=await res.json();
    for(const event of data.events){
      // Acknowledge each action only after it was actually applied in this tab.
      let ok=true,details={},extra='',error='';
      try{
        const applied=await applyIntent(event.intent);
        details=applied.details;extra=applied.extra;
        if(!$('#markDrawer').classList.contains('hidden'))
          postChatMessage('mark',`External JARVIS request: ${event.command}. ${event.intent.message}${extra}`);
        showToast(`JARVIS bridge: ${event.intent.message}${extra}`);
      }catch(err){ok=false;error=err.message;showToast(`JARVIS bridge error: ${error}`);}
      try{
        await fetch('/api/mark/ack',{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({event_id:event.id,client_id:clientId,ok,state:liveSnapshot(),details,error})});
      }catch(err){/* Action might have executed; caller will receive unconfirmed. */}
      externalCursor=event.id;
    }
    externalCursor=Math.max(externalCursor,data.latest);
  }catch(error){/* Reconnection occurs on next poll. */}
  finally{externalPollInFlight=false;}
}
async function checkServer(){
  try{
    const response=await fetch('/api/health');const data=await response.json();
    healthOK=response.ok&&data.ok;
    externalCursor=data.last_command_id||0;
    $('#sideEngineStatus').textContent=healthOK?'Active · on your device':'Unavailable';
    $('.connection-pill span:last-child').textContent=healthOK?'LOCAL WORKSPACE':'ENGINE DISCONNECTED';
    if(healthOK){await reportLiveState();refreshRunCount();}
  }catch(error){
    healthOK=false;
    $('#sideEngineStatus').textContent='Connection failed';
    $('.connection-pill span:last-child').textContent='ENGINE DISCONNECTED';
  }
}

// UI listeners
$$('[data-lab]').forEach(elem=>elem.addEventListener('click',()=>setLab(elem.dataset.lab)));
$('#navOverview').addEventListener('click',()=>window.scrollTo({top:0,behavior:'smooth'}));
$('#navSaved').addEventListener('click',()=>openDrawer('saved'));
$('#navMark').addEventListener('click',()=>openDrawer('mark'));
$('#headerMark').addEventListener('click',()=>openDrawer('mark'));
$('#saveBtn').addEventListener('click',saveRun);
$('#exportBtn').addEventListener('click',exportRun);
$('#playPauseBtn').addEventListener('click',()=>setPlaying(!playing));
$('#resetBtn').addEventListener('click',()=>{resetModel();showToast('Simulation reset to its initial conditions');});
$('#defaultsBtn').addEventListener('click',()=>{params[currentLab]=cloneDefaults(currentLab);if(currentLab==='dna')$('#sequenceInput').value=params.dna.sequence;renderControls();resetModel();showToast('Default parameters restored');});
$('#notesField').addEventListener('input',()=>{
  notes[currentLab]=$('#notesField').value;$('#noteCharCount').textContent=`${$('#notesField').value.length} characters`;
});
$('#sequenceInput').addEventListener('input',event=>updateSequence(event.target.value));
$('#quickActions').addEventListener('click',event=>{
  const button=event.target.closest('button');if(!button)return;
  if(button.dataset.preset)handlePreset(button.dataset.preset);
  if(button.dataset.gate)applyQubitGate(button.dataset.gate);
  if(button.dataset.sample)sampleQubit();
  if(button.dataset.resetQubit){resetModel('quantum');showToast('Quantum state reset to |0⟩');}
});
$('#overlay').addEventListener('click',closeDrawer);
$$('[data-close]').forEach(elem=>elem.addEventListener('click',closeDrawer));
document.addEventListener('keydown',event=>{if(event.key==='Escape')closeDrawer();});
$('#markForm').addEventListener('submit',event=>{event.preventDefault();const input=$('#markInput');const message=input.value.trim();input.value='';runCommand(message);});
$$('[data-example]').forEach(button=>button.addEventListener('click',()=>{
  const example=button.dataset.example;
  // Changing gravity only works from the physics lab.
  runCommand(example);
}));

// Camera orbit and zoom. Physics intentionally uses fixed planar axes.
let pointer=null;
const viewport=$('#stageViewport');
viewport.addEventListener('pointerdown',event=>{
  if(currentLab==='physics'||event.button!==0)return;
  pointer={id:event.pointerId,x:event.clientX,y:event.clientY};
  viewport.setPointerCapture(event.pointerId);viewport.classList.add('is-dragging');
});
viewport.addEventListener('pointermove',event=>{
  if(!pointer||event.pointerId!==pointer.id)return;
  const cam=cameras[currentLab];
  cam.yaw+=(event.clientX-pointer.x)*.012;
  cam.pitch=clamp(cam.pitch+(event.clientY-pointer.y)*.009,-1.3,1.48);
  pointer.x=event.clientX;pointer.y=event.clientY;
});
function releasePointer(){pointer=null;viewport.classList.remove('is-dragging');}
viewport.addEventListener('pointerup',releasePointer);
viewport.addEventListener('pointercancel',releasePointer);
viewport.addEventListener('wheel',event=>{
  if(currentLab==='physics')return;
  event.preventDefault();cameras[currentLab].zoom=clamp(cameras[currentLab].zoom*(event.deltaY>0?.92:1.08),.55,1.9);
},{passive:false});

function animationLoop(timestamp){
  if(!document.getElementById("atlas").hidden){lastFrame=0;requestAnimationFrame(animationLoop);return;}
  const dt=lastFrame?Math.min((timestamp-lastFrame)/1000,.05):0;
  lastFrame=timestamp;
  if(playing && dt>0){
    if(currentLab==='physics'){
      physicsAccumulator+=dt*params.physics.speed;
      const step=1/180;let iterations=0;
      while(physicsAccumulator>=step&&iterations<45){stepPhysics(models.physics,params.physics,step);physicsAccumulator-=step;iterations++;}
      if(iterations===45)physicsAccumulator=0;
    } else if(currentLab==='astronomy'){
      const years=dt*params.astronomy.daysPerSecond/365.25;
      const subdivisions=Math.ceil(years/.0017);
      for(let i=0;i<subdivisions;i++)stepAstronomy(models.astronomy,years/subdivisions);
    } else if(currentLab==='dna')models.dna.t+=dt;
    else if(currentLab==='quantum'){models.quantum.t=(models.quantum.t||0)+dt;cameras.quantum.yaw+=dt*.047;}
  }
  const v=fitCanvas(stageCanvas),cam=cameras[currentLab];
  if(currentLab==='physics')drawPhysics(v,params.physics,models.physics);
  if(currentLab==='dna')drawDNA(v,params.dna,models.dna.t,cam);
  if(currentLab==='astronomy')drawAstronomy(v,models.astronomy,cam);
  if(currentLab==='quantum')drawQuantum(v,models.quantum,cam,models.quantum.t||0);
  if(timestamp-lastDiagnostics>130){updateDiagnostics();lastDiagnostics=timestamp;}
  requestAnimationFrame(animationLoop);
}
setLab('physics');setPlaying(true);checkServer();setInterval(pollExternalCommands,650);setInterval(()=>reportLiveState().catch(()=>{}),1000);requestAnimationFrame(animationLoop);

import './atlas.js';

function visionDialog(message){
  return new Promise(resolve=>{
    const box=document.createElement('dialog'),copy=document.createElement('div'),buttons=document.createElement('div');
    copy.textContent=message;buttons.className='jarvis-choice';
    const choices=[['Cancel','no'],['Delete','yes']];
    for(const [label,value] of choices){
      const b=document.createElement('button');b.type='button';b.textContent=label;
      b.onclick=()=>box.close(value);buttons.append(b);
    }
    box.append(copy,buttons);document.body.append(box);
    box.addEventListener('close',()=>{box.remove();resolve(box.returnValue==='yes')},{once:true});
    box.showModal();
  });
}
