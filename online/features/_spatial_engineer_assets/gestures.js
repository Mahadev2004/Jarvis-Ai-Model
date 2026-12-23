/** Pure landmark-to-motion controller. No camera, DOM, rendering or imports. */

const PINCH_ON = 0.35;
const PINCH_OFF = 0.50;
const RATIO_ROUNDING_TOLERANCE = 1e-12;
const MIN_HAND_SCALE = 0.015;
const MAX_HAND_SCALE = 0.8;
const MAX_CENTER_JUMP = 0.18;
const MAX_GAP_MS = 250;
const SMOOTHING_MS = 60;
const ROTATION_DEAD_ZONE = 0.0004;
const MAX_ROTATION_STEP = 0.06;
const MIN_ZOOM_DISTANCE = 0.035;
const ZOOM_LOG_DEAD_ZONE = 0.002;
const MAX_ZOOM_LOG_STEP = Math.log(1.08);

function neutral(mode = "idle", pinching = 0) {
  return { mode, dx: 0, dy: 0, zoomFactor: 1, pinching };
}

function distance(left, right) {
  return Math.hypot(left.x - right.x, left.y - right.y);
}

function distance3D(left, right) {
  return Math.hypot(left.x - right.x, left.y - right.y, left.z - right.z);
}

function clamp(value, maximum) {
  return Math.max(-maximum, Math.min(maximum, value));
}

function landmark(point) {
  // MediaPipe-style z is signed relative depth, not a [0,1] screen position.
  // Bound it separately; pixel coordinates and non-finite values are rejected.
  return point !== null && typeof point === "object"
    && typeof point.x === "number" && Number.isFinite(point.x) && point.x >= 0 && point.x <= 1
    && typeof point.y === "number" && Number.isFinite(point.y) && point.y >= 0 && point.y <= 1
    && typeof point.z === "number" && Number.isFinite(point.z) && Math.abs(point.z) <= 2;
}

function describe(hand) {
  if (!Array.isArray(hand) || hand.length !== 21 || !hand.every(landmark)) return null;
  // Array.every skips holes, so check the complete cardinality as well.
  for (let index = 0; index < 21; index += 1) {
    if (!landmark(hand[index])) return null;
  }
  const scale = distance3D(hand[0], hand[9]);
  if (scale < MIN_HAND_SCALE || scale > MAX_HAND_SCALE) return null;
  const ratio = distance3D(hand[4], hand[8]) / scale;
  if (!Number.isFinite(ratio)) return null;
  return { center: { x: (hand[4].x + hand[8].x) / 2, y: (hand[4].y + hand[8].y) / 2 }, ratio };
}

/**
 * update(hands, timestampMs) consumes up to two arrays of 21 normalized {x,y,z}
 * landmarks. One pinch rotates; two pinches zoom. Zoom >1 means zoom in.
 * Deltas use screen-normalized coordinates; the view decides their signs.
 * Invalid/lost input is neutral. A new interaction always begins at zero motion.
 */
export class GestureController {
  constructor() {
    this.reset();
  }

  reset() {
    this._tracks = [];
    this._nextId = 1;
    this._timestamp = null;
    this._clearMotion();
  }

  _clearMotion() {
    this._mode = "idle";
    this._activeId = null;
    this._rawCenter = null;
    this._filteredCenter = null;
    this._filteredLogDistance = null;
  }

  _associate(descriptions) {
    let previous = this._tracks;
    if (previous.length === 2 && descriptions.length === 2) {
      const straight = distance(descriptions[0].center, previous[0].center)
        + distance(descriptions[1].center, previous[1].center);
      const swapped = distance(descriptions[0].center, previous[1].center)
        + distance(descriptions[1].center, previous[0].center);
      if (swapped < straight) previous = [previous[1], previous[0]];
    }
    let jumped = false;
    const tracks = descriptions.map((description, index) => {
      const old = previous[index];
      const matched = old !== undefined && distance(description.center, old.center) <= MAX_CENTER_JUMP;
      if (!matched) jumped = true;
      const pinching = matched && old.pinching
        ? description.ratio < PINCH_OFF - RATIO_ROUNDING_TOLERANCE
        : description.ratio <= PINCH_ON + RATIO_ROUNDING_TOLERANCE;
      return { center: description.center, pinching, id: matched ? old.id : this._nextId++ };
    });
    this._tracks = tracks;
    if (jumped) this._clearMotion();
    return tracks;
  }

  update(hands, timestampMs) {
    if (!Array.isArray(hands) || hands.length > 2
        || typeof timestampMs !== "number" || !Number.isFinite(timestampMs) || timestampMs < 0
        || (this._timestamp !== null && timestampMs <= this._timestamp)) {
      this.reset();
      return neutral();
    }
    if (hands.length === 0) {
      this.reset();
      return neutral();
    }
    const descriptions = Array.from(hands, describe);
    if (descriptions.some((description) => description === null)) {
      this.reset();
      return neutral();
    }
    const dt = this._timestamp === null ? 0 : timestampMs - this._timestamp;
    if (dt > MAX_GAP_MS || hands.length !== this._tracks.length) this.reset();
    this._timestamp = timestampMs;
    const pinches = this._associate(descriptions).filter((track) => track.pinching);
    const mode = pinches.length === 2 ? "zoom" : pinches.length === 1 ? "rotate" : "idle";
    const result = neutral(mode, pinches.length);
    const alpha = 1 - Math.exp(-dt / SMOOTHING_MS);

    if (mode === "idle") {
      this._clearMotion();
      return result;
    }
    if (mode !== this._mode) {
      this._clearMotion();
      this._mode = mode;
    }

    if (mode === "rotate") {
      const active = pinches[0];
      const center = active.center;
      if (this._activeId !== active.id || this._filteredCenter === null
          || (this._rawCenter !== null && distance(center, this._rawCenter) > MAX_CENTER_JUMP)) {
        this._activeId = active.id;
        this._rawCenter = { ...center };
        this._filteredCenter = { ...center };
        return result;
      }
      const filtered = {
        x: this._filteredCenter.x + alpha * (center.x - this._filteredCenter.x),
        y: this._filteredCenter.y + alpha * (center.y - this._filteredCenter.y),
      };
      const dx = filtered.x - this._filteredCenter.x;
      const dy = filtered.y - this._filteredCenter.y;
      result.dx = Math.abs(dx) <= ROTATION_DEAD_ZONE ? 0 : clamp(dx, MAX_ROTATION_STEP);
      result.dy = Math.abs(dy) <= ROTATION_DEAD_ZONE ? 0 : clamp(dy, MAX_ROTATION_STEP);
      this._filteredCenter = filtered;
      this._rawCenter = { ...center };
      return result;
    }

    // Center distance is invariant when the detector reverses hand order.
    const separation = distance(pinches[0].center, pinches[1].center);
    if (separation < MIN_ZOOM_DISTANCE) {
      this._filteredLogDistance = null;
      return result;
    }
    const logDistance = Math.log(separation);
    if (this._filteredLogDistance === null) {
      this._filteredLogDistance = logDistance;
      return result;
    }
    const filtered = this._filteredLogDistance + alpha * (logDistance - this._filteredLogDistance);
    const movement = filtered - this._filteredLogDistance;
    result.zoomFactor = Math.abs(movement) <= ZOOM_LOG_DEAD_ZONE
      ? 1 : Math.exp(clamp(movement, MAX_ZOOM_LOG_STEP));
    this._filteredLogDistance = filtered;
    return result;
  }
}
