"""Dependency-free local MCP adapter for MARK Science Lab.

Run as a stdio MCP server from Claude Code, Codex, or a compatible MARK agent.
The adapter communicates ONLY with the pre-existing local lab HTTP service.
It cannot execute shell, git, Python code, or arbitrary browser JavaScript.
Supports MCP 2025-11-25 and 2026-07-28 JSON-RPC messages.
"""
from __future__ import annotations

import json
import os
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen

VERSION = "0.2.0"
LEGACY_VERSION = "2025-11-25"
MODERN_VERSION = "2026-07-28"
SERVER_ID = {"name": "mark-science-lab", "version": VERSION}
INSTRUCTIONS = (
    "Controls a local browser-based science simulator. Before experiments use lab_status to "
    "check a live browser, active module, parameter limits, and reported metrics. "
    "Tool calls that alter experiments wait for the browser acknowledgement. "
    "Distinguish toy numerical simulations from verified scientific measurements. "
    "No arbitrary code or filesystem operations are supported."
)


def _schema(properties=None, required=()):
    return {"type": "object", "properties": properties or {}, "required": list(required),
            "additionalProperties": False}


def _tool(name, description, properties=None, required=(), readonly=False):
    return {"name": name, "description": description,
            "inputSchema": _schema(properties, required),
            "annotations": {"readOnlyHint": readonly, "destructiveHint": False, "openWorldHint": False}}

MOD = {"type": "string", "enum": ["physics", "dna", "astronomy", "quantum"]}
TOOLS = [
    _tool("lab_status", "Read current connected dashboard lab, live parameters, measurements, and control ranges.", readonly=True),
    _tool("lab_select", "Switch the live dashboard to a scientific module.", {"module": MOD}, ["module"]),
    _tool("lab_set_parameter", "Set an allowed numeric parameter in a module. Ask lab_status first for supported keys and ranges. Auto-selects the module.",
          {"module": MOD, "parameter": {"type": "string"}, "value": {"type": "number"}}, ["module", "parameter", "value"]),
    _tool("lab_set_dna_sequence", "Set an illustrative DNA sequence consisting of 1–128 A/C/G/T bases (not genetic editing).",
          {"sequence": {"type": "string", "minLength": 1, "maxLength": 128, "pattern": "^[ACGTacgt]+$"}}, ["sequence"]),
    _tool("lab_playback", "Play, pause, or reset the current simulation.",
          {"action": {"type": "string", "enum": ["play", "pause", "reset"]}}, ["action"]),
    _tool("lab_quantum_gate", "Apply an ideal unitary quantum gate. Automatically selects Quantum Lab.",
          {"gate": {"type": "string", "enum": ["H", "X", "Y", "Z", "S", "T"]}}, ["gate"]),
    _tool("lab_quantum_measure", "Sample the ideal quantum state; returns actual sampled counts from the active dashboard."),
    _tool("lab_save_experiment", "Save the live dashboard experiment to local SQLite; returns saved run ID and snapshot."),
    _tool("lab_list_experiments", "List previously saved local experiments (snapshots; not live computation).",
          {"limit": {"type": "integer", "minimum": 1, "maximum": 100}}, readonly=True),
    _tool("lab_get_experiment", "Read one saved experiment and its recorded parameters, metrics and notes.",
          {"run_id": {"type": "integer", "minimum": 1}}, ["run_id"], readonly=True),
]


class ToolFailure(Exception):
    """An error to show in the MCP tool result rather than crashing the server."""


