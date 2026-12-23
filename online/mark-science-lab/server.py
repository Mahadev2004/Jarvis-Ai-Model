"""MARK Science Lab local server: Python stdlib only, no dependencies.

The web client handles interactive simulation; this service stores experiment
snapshots and provides a safe command-intent adapter for future MARK integration.
"""
from __future__ import annotations

import argparse
import secrets
import math
import os
import json
import mimetypes
from pathlib import Path
import sqlite3
from collections import deque
from contextlib import contextmanager
from threading import Lock
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from datetime import datetime, timezone
import webbrowser
from command_parser import parse_command
from bridge_state import LabBridge, validate_intent, CONTROLS, GATES

ROOT = Path(__file__).resolve().parent
WEB = ROOT / "web"
DB_PATH = Path(os.getenv("JARVIS_LAB_DATA", ROOT / "data")) / "experiments.sqlite3"
VERSION = "0.3.0"
MAX_BODY = 256 * 1024
MODULES = {"physics", "dna", "astronomy", "quantum"}


COMMAND_BUS = LabBridge()
VISION_KEY = None

def gesture_message(data):
    if not isinstance(data,dict) or data.get("mode") not in ("rotate","zoom","palm","two","drag","fist"):
        raise ValueError("Unexpected gesture")
    result={"mode":data["mode"]}
    for key,low,high,default in (("dx",-.06,.06,0),("dy",-.06,.06,0),("zoomFactor",.9,1.1,1)):
        value=data.get(key,default)
        if type(value) not in (int,float) or not math.isfinite(value) or not low<=value<=high:
            raise ValueError("Invalid gesture motion")
        result[key]=value
    return result



