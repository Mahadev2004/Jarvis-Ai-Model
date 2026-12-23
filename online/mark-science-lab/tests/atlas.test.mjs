import test from 'node:test';
import assert from 'node:assert/strict';
import {Hands,pose} from '../web/hands.js';
import {lorenz,metric,model} from '../web/universe.js';
function hand(kind,x=.5){
 const h=Array.from({length:21},()=>({x,y:.55,z:0}));
 h[0].y=.79;
 h[4]={x:x-.13,y:kind==='thumb'?.23:.52,z:0};
 const digits={fist:0,point:1,two:2,palm:4,thumb:0,pinch:1}[kind];
 for(let j=0;j<4;j++){
  h[8+j*4].y=j<digits?.23:.62;h[6+j*4].y=.45
 }
 if(kind==='pinch')h[4]={...h[8]};
 return h
}
for(const name of ['palm','fist','thumb','two']){
 test('hold once and release '+name,()=>{
  let r=new Hands(),frames=[hand(name)];
  assert.equal(pose(frames[0]),name);
  let events=[];
  for(let t=0;t<1200;t+=75)events.push(r.update(frames,t).mode);
  assert.deepEqual(events.filter(x=>x!=='idle'),[name]);
  assert.equal(r.update([],1250).mode,'idle')
 })
}
test('swipe either direction without palm firing',()=>{
 for(let d of [-1,1]){
  let r=new Hands();r.update([hand('palm')],0);
  assert.equal(r.update([hand('palm',.5+d*.23)],130).mode,d===1?'left':'right');
  assert.equal(r.update([hand('palm',.5+d*.23)],310).mode,'idle')
 }
});
test('point then pinch drags, tracking loss clears drag',()=>{
 const r=new Hands();assert.equal(r.update([hand('point')],0).mode,'point');
 assert.equal(r.update([hand('pinch')],60).mode,'drag');
 r.update([],120);
 assert.equal(r.update([hand('pinch')],180).mode,'rotate');
 assert.ok(r.update([hand('pinch',.56)],240).dx>0)
});
test('two hands zoom out and in, order independent',()=>{
 const r=new Hands();r.update([hand('pinch',.33),hand('pinch',.67)],0);
 const larger=r.update([hand('pinch',.72),hand('pinch',.28)],70);
 assert.equal(larger.mode,'zoom');assert.ok(larger.zoomFactor>1);
 assert.ok(r.update([hand('pinch',.36),hand('pinch',.64)],150).zoomFactor<1)
});
test('invalid input and delay clear state',()=>{
 const r=new Hands();assert.equal(r.update([[]],0).mode,'idle');
 assert.equal(r.update([hand('fist')],1000).mode,'idle');
 assert.equal(r.update([hand('fist')],2000).mode,'idle')
});
test('model invariants',()=>{
 assert.equal(metric(4,2,0),'2 boundary components');
 assert.equal(metric(2,10,0),'29.53 km horizon radius');
 assert.equal(metric(1,3,0),'E / E₁ = 9');
 const p=lorenz(28);assert.ok(p.flat().every(Number.isFinite));
 assert.ok(Math.abs(p[1][0]-1.012567)<.00001);
 assert.ok(lorenz(45).flat().every(Number.isFinite))
});
