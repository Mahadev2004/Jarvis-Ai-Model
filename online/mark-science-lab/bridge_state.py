"""Local-only, deliberately restricted command bus for AI science-lab control.

Browser clients register their current measurements. A structured action is sent
only to a live tab and is acknowledged *after* the tab actually processes it.
"""
from __future__ import annotations

from collections import deque
from copy import deepcopy
from datetime import datetime, timezone
import math
import re
import time
from threading import Lock

MODULES = {"physics", "dna", "astronomy", "quantum"}
# Deliberately mirrors the limits in web/simulations.js. Out-of-range agent
# actions are rejected rather than silently clamped by the browser.
CONTROLS = {
    "physics": {
        "gravity": (1, 20), "length1": (.4, 2), "length2": (.4, 2),
        "mass1": (.2, 5), "mass2": (.2, 5), "angle1": (-175, 175),
        "angle2": (-175, 175), "speed": (.2, 3),
    },
    "dna": {"pitch": (8, 14), "rise": (2.6, 4), "spin": (0, 1.2)},
    "astronomy": {"starMass": (.5, 2), "eccentricity": (0, .3), "daysPerSecond": (5, 180)},
    "quantum": {"shots": (64, 2048)},
}
GATES = {"H", "X", "Y", "Z", "S", "T"}
CLIENT_TIMEOUT = 12.0  # Seconds since a browser heartbeat; handles brief browser throttling.


def validate_intent(intent):
    """Return canonical data for a very small, explicit action vocabulary."""
    if not isinstance(intent, dict):
        raise ValueError("Intent must be an object.")
    action = intent.get("action")
    if action in {"play", "pause", "reset", "save"}:
        return {"action": action, "message": f"{action.title()} requested."}
    if action == "select_module":
        module = intent.get("module")
        if module not in MODULES:
            raise ValueError("Unknown lab module. Use physics, dna, astronomy, quantum.")
        return {"action": action, "module": module, "message": f"Select {module}."}
    if action == "set_parameter":
        module, name, value = intent.get("module"), intent.get("parameter"), intent.get("value")
        if module not in CONTROLS or name not in CONTROLS[module]:
            raise ValueError("Unknown parameter for the selected module.")
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError("Parameter value must be a finite number.")
        low, high = CONTROLS[module][name]
        if not low <= value <= high:
            raise ValueError(f"{module}.{name} must be between {low} and {high}.")
        if name == "shots" and (int(value) != value or int(value) % 64):
            raise ValueError("Quantum shots must be a multiple of 64.")
        return {"action": action, "module": module, "parameter": name,
                "value": value, "message": f"Set {module}.{name} to {value:g}."}
    if action == "set_sequence":
        sequence = intent.get("sequence")
        if not isinstance(sequence, str) or not re.fullmatch(r"[ACGTacgt]{1,128}", sequence):
            raise ValueError("DNA sequence must contain only A/C/G/T and 1–128 bases.")
        return {"action": action, "module": "dna", "sequence": sequence.upper(),
                "message": f"Updated DNA sequence ({len(sequence)} bp)."}
    if action == "apply_gate":
        gate = intent.get("gate")
        if gate not in GATES:
            raise ValueError("Gate must be H, X, Y, Z, S or T.")
        return {"action": action, "module": "quantum", "gate": gate,
                "message": f"Applied {gate} gate."}
    if action == "measure":
        return {"action": action, "module": "quantum", "message": "Sampled quantum state."}
    raise ValueError("Unsupported action. No shell, code, or filesystem operations are permitted.")


def validate_snapshot(data):
    if not isinstance(data, dict) or data.get("module") not in MODULES:
        raise ValueError("Snapshot requires a valid module.")
    if type(data.get("playing")) is not bool:
        raise ValueError("Snapshot requires a boolean playing value.")
    parameters, metrics = data.get("parameters"), data.get("metrics")
    if not isinstance(parameters, dict) or not isinstance(metrics, dict):
        raise ValueError("Snapshot requires parameters and metrics objects.")
    # The API layer also limits the total request to 256 KiB. This validates
    # a predictable plain-data structure rather than accepting arbitrary data.
    return {"module": data["module"], "playing": data["playing"],
            "parameters": deepcopy(parameters), "metrics": deepcopy(metrics)}