def connect_db(db_path=DB_PATH):
    db_path = Path(db_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(db_path, timeout=5)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA busy_timeout=5000")
    connection.execute("""CREATE TABLE IF NOT EXISTS runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        created_at TEXT NOT NULL,
        module TEXT NOT NULL,
        name TEXT NOT NULL,
        parameters TEXT NOT NULL,
        metrics TEXT NOT NULL,
        notes TEXT NOT NULL
    )""")
    connection.commit()
    return connection


@contextmanager
def db_session(db_path=DB_PATH):
    db = connect_db(db_path)
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def list_runs(limit=40, db_path=DB_PATH):
    with db_session(db_path) as db:
        entries = db.execute(
            "SELECT * FROM runs ORDER BY id DESC LIMIT ?", (min(max(int(limit), 1), 100),)
        ).fetchall()
    return [{"id": row["id"], "created_at": row["created_at"],
             "module": row["module"], "name": row["name"],
             "parameters": json.loads(row["parameters"]),
             "metrics": json.loads(row["metrics"]), "notes": row["notes"]}
            for row in entries]


def save_run(payload, db_path=DB_PATH):
    if not isinstance(payload, dict):
        raise ValueError("Request must be a JSON object.")
    module = payload.get("module")
    if module not in MODULES:
        raise ValueError("Unknown experiment module.")
    params = payload.get("parameters", {})
    metrics = payload.get("metrics", {})
    if not isinstance(params, dict) or not isinstance(metrics, dict):
        raise ValueError("Parameters and metrics must be objects.")
    name = str(payload.get("name") or f"{module.title()} experiment").strip()[:100]
    notes = str(payload.get("notes") or "")[:10000]
    created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with db_session(db_path) as db:
        cursor = db.execute(
            "INSERT INTO runs(created_at,module,name,parameters,metrics,notes) VALUES(?,?,?,?,?,?)",
            (created_at, module, name, json.dumps(params, allow_nan=False),
             json.dumps(metrics, allow_nan=False), notes),
        )
        db.commit()
        run_id = cursor.lastrowid
    return {"id": run_id, "created_at": created_at, "module": module,
            "name": name, "parameters": params, "metrics": metrics, "notes": notes}


def delete_run(run_id, db_path=DB_PATH):
    with db_session(db_path) as db:
        cursor = db.execute("DELETE FROM runs WHERE id=?", (run_id,))
        db.commit()
        return cursor.rowcount > 0


class LabHandler(BaseHTTPRequestHandler):
    server_version = "MarkScienceLab/0.3"

    def log_message(self, fmt, *args):
        print("[%s] %s" % (self.log_date_time_string(), fmt % args))

    def json_response(self, status, value):
        raw = json.dumps(value, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def validate_origin(self):
        origin = self.headers.get("Origin")
        if origin and urlsplit(origin).netloc.lower() != self.headers.get("Host", "").lower():
            raise PermissionError("Cross-origin writes are disabled on this local server.")

    def read_payload(self):
        if self.headers.get("Content-Type", "").split(";", 1)[0].lower() != "application/json":
            raise ValueError("Use Content-Type: application/json.")
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError as error:
            raise ValueError("Invalid Content-Length header.") from error
        if length <= 0 or length > MAX_BODY:
            raise ValueError("Request body must be between 1 byte and 256 KiB.")
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/health":
            self.json_response(200, {"ok": True, "version": VERSION,
                                     "engine": "Browser-based local simulation",
                                     "mark_connected": False, "browser_connected": COMMAND_BUS.status()["browser_connected"], "last_command_id": COMMAND_BUS.sequence})
            return
        if path == "/api/mark/catalog":
            self.json_response(200, {
                "plugin_id": "mark-science-lab", "name": "MARK Science Lab",
                "version": VERSION,
                "connection_type": "local_http",
                "dashboard_required": True,
                "modules": sorted(MODULES),
                "parameter_limits": CONTROLS,
                "quantum_gates": sorted(GATES),
                "endpoints": {
                    "status": "/api/mark/status", "execute": "/api/mark/execute",
                    "result": "/api/mark/result"
                },
                "note": "Discovery data only; MARK must register and execute tools in its own runtime."
            })
            return
        if path == "/api/mark/status":
            self.json_response(200, COMMAND_BUS.status())
            return
        if path == "/api/mark/result":
            try:
                event_id = int(parse_qs(urlsplit(self.path).query).get("event_id", ["0"])[0])
                self.json_response(200, COMMAND_BUS.result(event_id))
            except (ValueError, OverflowError) as error:
                self.json_response(404, {"error": str(error)})
            return
        if path == "/api/mark/events":
            q = parse_qs(urlsplit(self.path).query)
            try:
                cursor = int(q.get("after", ["0"])[0])
                if cursor < 0:
                    raise ValueError
                self.json_response(200, COMMAND_BUS.after(cursor, q.get("client_id", [None])[0]))
            except ValueError:
                self.json_response(400, {"error": "Invalid event cursor"})
            return
        if path == "/api/runs":
            q = parse_qs(urlsplit(self.path).query)
            try:
                runs = list_runs(q.get("limit", ["40"])[0])
                self.json_response(200, {"runs": runs})
            except (ValueError, OverflowError):
                self.json_response(400, {"error": "Invalid limit"})
            return
        if path.startswith("/api/runs/"):
            try:
                run_id = int(path.rsplit("/", 1)[1])
                if run_id < 1:
                    raise ValueError
                with db_session() as db:
                    row = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
                if not row:
                    self.json_response(404, {"error": "Run not found"})
                else:
                    self.json_response(200, {"run": {"id": row["id"], "created_at": row["created_at"],
                        "module": row["module"], "name": row["name"],
                        "parameters": json.loads(row["parameters"]),
                        "metrics": json.loads(row["metrics"]), "notes": row["notes"]}})
            except (ValueError, OverflowError):
                self.json_response(400, {"error": "Invalid run ID"})
            return
        if path.startswith("/api/"):
            self.json_response(404, {"error": "Endpoint not found"})
            return
        # Only known static assets under web/ are served.
        target = (WEB / path.lstrip("/")).resolve() if path != "/" else WEB / "index.html"
        allowed = WEB.resolve()
        if path.startswith("/vendor/"):
            allowed = Path(os.getenv("JARVIS_HAND_ASSETS", ROOT.parent / "features/_virtual_lab_assets/vendor")).resolve()
            target = (allowed / path[len("/vendor/"):]).resolve()
        if not target.is_relative_to(allowed) or not target.is_file():
            self.send_error(404, "Not found")
            return
        content_type = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        if target.suffix in (".js", ".mjs"):
            content_type = "text/javascript"
        if target.suffix == ".wasm":
            content_type = "application/wasm"
        data = target.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type + ("; charset=utf-8" if content_type.startswith("text/") else ""))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        path = urlsplit(self.path).path
        allowed = {"/api/vision", "/api/runs", "/api/mark/command", "/api/mark/dispatch",
                   "/api/mark/execute", "/api/mark/state", "/api/mark/ack"}
        if path not in allowed:
            self.json_response(404, {"error": "Endpoint not found"})
            return
        try:
            self.validate_origin()
            body = self.read_payload()
            if path == "/api/vision":
                if not VISION_KEY or self.headers.get("Origin")!="http://127.0.0.1:"+str(self.server.server_port) or self.headers.get("X-Vision")!=VISION_KEY:
                    raise PermissionError("No active desktop link")
                print("GESTURE "+json.dumps(gesture_message(body)),flush=True)
                self.json_response(200,{"ok":True})
                return
            if path == "/api/runs":
                self.json_response(201, {"run": save_run(body)})
                return
            if not isinstance(body, dict):
                raise ValueError("Command request must be an object.")
            if path == "/api/mark/state":
                self.json_response(200, COMMAND_BUS.heartbeat(body.get("client_id"), body.get("state")))
                return
            if path == "/api/mark/ack":
                event_id = body.get("event_id")
                if type(event_id) is not int or event_id < 1:
                    raise ValueError("Invalid event ID.")
                self.json_response(200, COMMAND_BUS.acknowledge(
                    event_id, body.get("client_id"), body.get("ok"),
                    body.get("state"), body.get("details"), body.get("error")))
                return
            if path == "/api/mark/execute":
                intent = validate_intent(body.get("intent"))
                try:
                    event = COMMAND_BUS.enqueue("structured-agent-action", intent, require_browser=True)
                except RuntimeError as error:
                    self.json_response(409, {"error": str(error)})
                    return
                self.json_response(202, {"accepted": True, "applied": False, "event": event})
                return
            response = parse_command(body.get("command", ""), body.get("current_module", "physics"))
            if path == "/api/mark/dispatch":
                if response.get("action") in {"error", "unrecognized", "help"}:
                    self.json_response(422, {"error": response["message"]})
                else:
                    event = COMMAND_BUS.enqueue(body["command"], response)
                    self.json_response(202, {"accepted": True, "applied": False, "event": event})
            else:
                self.json_response(200, response)
        except PermissionError as error:
            self.json_response(403, {"error": str(error)})
        except (ValueError, TypeError, json.JSONDecodeError) as error:
            self.json_response(400, {"error": str(error)})
        except sqlite3.Error:
            self.json_response(500, {"error": "Could not write experiment database."})

    def do_DELETE(self):
        try:
            self.validate_origin()
        except PermissionError as error:
            self.json_response(403, {"error": str(error)})
            return
        path = urlsplit(self.path).path
        if path.startswith("/api/runs/"):
            try:
                run_id = int(path.rsplit("/", 1)[1])
                if run_id <= 0:
                    raise ValueError
            except ValueError:
                self.json_response(400, {"error": "Invalid run ID"})
                return
            if delete_run(run_id):
                self.json_response(200, {"deleted": True})
            else:
                self.json_response(404, {"error": "Run not found"})
            return
        self.json_response(404, {"error": "Endpoint not found"})


def main():
    arg_parser = argparse.ArgumentParser(description="Local MARK Science Lab")
    arg_parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: loopback only)")
    arg_parser.add_argument("--port", type=int, default=8765)
    arg_parser.add_argument("--open-browser", action="store_true")
    arg_parser.add_argument("--allow-lan", action="store_true", help="Explicitly allow unauthenticated LAN clients (use on trusted networks only)")
    arg_parser.add_argument("--vision",action="store_true")
    args = arg_parser.parse_args()
    global VISION_KEY
    if args.vision:
        if args.host!="127.0.0.1":
            arg_parser.error("Vision requires loopback")
        VISION_KEY=secrets.token_urlsafe(24)
    if args.host not in {"localhost", "127.0.0.1", "::1"} and not args.allow_lan:
        arg_parser.error("Non-local bind needs --allow-lan. This development API has no authentication.")
    if args.port < 1 or args.port > 65535:
        arg_parser.error("Port must be between 1 and 65535")
    connect_db().close()
    host = args.host
    with ThreadingHTTPServer((host, args.port), LabHandler) as server:
        url = f"http://127.0.0.1:{args.port}"
        print(f"\nMARK Science Lab v{VERSION}\nWeb: {url}\nStop: Ctrl+C\n")
        if args.open_browser:
            webbrowser.open(url+("/#vision="+VISION_KEY if VISION_KEY else ""))
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nStopping server...")


if __name__ == "__main__":
    main()