class LocalLabClient:
    def __init__(self, url=None):
        raw = url or os.getenv("MARK_LAB_URL", "http://127.0.0.1:8765")
        parsed = urlsplit(raw)
        if parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"} or parsed.path not in {"", "/"} or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ValueError("MARK_LAB_URL must be an http://127.0.0.1:<port> URL (loopback only).")
        if not parsed.port or not 1 <= parsed.port <= 65535:
            raise ValueError("Local lab URL requires a valid port.")
        self.url = raw.rstrip("/")

    def request(self, method, route, payload=None):
        raw = json.dumps(payload, allow_nan=False).encode("utf-8") if payload is not None else None
        req = Request(self.url + route, data=raw, method=method,
                      headers={"Content-Type": "application/json"} if raw is not None else {})
        try:
            with urlopen(req, timeout=3) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as error:
            try:
                message = json.loads(error.read().decode("utf-8")).get("error", str(error))
            except (ValueError, UnicodeDecodeError):
                message = str(error)
            raise ToolFailure(f"Science Lab rejected request ({error.code}): {message}") from error
        except (URLError, TimeoutError, OSError) as error:
            raise ToolFailure("Science Lab is not responding. Start run.bat and keep the browser dashboard open. " + str(error)) from error

    def execute(self, action):
        accepted = self.request("POST", "/api/mark/execute", {"intent": action})
        event_id = accepted["event"]["id"]
        # Wait for the web page to apply an action and publish its new state.
        # Never issue the same action again automatically on timeout.
        deadline = time.monotonic() + 7.5
        while time.monotonic() < deadline:
            receipt = self.request("GET", "/api/mark/result?" + urlencode({"event_id": event_id}))
            if receipt["status"] == "applied":
                return receipt
            if receipt["status"] in ("failed", "unconfirmed"):
                raise ToolFailure(f"Event #{event_id}: {receipt['message']}")
            time.sleep(0.18)
        raise ToolFailure(f"Event #{event_id} was queued, but no browser acknowledgement arrived. It may or may not have executed; check lab_status before retrying.")

    def call(self, tool, args):
        if not isinstance(args, dict):
            raise ToolFailure("Tool arguments must be a JSON object.")
        specs = {entry["name"]: entry["inputSchema"] for entry in TOOLS}
        if tool not in specs:
            raise ToolFailure("Unknown science-lab tool.")
        required = specs[tool]["required"]
        unknown = set(args).difference(specs[tool]["properties"])
        if unknown or any(name not in args for name in required):
            raise ToolFailure("Invalid arguments for " + tool + ".")
        if tool == "lab_status":
            status = self.request("GET", "/api/mark/status")
            from bridge_state import CONTROLS
            return {**status, "parameter_limits": CONTROLS,
                    "caution": "The models are simplified educational simulations; their outputs are not validated lab observations."}
        if tool == "lab_list_experiments":
            limit = args.get("limit", 20)
            if type(limit) is not int or limit < 1 or limit > 100:
                raise ToolFailure("limit must be an integer between 1 and 100.")
            return self.request("GET", "/api/runs?" + urlencode({"limit": limit}))
        if tool == "lab_get_experiment":
            run_id = args.get("run_id")
            if type(run_id) is not int or run_id <= 0:
                raise ToolFailure("run_id must be a positive integer.")
            return self.request("GET", "/api/runs/" + str(run_id))
        actions = {
            "lab_select": {"action": "select_module", "module": args.get("module")},
            "lab_set_parameter": {"action": "set_parameter", "module": args.get("module"),
                                  "parameter": args.get("parameter"), "value": args.get("value")},
            "lab_set_dna_sequence": {"action": "set_sequence", "sequence": args.get("sequence")},
            "lab_playback": {"action": args.get("action")},
            "lab_quantum_gate": {"action": "apply_gate", "gate": args.get("gate")},
            "lab_quantum_measure": {"action": "measure"},
            "lab_save_experiment": {"action": "save"},
        }
        return self.execute(actions[tool])


def _success(request_id, result, modern):
    if modern:
        result = {"resultType": "complete", **result,
                  "_meta": {"io.modelcontextprotocol/serverInfo": SERVER_ID}}
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def _error(request_id, code, message):
    return {"jsonrpc": "2.0", "id": request_id,
            "error": {"code": code, "message": message}}


def handle_message(message, client):
    """Handle one JSON-RPC request. Returns None for notifications."""
    if not isinstance(message, dict) or message.get("jsonrpc") != "2.0":
        return _error(None, -32600, "Invalid JSON-RPC request")
    if "id" not in message:
        return None  # Client notifications do not get responses.
    method = message.get("method")
    params = message.get("params") or {}
    if not isinstance(params, dict):
        return _error(message["id"], -32602, "params must be an object")
    meta = params.get("_meta") or {}
    modern = method == "server/discover" or (isinstance(meta, dict) and
              meta.get("io.modelcontextprotocol/protocolVersion") == MODERN_VERSION)
    if method == "server/discover":
        result = {"supportedVersions": [MODERN_VERSION], "capabilities": {"tools": {}},
                  "instructions": INSTRUCTIONS, "cacheScope": "public", "ttlMs": 3600000}
        return _success(message["id"], result, True)
    if method == "initialize":
        result = {"protocolVersion": LEGACY_VERSION, "capabilities": {"tools": {}},
                  "serverInfo": SERVER_ID, "instructions": INSTRUCTIONS}
        return _success(message["id"], result, False)
    if method == "ping":
        return _success(message["id"], {}, modern)
    if method == "tools/list":
        return _success(message["id"], {"tools": TOOLS}, modern)
    if method == "tools/call":
        try:
            result = client.call(params.get("name"), params.get("arguments") or {})
            return _success(message["id"], {"content": [{"type": "text", "text": json.dumps(result, ensure_ascii=False)}]}, modern)
        except (ToolFailure, ValueError, TypeError, OverflowError) as error:
            return _success(message["id"], {"content": [{"type": "text", "text": str(error)}], "isError": True}, modern)
    return _error(message["id"], -32601, f"Unsupported method: {method}")


def serve():
    try:
        client = LocalLabClient()
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    # stdio requires exactly one JSON-RPC message per line, and no log output
    # on stdout. On malformed JSON, send a protocol error and keep serving.
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            request = json.loads(line)
            response = handle_message(request, client)
        except json.JSONDecodeError:
            response = _error(None, -32700, "Invalid JSON")
        except Exception as error:
            print(f"MCP internal error: {error}", file=sys.stderr)
            response = _error(None, -32603, "Internal server error")
        if response is not None:
            sys.stdout.write(json.dumps(response, ensure_ascii=False, separators=(",", ":")) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(serve())
