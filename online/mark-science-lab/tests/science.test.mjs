import test from 'node:test';
import assert from 'node:assert/strict';
import {
  cloneDefaults, makePhysics, stepPhysics, physicsEnergy, physicsMetrics,
  cleanSequence, complement, dnaMetrics,
  makeAstronomy, stepAstronomy, astronomyMetrics,
  makeQuantum, applyGate, qubitProbabilities, blochVector, measureQubit,
} from '../web/simulations.js';

const close=(actual,expected,tolerance=1e-6)=>assert.ok(Math.abs(actual-expected)<tolerance,`${actual} != ${expected}`);

test('physical pendulum preserves energy over 15 simulated seconds',()=>{
  const params=cloneDefaults('physics');
  const state=makePhysics(params);
  for(let i=0;i<15*180;i++)stepPhysics(state,params,1/180);
  const metrics=physicsMetrics(state,params);
  assert.ok(Math.abs(metrics.drift)<.05,`energy drift was ${metrics.drift}%`);
  assert.ok(state.samples.length>50);
  assert.ok(state.trail.length>100);
});

test('DNA sequence normalization, Watson-Crick complements, and GC fraction',()=>{
  assert.equal(cleanSequence('at GC- N123?!'), 'ATGC');
  assert.equal(complement('A'),'T');
  assert.equal(complement('C'),'G');
  const m=dnaMetrics({...cloneDefaults('dna'),sequence:'AATGCC'});
  assert.equal(m.length,6);
  close(m.gc,50);
  close(m.height,5*3.4);
});

test('astronomical integrator retains near-circular orbit and conserves energy',()=>{
  const params={...cloneDefaults('astronomy'),eccentricity:0};
  const state=makeAstronomy(params);
  for(let i=0;i<900;i++)stepAstronomy(state,.001);
  const m=astronomyMetrics(state);
  assert.ok(Math.abs(m.earthAU-1)<.025,`Earth distance ${m.earthAU}`);
  assert.ok(Math.abs(m.drift)<.1,`energy drift ${m.drift}`);
  assert.ok(state.samples.length>20);
});

test('Hadamard, Pauli X, phase, and inverse action maintain normalized quantum state',()=>{
  const qubit=makeQuantum();
  applyGate(qubit,'H');
  close(qubitProbabilities(qubit).zero,.5);
  close(blochVector(qubit)[0],1);
  applyGate(qubit,'H');
  close(qubitProbabilities(qubit).zero,1);
  applyGate(qubit,'X');
  close(qubitProbabilities(qubit).one,1);
  applyGate(qubit,'S');
  close(qubitProbabilities(qubit).one,1);
  close(Math.hypot(...qubit.vector),1);
});

test('quantum measurement uses Born probabilities and known RNG',()=>{
  const qubit=makeQuantum();
  applyGate(qubit,'H');
  const inputs=[0.05,.95,.18,.76];let i=0;
  assert.deepEqual(measureQubit(qubit,4,()=>inputs[i++]),{zero:2,one:2,shots:4});
  close(qubitProbabilities(qubit).zero,.5); // Sampling preparations does not collapse visible state.
});
