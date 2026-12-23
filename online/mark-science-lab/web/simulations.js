/** Dependency-free scientific models. Every module is intentionally scoped and documented. */
export const TAU = Math.PI * 2;
export const GRAVITATIONAL_AU = 4 * Math.PI * Math.PI; // AU^3 / (solar mass · year^2)
export const DEFAULTS = Object.freeze({
  physics: { gravity: 9.81, length1: 1.15, length2: 0.96, mass1: 1.0, mass2: 1.0, angle1: 127, angle2: 61, speed: 1 },
  dna: { sequence: 'ATGCTAGCGTACGATCGGTACGTTAGCG', pitch: 10.5, rise: 3.4, spin: 0.28 },
  astronomy: { starMass: 1.0, eccentricity: 0.04, daysPerSecond: 35 },
  quantum: { shots: 512 },
});

export const LABS = {
  physics: {
    number: '01', name: 'Physics Lab', title: 'Double pendulum',
    eyebrow: 'CLASSICAL MECHANICS', icon: 'physics', tag: 'NONLINEAR DYNAMICS',
    description: 'Explore chaotic motion in a coupled two-body pendulum with fourth-order Runge–Kutta integration.',
    model: 'Ideal planar double pendulum · point masses · no damping',
    accent: '#b5a5ff',
    controls: [
      { key: 'gravity', label: 'Gravity', min: 1, max: 20, step: 0.01, unit: 'm/s²' },
      { key: 'length1', label: 'Upper arm', min: 0.4, max: 2, step: 0.01, unit: 'm' },
      { key: 'length2', label: 'Lower arm', min: 0.4, max: 2, step: 0.01, unit: 'm' },
      { key: 'mass1', label: 'Upper mass', min: 0.2, max: 5, step: 0.1, unit: 'kg' },
      { key: 'mass2', label: 'Lower mass', min: 0.2, max: 5, step: 0.1, unit: 'kg' },
      { key: 'angle1', label: 'Initial upper angle', min: -175, max: 175, step: 1, unit: '°' },
      { key: 'angle2', label: 'Initial lower angle', min: -175, max: 175, step: 1, unit: '°' },
      { key: 'speed', label: 'Playback speed', min: 0.2, max: 3, step: 0.1, unit: '×' },
    ],
  },
  dna: {
    number: '02', name: 'DNA Studio', title: 'DNA double helix',
    eyebrow: 'MOLECULAR BIOLOGY', icon: 'dna', tag: 'STRUCTURAL BIOLOGY',
    description: 'Inspect nucleotide pairing and a parameterized, interactive geometric representation of a DNA helix.',
    model: 'B-DNA-inspired schematic · not an atomic or molecular dynamics model',
    accent: '#44d6c0',
    controls: [
      { key: 'pitch', label: 'Base pairs / turn', min: 8, max: 14, step: 0.1, unit: 'bp' },
      { key: 'rise', label: 'Axial rise', min: 2.6, max: 4.0, step: 0.1, unit: 'Å' },
      { key: 'spin', label: 'Auto-rotation', min: 0, max: 1.2, step: 0.05, unit: 'rad/s' },
    ],
  },
  astronomy: {
    number: '03', name: 'Astronomy Lab', title: 'Orbital dynamics',
    eyebrow: 'ASTROPHYSICS', icon: 'astronomy', tag: 'GRAVITATIONAL SYSTEMS',
    description: 'Model the Sun and four inner planets with pairwise Newtonian gravity and a symplectic leapfrog integrator.',
    model: 'Simplified five-body initial conditions · not JPL ephemerides',
    accent: '#f9c57d',
    controls: [
      { key: 'starMass', label: 'Central star mass', min: 0.5, max: 2.0, step: 0.05, unit: 'M☉' },
      { key: 'eccentricity', label: 'Initial eccentricity', min: 0, max: 0.3, step: 0.01, unit: '' },
      { key: 'daysPerSecond', label: 'Simulation speed', min: 5, max: 180, step: 5, unit: 'd/s' },
    ],
  },
  quantum: {
    number: '04', name: 'Quantum Lab', title: 'Qubit state explorer',
    eyebrow: 'QUANTUM COMPUTING', icon: 'quantum', tag: 'QUANTUM GATES',
    description: 'Apply single-qubit unitary gates, inspect the Bloch vector, and sample Born-rule measurement outcomes.',
    model: 'Ideal pure single qubit · noiseless gates · simulated measurements',
    accent: '#88b7ff',
    controls: [
      { key: 'shots', label: 'Measurement shots', min: 64, max: 2048, step: 64, unit: '' },
    ],
  },
};

