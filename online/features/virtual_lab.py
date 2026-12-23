"""Native Mark control of the separate, camera-consented browser virtual lab."""
from __future__ import annotations

import hashlib
import json
import webbrowser

from core.outcome import done, failed, untrusted, unverified
from features import _virtual_lab_server as backend
from features._lab_common import relative_output, save_artifact
from features._workspace import WORKSPACE_SETTINGS


FEATURE_SETTINGS = WORKSPACE_SETTINGS
TOOL = {
    "name": "virtual_lab",
    "description": (
        "Open a local normal-screen 3D lab for Mobius geometry, tesseract projection or an illustrative orbit. "
        "The browser offers mouse controls and optional hand tracking after the user presses Enable hand control and grants browser permission. "
        "open starts an isolated loopback server and requests a browser tab; this does not verify the tab, camera or tracking. "
        "status reports server state and explicitly browser-reported heartbeat data. configure applies a bounded JSON patch. "
        "snapshot returns scene JSON, not a picture or camera capture; export saves that scene JSON in the configured workspace. "
        "stop revokes the server session; the browser must stop its own camera tracks, so immediate camera shutdown is not verified. "
        "This is a screen-based interaction demo, not a hologram, time travel experiment or validated scientific prediction. "
        "No arbitrary code, shell commands, camera upload, cloud model call or hardware control is provided."
    ),
    "brief": "Open and control a local 3D gesture lab; camera is enabled only in the browser.",
    "tier": "extra",
    "parameters": {"type": "OBJECT", "properties": {
        "action": {"type": "STRING", "enum": ["open", "status", "configure", "snapshot", "export", "stop"]},
        "patch_json": {"type": "STRING", "description": (
            "configure only: a JSON object of at most 4096 UTF-8 bytes, with keys scene, params, view or paused. "
            "scene is mobius, tesseract or orbit; changing it resets params. Mobius: width 0.1–0.65, twists integer 1 or 3, speed 0–2. "
            "Tesseract: angle 0–6.283185307, speed 0–2. Orbit: a 0.4–4, e 0–0.85, mass 0.2–4, speed 0–2. "
            "view: yaw −1000–1000, pitch −1.4–1.4, zoom 0.6–2.5. paused is a boolean. Unknown fields are rejected."
        )},
    }, "required": ["action"]},
}


def _result(action, payload, *, handoff=False):
    prefix = (unverified("virtual_lab", "The local server started; opening the page, camera and tracking were not verified.", operation=action)
              if handoff else done("virtual_lab", operation=action))
    return prefix + "\n" + untrusted("virtual_lab", json.dumps(payload, ensure_ascii=False, allow_nan=False))


def run(parameters: dict, player=None, session_memory=None) -> str:
    try:
        if not isinstance(parameters, dict):
            raise backend.LabError("Provide a virtual_lab action and its documented arguments.")
        action = parameters.get("action")
        if not isinstance(action, str) or action not in {"open", "status", "configure", "snapshot", "export", "stop"}:
            raise backend.LabError("Choose open, status, configure, snapshot, export or stop.")
        expected = {"action", "patch_json"} if action == "configure" else {"action"}
        if set(parameters) != expected:
            raise backend.LabError("Use only the declared fields for this virtual_lab action.")
        patch = backend.parse_patch(parameters["patch_json"]) if action == "configure" else None
        if action == "open":
            server = backend.start_server()
            try:
                requested = bool(webbrowser.open(server.url, new=2))
            except Exception:
                requested = False
            return _result(action, {"server_running": server.running, "url": server.url,
                                   "browser_handoff_requested": requested, "camera_requested": False,
                                   "scope": "Open this local URL manually if the browser did not appear. Enable hand control is a separate browser action."}, handoff=True)
        if action == "stop":
            stopped = backend.stop_server()
            return _result(action, {"server_running": False, "session_revoked": stopped,
                                   "camera_shutdown_verified": False,
                                   "scope": "The local server session was revoked. The browser must release its camera tracks; use Stop hand control or close its tab if needed."})
        server = backend.current_server()
        if action == "status":
            return _result(action, server.status() if server is not None else {
                "server_running": False, "browser_report": None, "camera_independently_verified": False,
                "scope": "No active server session. This does not verify whether an earlier browser tab has stopped its camera."})
        if server is None:
            raise backend.LabError("The virtual lab is not running. Open it first.")
        if action == "configure":
            return _result(action, {"state": server.configure(patch), "scope": "Server scene updated; browser rendering is not independently verified."})
        state = server.snapshot()
        if action == "snapshot":
            return _result(action, {"state": state, "scope": "Scene data snapshot only; no screenshot, camera image or scientific validation."})
        raw = backend.json_bytes(state, pretty=True) + b"\n"
        path = save_artifact("virtual_lab", "scene-" + state["scene"], ".json", raw)
        return _result(action, {"path": relative_output(path), "sha256": hashlib.sha256(raw).hexdigest(),
                               "bytes": len(raw), "revision": state["revision"],
                               "scope": "Saved scene data only; no camera recording or rendered image."})
    except backend.LabError as exc:
        return failed("virtual_lab", str(exc))
    except (OSError, ValueError, TypeError, RuntimeError):
        return failed("virtual_lab", "The virtual lab operation failed local validation, filesystem access or server startup; no verified result was established.")


TOOL["handler"] = run