class LabBridge:
    """An in-memory, tab-targeted queue with receipts and live status."""
    def __init__(self):
        self.lock = Lock()
        self.sequence = 0
        self.events = deque(maxlen=200)
        self.receipts = {}  # keyed by monotonically increasing local event number
        self.clients = {}   # client_id -> last status/heartbeat

    def _active_locked(self):
        now = time.monotonic()
        active = [(client_id, value) for client_id, value in self.clients.items()
                  if now - value["seen"] < CLIENT_TIMEOUT]
        if not active:
            return None
        return max(active, key=lambda row: row[1]["seen"])

    def status(self):
        with self.lock:
            current = self._active_locked()
            return {"browser_connected": bool(current), "module": current[1]["snapshot"]["module"] if current else None,
                    "state": deepcopy(current[1]["snapshot"]) if current else None,
                    "active_browser_id": current[0] if current else None,
                    "last_command_id": self.sequence,
                    "live_browsers": sum(1 for c in self.clients.values() if time.monotonic() - c["seen"] < CLIENT_TIMEOUT)}

    def heartbeat(self, client_id, snapshot):
        if not isinstance(client_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{8,80}", client_id):
            raise ValueError("Invalid browser client ID.")
        data = validate_snapshot(snapshot)
        with self.lock:
            self.clients[client_id] = {"seen": time.monotonic(), "snapshot": data}
            # Bound memory for long-lived servers with reconnecting browser tabs.
            if len(self.clients) > 64:
                stale = [key for key, value in self.clients.items() if time.monotonic() - value["seen"] > CLIENT_TIMEOUT]
                for key in stale:
                    del self.clients[key]
        return {"registered": True}

    def enqueue(self, command, intent, require_browser=False):
        with self.lock:
            current = self._active_locked()
            if require_browser and current is None:
                raise RuntimeError("No live Science Lab browser is connected. Open http://127.0.0.1:8765 first.")
            self.sequence += 1
            event_id = self.sequence
            event = {"id": event_id, "command": command, "intent": deepcopy(intent),
                     "target": current[0] if current else None,
                     "received_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            self.events.append(event)
            self.receipts[event_id] = {"id": event_id, "status": "queued", "target": event["target"],
                                       "message": "Queued for the dashboard; not yet applied.", "created": time.monotonic()}
            # Cap memory; obsolete receipts are not reusable.
            if len(self.receipts) > 250:
                for old in sorted(self.receipts)[:-200]:
                    del self.receipts[old]
            return deepcopy(event)

    def after(self, cursor, client_id=None):
        with self.lock:
            events = [deepcopy(e) for e in self.events if e["id"] > cursor and
                      (client_id is None or e["target"] in (None, client_id))]
            return {"events": events, "latest": self.sequence}

    def acknowledge(self, event_id, client_id, ok, snapshot, result=None, error=None):
        if type(ok) is not bool:
            raise ValueError("Acknowledgement requires a boolean ok value.")
        data = validate_snapshot(snapshot)
        with self.lock:
            receipt = self.receipts.get(event_id)
            if not receipt:
                raise ValueError("Unknown or expired event ID.")
            if receipt["target"] is not None and receipt["target"] != client_id:
                raise ValueError("Command belongs to a different browser tab.")
            if receipt["status"] != "queued":
                return {k: deepcopy(v) for k, v in receipt.items() if k != "created"}
            if not isinstance(client_id, str) or client_id not in self.clients:
                raise ValueError("Browser client is not registered.")
            self.clients[client_id] = {"seen": time.monotonic(), "snapshot": data}
            receipt["status"] = "applied" if ok else "failed"
            receipt["message"] = "Applied in browser." if ok else str(error or "Browser rejected action.")[:200]
            receipt["state"] = deepcopy(data)
            if isinstance(result, dict):
                receipt["details"] = deepcopy(result)
            return {k: deepcopy(v) for k, v in receipt.items() if k != "created"}

    def result(self, event_id):
        with self.lock:
            receipt = self.receipts.get(event_id)
            if not receipt:
                raise ValueError("Unknown or expired event ID.")
            answer = {k: deepcopy(v) for k, v in receipt.items() if k != "created"}
            if answer["status"] == "queued" and time.monotonic() - receipt["created"] > 9:
                answer["status"] = "unconfirmed"
                answer["message"] = "No browser acknowledgement. Action may or may not have executed."
            return answer