export function cloneDefaults(lab) { return structuredClone(DEFAULTS[lab]); }
export const rad = degrees => degrees * Math.PI / 180;
export const deg = radians => radians * 180 / Math.PI;

// Two-link double pendulum, generalized coordinates (theta1, theta2).
// Equations assume massless rigid rods, point masses, no friction or drag.
export function pendulumDerivative(y, p) {
  const [a, b, wa, wb] = y;
  const { gravity: g, length1: l1, length2: l2, mass1: m1, mass2: m2 } = p;
  const delta = a - b;
  const denom = 2 * m1 + m2 - m2 * Math.cos(2 * delta);
  const aa = (-g * (2 * m1 + m2) * Math.sin(a)
    - m2 * g * Math.sin(a - 2 * b)
    - 2 * Math.sin(delta) * m2 * (wb * wb * l2 + wa * wa * l1 * Math.cos(delta))) / (l1 * denom);
  const ab = (2 * Math.sin(delta) * (wa * wa * l1 * (m1 + m2)
    + g * (m1 + m2) * Math.cos(a)
    + wb * wb * l2 * m2 * Math.cos(delta))) / (l2 * denom);
  return [wa, wb, aa, ab];
}

export function physicsEnergy(y, p) {
  const [a, b, wa, wb] = y;
  const { gravity: g, length1: l1, length2: l2, mass1: m1, mass2: m2 } = p;
  const kinetic = 0.5 * (m1 + m2) * l1 * l1 * wa * wa
    + 0.5 * m2 * l2 * l2 * wb * wb
    + m2 * l1 * l2 * wa * wb * Math.cos(a - b);
  const potential = -(m1 + m2) * g * l1 * Math.cos(a) - m2 * g * l2 * Math.cos(b);
  return kinetic + potential;
}

export function makePhysics(p) {
  const y = [rad(p.angle1), rad(p.angle2), 0, 0];
  return { y, t: 0, energy0: physicsEnergy(y, p), trail: [], samples: [], lastSample: -1 };
}

export function stepPhysics(state, p, dt) {
  const y = state.y;
  const derivative = y0 => pendulumDerivative(y0, p);
  const add = (v, k, multiplier) => v.map((n, i) => n + multiplier * k[i]);
  const k1 = derivative(y);
  const k2 = derivative(add(y, k1, dt / 2));
  const k3 = derivative(add(y, k2, dt / 2));
  const k4 = derivative(add(y, k3, dt));
  state.y = y.map((n, i) => n + dt / 6 * (k1[i] + 2*k2[i] + 2*k3[i] + k4[i]));
  state.t += dt;
  const x = p.length1 * Math.sin(state.y[0]) + p.length2 * Math.sin(state.y[1]);
  const yy = p.length1 * Math.cos(state.y[0]) + p.length2 * Math.cos(state.y[1]);
  state.trail.push([x, yy]);
  if (state.trail.length > 650) state.trail.shift();
  if (state.t - state.lastSample >= 0.16) {
    state.samples.push({ t: state.t, a: deg(state.y[0]), b: deg(state.y[1]) });
    if (state.samples.length > 160) state.samples.shift();
    state.lastSample = state.t;
  }
}

export function physicsMetrics(s, p) {
  const energy = physicsEnergy(s.y, p);
  const drift = 100 * (energy - s.energy0) / Math.max(Math.abs(s.energy0), 0.001);
  return { elapsed: s.t, energy, drift, angle1: deg(s.y[0]), angle2: deg(s.y[1]) };
}

