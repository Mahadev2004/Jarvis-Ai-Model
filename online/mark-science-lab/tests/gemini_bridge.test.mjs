import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'node:http';
import { scienceFunctionDeclarations, dispatchScienceFunction } from '../mark_science_gemini.mjs';

test('Gemini declarations include all ten approved lab tools', () => {
  assert.equal(scienceFunctionDeclarations.length, 10);
  assert.ok(scienceFunctionDeclarations.some(x=>x.name==='lab_set_parameter'));
  assert.ok(!scienceFunctionDeclarations.some(x=>x.name==='execute_shell'));
});

test('Node Gemini bridge checks status, dispatches and waits for acknowledgement', async t => {
  let lastIntent, writes=0;
  const server=createServer(async(req,res)=>{
    const parts=[]; for await(const part of req) parts.push(part);
    if(req.method==='POST') writes++;
    let data;
    switch(req.url){
      case '/api/mark/status': data={browser_connected:true, state:{module:'physics'}};break;
      case '/api/mark/catalog': data={parameter_limits:{physics:{gravity:[1,20]}}};break;
      case '/api/mark/execute':
        lastIntent=JSON.parse(Buffer.concat(parts).toString('utf8')).intent;
        data={accepted:true,event:{id:42}};break;
      case '/api/mark/result?event_id=42': data={id:42,status:'applied',state:{module:'astronomy',parameters:{starMass:1.3}}};break;
      case '/api/runs?limit=20': data={runs:[]};break;
      default: data={error:'unknown'};res.statusCode=404;
    }
    res.setHeader('Content-Type','application/json');res.end(JSON.stringify(data));
  });
  await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve));
  t.after(()=>new Promise(resolve=>server.close(resolve)));
  process.env.MARK_LAB_URL=`http://127.0.0.1:${server.address().port}`;
  t.after(()=>delete process.env.MARK_LAB_URL);
  const status=await dispatchScienceFunction('lab_status');
  assert.equal(status.ok,true);
  assert.equal(status.result.browser_connected,true);
  assert.deepEqual(status.result.parameter_limits.physics.gravity,[1,20]);
  const changed=await dispatchScienceFunction('lab_set_parameter',{module:'astronomy',parameter:'starMass',value:1.3});
  assert.equal(changed.ok,true);
  assert.deepEqual(lastIntent,{action:'set_parameter',module:'astronomy',parameter:'starMass',value:1.3});
  assert.equal(changed.result.status,'applied');
  const before=writes;
  const invalid=await dispatchScienceFunction('lab_quantum_gate',{gate:'EXEC'});
  assert.equal(invalid.ok,false);
  assert.equal(writes,before);
  const unknown=await dispatchScienceFunction('run_python',{code:'print(1)'});
  assert.equal(unknown.ok,false);
  assert.equal(writes,before);
});
