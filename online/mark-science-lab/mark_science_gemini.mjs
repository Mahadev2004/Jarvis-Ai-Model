/** Gemini tool adapter for Node.js MARK runtimes (Node 20+).
 * Import it in MARK's EXISTING Gemini agent. It does not call Gemini itself.
 * Requests are restricted to the local Science Lab and approved actions.
 */

export const scienceFunctionDeclarations = [
  {name: 'lab_status', description: 'Read live Science Lab status, experiment metrics, parameter limits and dashboard connection.', parameters: {type:'object',properties:{}}},
  {name: 'lab_select', description: 'Open a Science Lab module in the connected dashboard.', parameters:{type:'object',properties:{module:{type:'string',enum:['physics','dna','astronomy','quantum']}},required:['module']}},
  {name: 'lab_set_parameter', description: 'Set a numeric Science Lab parameter. Call lab_status first to learn permitted keys and ranges.', parameters:{type:'object',properties:{module:{type:'string',enum:['physics','dna','astronomy','quantum']},parameter:{type:'string'},value:{type:'number'}},required:['module','parameter','value']}},
  {name: 'lab_set_dna_sequence', description: 'Set a schematic DNA viewer sequence (1-128 A/C/G/T bases; not biological editing).', parameters:{type:'object',properties:{sequence:{type:'string'}},required:['sequence']}},
  {name: 'lab_playback', description: 'Play, pause or reset the current simulation.', parameters:{type:'object',properties:{action:{type:'string',enum:['play','pause','reset']}},required:['action']}},
  {name: 'lab_quantum_gate', description: 'Apply an ideal single-qubit gate in the Quantum Lab.', parameters:{type:'object',properties:{gate:{type:'string',enum:['H','X','Y','Z','S','T']}},required:['gate']}},
  {name: 'lab_quantum_measure', description: 'Sample the ideal Quantum Lab state with the current shots value.', parameters:{type:'object',properties:{}}},
  {name: 'lab_save_experiment', description: 'Save the current browser experiment as a snapshot in local SQLite.', parameters:{type:'object',properties:{}}},
  {name: 'lab_list_experiments', description: 'List locally saved Science Lab experiment snapshots.', parameters:{type:'object',properties:{limit:{type:'integer',minimum:1,maximum:100}}}},
  {name: 'lab_get_experiment', description: 'Read a saved experiment by numeric ID.', parameters:{type:'object',properties:{run_id:{type:'integer',minimum:1}},required:['run_id']}},
];
export const scienceToolNames = new Set(scienceFunctionDeclarations.map(t=>t.name));

function localBase() {
  const raw = process.env.MARK_LAB_URL || 'http://127.0.0.1:8765';
  let url;
  try { url = new URL(raw); } catch { throw new Error('Invalid MARK_LAB_URL'); }
  if (url.protocol !== 'http:' || !['127.0.0.1','localhost','[::1]'].includes(url.hostname)
      || !url.port || !/^\/$/.test(url.pathname) || url.username || url.password || url.search || url.hash) {
    throw new Error('MARK_LAB_URL must be http://127.0.0.1:<port> (loopback only)');
  }
  return url.origin;
}

async function request(method, path, payload) {
  const controller = new AbortController();
  const timeout = setTimeout(()=>controller.abort(), 3000);
  try {
    const response = await fetch(localBase() + path, {
      method, signal: controller.signal,
      headers: payload ? {'Content-Type':'application/json'} : {},
      body: payload ? JSON.stringify(payload) : undefined,
    });
    const result = await response.json();
    if (!response.ok) throw new Error(`Lab HTTP ${response.status}: ${result.error || 'Request failed'}`);
    return result;
  } finally { clearTimeout(timeout); }
}