export function complement(base) { return ({ A:'T', T:'A', G:'C', C:'G' })[base] || 'N'; }
export function cleanSequence(sequence) { return String(sequence || '').toUpperCase().replace(/[^ACGT]/g, '').slice(0, 80); }
export function dnaMetrics(params) {
  const sequence = cleanSequence(params.sequence);
  const count = { A: 0, T: 0, C: 0, G: 0 };
  for (const base of sequence) count[base] += 1;
  return { length: sequence.length, gc: sequence.length ? 100 * (count.C + count.G) / sequence.length : 0,
    turns: sequence.length / params.pitch, height: Math.max(0, sequence.length - 1) * params.rise, ...count };
}

// Gravitational N-body simulation. Units: AU, years, solar masses.
const PLANET_DATA = [
  { name:'Mercury', mass: 1.6601e-7, a: 0.387, inclination: 7.0, phase: 0.15, color:'#afaaba', size: 3.0 },
  { name:'Venus', mass: 2.4478e-6, a: 0.723, inclination: 3.4, phase: 1.78, color:'#dcb28a', size: 4.9 },
  { name:'Earth', mass: 3.0035e-6, a: 1.0, inclination: 0.0, phase: 3.31, color:'#7ec1ff', size: 5.0 },
  { name:'Mars', mass: 3.2272e-7, a: 1.524, inclination: 1.85, phase: 4.7, color:'#fb987d', size: 3.8 },
];
const norm3 = vector => Math.hypot(...vector);
const separation = (a, b) => a.map((v, i) => v - b[i]);

function accelerations(bodies) {
  const output = bodies.map(() => [0,0,0]);
  for(let i=0; i<bodies.length; i++) {
    for(let j=i+1; j<bodies.length; j++) {
      const delta = separation(bodies[j].pos, bodies[i].pos);
      const r2 = Math.max(delta.reduce((acc,n) => acc+n*n,0), 1e-10);
      const common = GRAVITATIONAL_AU / (r2 * Math.sqrt(r2));
      for(let axis=0; axis<3; axis++) {
        output[i][axis] += common * bodies[j].mass * delta[axis];
        output[j][axis] -= common * bodies[i].mass * delta[axis];
      }
    }
  }
  return output;
}

export function makeAstronomy(p) {
  const star = { name:'Sun', mass:p.starMass, pos:[0,0,0], vel:[0,0,0], color:'#ffda9c', size:17, trail:[] };
  const planets = PLANET_DATA.map(planet => {
    const e = p.eccentricity;
    const perihelion = planet.a * (1 - e);
    const phase = planet.phase;
    const speed = Math.sqrt(GRAVITATIONAL_AU * p.starMass * (1 + e) / perihelion);
    const inc = rad(planet.inclination);
    return {
      ...planet, mass:planet.mass, pos:[perihelion*Math.cos(phase), perihelion*Math.sin(phase), 0],
      vel:[-speed*Math.sin(phase), speed*Math.cos(phase)*Math.cos(inc), speed*Math.cos(phase)*Math.sin(inc)],
      trail:[],
    };
  });
  const bodies = [star, ...planets];
  for(const planet of planets) for(let axis=0; axis<3; axis++) star.vel[axis] -= planet.mass * planet.vel[axis] / star.mass;
  const energy0 = astronomyEnergy(bodies);
  return { bodies, t:0, energy0, samples:[], lastSample:-1, lastTrail:-1 };
}

export function astronomyEnergy(bodies) {
  let energy = 0;
  for(let i=0;i<bodies.length;i++) {
    const b = bodies[i];
    energy += 0.5*b.mass*b.vel.reduce((acc,n)=>acc+n*n,0);
    for(let j=0;j<i;j++) energy -= GRAVITATIONAL_AU*b.mass*bodies[j].mass / Math.max(norm3(separation(b.pos, bodies[j].pos)),1e-5);
  }
  return energy;
}

