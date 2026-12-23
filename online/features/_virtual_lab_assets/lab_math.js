/** Pure geometry and a bound, analytic two-body orbit. No rendering or DOM. */

const TAU = 2 * Math.PI;
const GRAVITATIONAL_CONSTANT = 4 * Math.PI * Math.PI;

function finiteNumber(value, name) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new RangeError(`${name} must be a finite number.`);
  }
  return value;
}

function boundedNumber(value, name, minimum, maximum) {
  finiteNumber(value, name);
  if (value < minimum || value > maximum) {
    throw new RangeError(`${name} must be between ${minimum} and ${maximum}.`);
  }
  return value;
}

function positiveAngle(angle) {
  const remainder = angle % TAU;
  return remainder === 0 ? 0 : remainder < 0 ? remainder + TAU : remainder;
}

/**
 * Radius-1.35 ribbon in the XZ plane. v is the signed strip-width coordinate;
 * twists counts half twists. One twist identifies (0,v) with (2*pi,-v).
 */
export function mobiusPoint(u, v, twists = 1) {
  boundedNumber(u, "u", 0, TAU);
  finiteNumber(v, "v");
  if (!Number.isSafeInteger(twists)) {
    throw new RangeError("twists must be a safe integer counting half twists.");
  }
  const halfTwist = twists * u / 2;
  const radial = 1.35 + v * Math.cos(halfTwist);
  return {
    x: radial * Math.cos(u),
    y: v * Math.sin(halfTwist),
    z: radial * Math.sin(u),
  };
}

/**
 * Sixteen +/-1 vertices, indexed by the x/y/z/w sign bits (bit 0 is x).
 * Rotate XW by angle and YZ by 0.43*angle, then project with 3/(3-w).
 * The rotated |w| <= sqrt(2), keeping the denominator strictly positive.
 */
export function tesseractVertices(angle) {
  finiteNumber(angle, "angle");
  const xw = angle % TAU;
  const yz = (angle * 0.43) % TAU;
  const c = Math.cos(xw), s = Math.sin(xw);
  const cy = Math.cos(yz), sy = Math.sin(yz);
  return Array.from({ length: 16 }, (_, index) => {
    const x = index & 1 ? 1 : -1;
    const y = index & 2 ? 1 : -1;
    const z = index & 4 ? 1 : -1;
    const w = index & 8 ? 1 : -1;
    const rotatedX = c * x - s * w;
    const rotatedW = s * x + c * w;
    const factor = 3 / (3 - rotatedW);
    return {
      x: rotatedX * factor,
      y: (cy * y - sy * z) * factor,
      z: (sy * y + cy * z) * factor,
    };
  });
}

/** The 32 distinct tesseract edges; each joins vertices differing in one bit. */
export function tesseractEdges() {
  const edges = [];
  for (let vertex = 0; vertex < 16; vertex += 1) {
    for (let bit = 0; bit < 4; bit += 1) {
      const neighbor = vertex ^ (1 << bit);
      if (vertex < neighbor) edges.push([vertex, neighbor]);
    }
  }
  return edges;
}

/**
 * Solve E - e*sin(E) = M for 0 <= e <= 0.85. The returned E preserves M's
 * winding. A bounded Newton iteration uses a monotonic bracket as fallback.
 */
export function solveKepler(meanAnomaly, e) {
  finiteNumber(meanAnomaly, "meanAnomaly");
  boundedNumber(e, "e", 0, 0.85);
  if (e === 0) return meanAnomaly;

  // Reduce before evaluating trig, then add only the bounded correction back
  // to M. This also avoids overflowing on a large but finite input anomaly.
  let reduced = meanAnomaly % TAU;
  if (reduced > Math.PI) reduced -= TAU;
  if (reduced < -Math.PI) reduced += TAU;
  let lower = reduced - e;
  let upper = reduced + e;
  let eccentric = reduced;
  for (let iteration = 0; iteration < 32; iteration += 1) {
    const residual = eccentric - e * Math.sin(eccentric) - reduced;
    if (Math.abs(residual) <= 2e-14) {
      return meanAnomaly + (eccentric - reduced);
    }
    if (residual > 0) upper = eccentric;
    else lower = eccentric;
    const newton = eccentric - residual / (1 - e * Math.cos(eccentric));
    eccentric = newton > lower && newton < upper ? newton : (lower + upper) / 2;
  }
  throw new RangeError("The bounded Kepler solver did not converge.");
}

/**
 * Fixed central mass and a test particle; no planet-planet forces or N-body
 * integration. Units: AU, years, solar masses; specific energy is AU^2/year^2.
 * t=0 is periapsis on +X, with motion toward +Z. y is always zero.
 */
export function keplerState(timeYears, parameters) {
  finiteNumber(timeYears, "timeYears");
  if (parameters === null || typeof parameters !== "object" || Array.isArray(parameters)) {
    throw new RangeError("Provide numeric a, e and mass orbit parameters.");
  }
  const a = boundedNumber(parameters.a, "a", 0.4, 4);
  const e = boundedNumber(parameters.e, "e", 0, 0.85);
  const mass = boundedNumber(parameters.mass, "mass", 0.2, 4);
  const mu = GRAVITATIONAL_CONSTANT * mass;
  const period = Math.sqrt(a * a * a / mass);
  // Divide a bounded remainder rather than multiplying a potentially enormous
  // elapsed time by mean motion. Precision is still limited by JavaScript numbers.
  const meanAnomaly = positiveAngle((timeYears % period) / period * TAU);
  const eccentricAnomaly = solveKepler(meanAnomaly, e);
  const c = Math.cos(eccentricAnomaly), s = Math.sin(eccentricAnomaly);
  const minorScale = Math.sqrt(1 - e * e);
  const distanceFactor = 1 - e * c;
  const r = a * distanceFactor;
  const eccentricRate = (TAU / period) / distanceFactor;
  const x = a * (c - e);
  const z = a * minorScale * s;
  const vx = -a * s * eccentricRate;
  const vz = a * minorScale * c * eccentricRate;
  const energy = (vx * vx + vz * vz) / 2 - mu / r;
  return { x, y: 0, z, vx, vz, r, period, energy, meanAnomaly, eccentricAnomaly };
}