const MODULES = new Set(['physics','dna','astronomy','quantum']);
const GATES = new Set(['H','X','Y','Z','S','T']);
const PLAYBACK = new Set(['play','pause','reset']);
const SHAPES = {
  lab_status:[], lab_select:['module'], lab_set_parameter:['module','parameter','value'],
  lab_set_dna_sequence:['sequence'], lab_playback:['action'], lab_quantum_gate:['gate'],
  lab_quantum_measure:[],lab_save_experiment:[],lab_list_experiments:['limit'],lab_get_experiment:['run_id'],
};
function assertArgs(name,args){
  if (!args || typeof args!=='object' || Array.isArray(args)) throw new Error('Arguments must be an object.');
  if (!Object.keys(args).every(key=>SHAPES[name].includes(key))) throw new Error('Unexpected argument');
  for (const required of scienceFunctionDeclarations.find(t=>t.name===name).parameters.required || []) {
    if (!(required in args)) throw new Error(`Missing argument: ${required}`);
  }
}
async function execute(intent){
  const accepted = await request('POST','/api/mark/execute',{intent});
  const id = accepted.event?.id;
  if (!Number.isInteger(id)) throw new Error('Server did not return an event ID');
  const deadline=Date.now()+7800;
  while (Date.now()<deadline){
    const receipt = await request('GET',`/api/mark/result?event_id=${id}`);
    if(receipt.status==='applied') return receipt;
    if(receipt.status==='failed'||receipt.status==='unconfirmed') throw new Error(`Event ${id}: ${receipt.message}`);
    await new Promise(resolve=>setTimeout(resolve,180));
  }
  throw new Error(`Event ${id} is unconfirmed: check the dashboard before retrying.`);
}

export async function dispatchScienceFunction(name,args={}) {
  if (!scienceToolNames.has(name)) return {ok:false,error:'Unknown Science Lab function'};
  try {
    assertArgs(name,args);
    if(name==='lab_status'){
      const [status,catalog]=await Promise.all([
        request('GET','/api/mark/status'), request('GET','/api/mark/catalog')]);
      return {ok:true,result:{...status,parameter_limits:catalog.parameter_limits,
        caution:'Educational simulations, not validated physical research results.'}};
    }
    if(name==='lab_list_experiments'){
      const limit=args.limit??20;
      if(!Number.isInteger(limit)||limit<1||limit>100) throw new Error('limit must be 1..100');
      return {ok:true,result:await request('GET',`/api/runs?limit=${limit}`)};
    }
    if(name==='lab_get_experiment'){
      if(!Number.isInteger(args.run_id)||args.run_id<=0) throw new Error('run_id must be a positive integer');
      return {ok:true,result:await request('GET',`/api/runs/${args.run_id}`)};
    }
    let intent;
    switch(name){
      case 'lab_select':
        if(!MODULES.has(args.module)) throw new Error('Invalid module');
        intent={action:'select_module',module:args.module}; break;
      case 'lab_set_parameter':
        if(!MODULES.has(args.module)||typeof args.parameter!=='string'||typeof args.value!=='number'||!Number.isFinite(args.value)) throw new Error('Invalid parameter');
        intent={action:'set_parameter',module:args.module,parameter:args.parameter,value:args.value}; break;
      case 'lab_set_dna_sequence':
        if(typeof args.sequence!=='string'||!/^[ACGT]{1,128}$/i.test(args.sequence)) throw new Error('Sequence must contain 1–128 A/C/G/T bases');
        intent={action:'set_sequence',sequence:args.sequence}; break;
      case 'lab_playback':
        if(!PLAYBACK.has(args.action)) throw new Error('Invalid playback action');
        intent={action:args.action}; break;
      case 'lab_quantum_gate':
        if(!GATES.has(args.gate)) throw new Error('Invalid quantum gate');
        intent={action:'apply_gate',gate:args.gate}; break;
      case 'lab_quantum_measure':intent={action:'measure'};break;
      case 'lab_save_experiment':intent={action:'save'};break;
    }
    return {ok:true,result:await execute(intent)};
  } catch(e) { return {ok:false,error:String(e?.message || e)}; }
}