export function stepAstronomy(state, dtYears) {
  const { bodies } = state;
  const a0 = accelerations(bodies);
  for(let i=0;i<bodies.length;i++) {
    for(let axis=0;axis<3;axis++) {
      bodies[i].vel[axis] += 0.5*dtYears*a0[i][axis];
      bodies[i].pos[axis] += dtYears*bodies[i].vel[axis];
    }
  }
  const a1 = accelerations(bodies);
  for(let i=0;i<bodies.length;i++)
    for(let axis=0;axis<3;axis++) bodies[i].vel[axis] += 0.5*dtYears*a1[i][axis];
  state.t += dtYears;
  if (state.t - state.lastTrail > 0.009) {
    for(const b of bodies) {
      b.trail.push([...b.pos]);
      if(b.trail.length>520) b.trail.shift();
    }
    state.lastTrail = state.t;
  }
  if (state.t - state.lastSample >= 0.022) {
    const sun = bodies[0];
    state.samples.push({ t:state.t*365.25,
      earth: norm3(separation(bodies[3].pos,sun.pos)),
      mars: norm3(separation(bodies[4].pos,sun.pos)),
      venus: norm3(separation(bodies[2].pos,sun.pos)) });
    if(state.samples.length>160) state.samples.shift();
    state.lastSample = state.t;
  }
}

export function astronomyMetrics(s) {
  const energy = astronomyEnergy(s.bodies);
  return { days:s.t*365.25, years:s.t, earthAU:norm3(separation(s.bodies[3].pos,s.bodies[0].pos)),
    marsAU:norm3(separation(s.bodies[4].pos,s.bodies[0].pos)),
    drift:100*(energy-s.energy0)/Math.max(Math.abs(s.energy0),1e-8) };
}

// State-vector simulator for a single pure qubit, vector [alpha_re, alpha_im, beta_re, beta_im].
export function makeQuantum() { return { vector:[1,0,0,0], gates:[], counts:null, lastGate:'INITIAL STATE' }; }
export function qubitProbabilities(q) {
  const [ar,ai,br,bi]=q.vector;
  return { zero:ar*ar+ai*ai, one:br*br+bi*bi };
}
export function blochVector(q) {
  const [ar,ai,br,bi]=q.vector;
  return [2*(ar*br+ai*bi), 2*(ar*bi-ai*br), ar*ar+ai*ai-br*br-bi*bi];
}
export function applyGate(q, gate) {
  const [ar,ai,br,bi] = q.vector;
  let v;
  const inv=Math.SQRT1_2;
  switch(gate) {
    case 'H': v=[(ar+br)*inv,(ai+bi)*inv,(ar-br)*inv,(ai-bi)*inv];break;
    case 'X': v=[br,bi,ar,ai];break;
    case 'Y': v=[bi,-br,-ai,ar];break;
    case 'Z': v=[ar,ai,-br,-bi];break;
    case 'S': v=[ar,ai,-bi,br];break;
    case 'T': v=[ar,ai,(br-bi)*inv,(br+bi)*inv];break;
    default: throw new Error(`Unknown gate: ${gate}`);
  }
  const mag = Math.hypot(...v);
  q.vector=v.map(x=>x/mag);
  q.gates.push(gate);
  if(q.gates.length>16) q.gates.shift();
  q.counts=null;
  q.lastGate=gate;
  return q;
}
export function measureQubit(q, shots, rand=Math.random) {
  const p0=qubitProbabilities(q).zero;
  let zero=0;
  for(let i=0;i<shots;i++) if(rand()<p0) zero++;
  q.counts={ zero, one:shots-zero, shots };
  return q.counts;
}
export function quantumMetrics(q) {
  const p=qubitProbabilities(q);
  const [x,y,z]=blochVector(q);
  return { p0:p.zero, p1:p.one, x, y, z, appliedGates:q.gates.length, counts:q.counts };
}

export const round = (value, digits=2) => Number.isFinite(value) ? value.toFixed(digits) : '—';
