"""Bounded loopback service for the bundled virtual lab; inert until started.

Only fixed assets and a small scene-data API are exposed. This is not a generic
file server, code runner, Mark command relay, or camera capture service.
"""
from __future__ import annotations

import atexit
import copy
from datetime import datetime, timezone
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import secrets
import socket
import stat
import threading
import time
from urllib.parse import urlsplit


ASSET_ROOT = Path(__file__).resolve().parent / "_virtual_lab_assets"
ASSETS = {
    "index.html": "text/html; charset=utf-8",
    "style.css": "text/css; charset=utf-8",
    "app.js": "text/javascript; charset=utf-8",
    "lab_math.js": "text/javascript; charset=utf-8",
    "gestures.js": "text/javascript; charset=utf-8",
    "hand_worker.js": "text/javascript; charset=utf-8",
    "vendor/three.module.js": "text/javascript; charset=utf-8",
    "vendor/three.core.js": "text/javascript; charset=utf-8",
    "vendor/THIRD-PARTY-NOTICES.txt": "text/plain; charset=utf-8",
    "vendor/THREE-LICENSE.txt": "text/plain; charset=utf-8",
    "vendor/MEDIAPIPE-LICENSE.txt": "text/plain; charset=utf-8",
    "vendor/vision_bundle.mjs": "text/javascript; charset=utf-8",
    "vendor/wasm/vision_wasm_internal.js": "text/javascript; charset=utf-8",
    "vendor/wasm/vision_wasm_internal.wasm": "application/wasm",
    "vendor/wasm/vision_wasm_nosimd_internal.js": "text/javascript; charset=utf-8",
    "vendor/wasm/vision_wasm_nosimd_internal.wasm": "application/wasm",
    "vendor/hand_landmarker.task": "application/octet-stream",
}
MAX_ASSET_BYTES = 32 * 1024 * 1024
MAX_TOTAL_ASSET_BYTES = 96 * 1024 * 1024
MAX_PATCH_BYTES = 4096
MAX_BODY_BYTES = 8192
MAX_HEADER_BYTES = 8192
MAX_REQUEST_LINE_BYTES = 2048
MAX_CLIENTS = 6
REQUEST_SECONDS = 10.0
SOCKET_SECONDS = 3.0
IDLE_SECONDS = 30 * 60.0
MAX_REVISION = 2 ** 53 - 1
HEARTBEAT_STALE_SECONDS = 10.0
CSP = (
    "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; "
    "style-src 'self'; worker-src 'self'; connect-src 'self'; "
    "img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self'; "
    "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'"
)
DEFAULT_PARAMS = {
    "mobius": {"width": 0.36, "twists": 1, "speed": 0.35},
    "tesseract": {"angle": 0.6, "speed": 0.3},
    "orbit": {"a": 1.0, "e": 0.0167, "mass": 1.0, "speed": 0.12},
}
_RANGES = {
    "mobius": {"width": (0.1, 0.65), "speed": (0, 2)},
    "tesseract": {"angle": (0, 6.283185307), "speed": (0, 2)},
    "orbit": {"a": (0.4, 4), "e": (0, 0.85), "mass": (0.2, 4), "speed": (0, 2)},
}
_VIEW_RANGES = {"yaw": (-1000, 1000), "pitch": (-1.4, 1.4), "zoom": (0.6, 2.5)}


class LabError(ValueError):
    """A fixed, user-readable diagnostic with no token or private path."""


class RevisionConflict(LabError):
    def __init__(self, state):
        super().__init__("The scene changed; read the current revision before retrying.")
        self.state = state


def _stamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def json_bytes(value, *, pretty=False):
    try:
        return json.dumps(value, ensure_ascii=False, allow_nan=False,
                          indent=2 if pretty else None,
                          separators=None if pretty else (",", ":")).encode("utf-8")
    except (TypeError, ValueError, OverflowError, RecursionError, UnicodeError):
        raise LabError("Use bounded JSON scene data without non-finite numbers.") from None


def _pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise LabError("Duplicate JSON keys are not supported.")
        result[key] = value
    return result


def _constant(_):
    raise LabError("Non-finite JSON numbers are not supported.")


def parse_json(raw):
    try:
        if isinstance(raw, bytes):
            raw = raw.decode("utf-8")
        return json.loads(raw, object_pairs_hook=_pairs, parse_constant=_constant)
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise LabError("Provide valid UTF-8 JSON without duplicate keys or non-finite numbers.") from None


def parse_patch(text):
    if not isinstance(text, str):
        raise LabError("configure requires patch_json containing a JSON object.")
    try:
        size = len(text.encode("utf-8"))
    except UnicodeError:
        raise LabError("patch_json must be valid UTF-8 text.") from None
    if not 1 <= size <= MAX_PATCH_BYTES:
        raise LabError("patch_json must contain 1–4096 UTF-8 bytes.")
    value = parse_json(text)
    _patch_shape(value)
    return value


def _patch_shape(patch):
    if (not isinstance(patch, dict) or not patch
            or set(patch) - {"scene", "params", "view", "paused"}):
        raise LabError("A patch must contain only scene, params, view or paused.")
    if len(json_bytes(patch)) > MAX_PATCH_BYTES:
        raise LabError("The scene patch exceeds 4096 UTF-8 bytes.")


def _number(value, low, high):
    if type(value) not in (int, float):
        raise LabError("Scene numbers must be finite numbers in their documented ranges.")
    try:
        number = float(value)
    except (OverflowError, ValueError):
        raise LabError("Scene numbers must be finite numbers in their documented ranges.") from None
    if not math.isfinite(number) or not low <= number <= high:
        raise LabError("A scene number is outside its documented range.")
    return number


def _revision(value):
    if type(value) is not int or not 0 <= value <= MAX_REVISION:
        raise LabError("expected_revision must be a non-negative safe integer.")
    return value


def _merge(state, patch):
    _patch_shape(patch)
    candidate = copy.deepcopy(state)
    scene = patch.get("scene", state["scene"])
    if not isinstance(scene, str) or scene not in DEFAULT_PARAMS:
        raise LabError("scene must be mobius, tesseract or orbit.")
    if scene != state["scene"]:
        candidate["scene"] = scene
        candidate["params"] = dict(DEFAULT_PARAMS[scene])
    if "params" in patch:
        params = patch["params"]
        if not isinstance(params, dict) or set(params) - set(DEFAULT_PARAMS[scene]):
            raise LabError("params contains fields not supported by the selected scene.")
        for key, value in params.items():
            if key == "twists":
                if type(value) is not int or value not in (1, 3):
                    raise LabError("Mobius twists must be integer 1 or 3.")
                candidate["params"][key] = value
            else:
                candidate["params"][key] = _number(value, *_RANGES[scene][key])
    if "view" in patch:
        view = patch["view"]
        if not isinstance(view, dict) or set(view) - set(_VIEW_RANGES):
            raise LabError("view accepts only yaw, pitch and zoom.")
        for key, value in view.items():
            candidate["view"][key] = _number(value, *_VIEW_RANGES[key])
    if "paused" in patch:
        if type(patch["paused"]) is not bool:
            raise LabError("paused must be true or false.")
        candidate["paused"] = patch["paused"]
    return candidate


class SceneState:
    """One lock serializes browser and native updates; callers get copies."""

    def __init__(self):
        self._lock = threading.RLock()
        self._state = {"schema_version": 1, "revision": 0, "scene": "mobius",
                       "params": dict(DEFAULT_PARAMS["mobius"]),
                       "view": {"yaw": 0.35, "pitch": 0.25, "zoom": 1.0}, "paused": False}

    def snapshot(self):
        with self._lock:
            return copy.deepcopy(self._state)

    def configure(self, patch, expected_revision=None):
        if expected_revision is not None:
            _revision(expected_revision)
        with self._lock:
            candidate = _merge(self._state, patch)
            if expected_revision is not None and expected_revision != self._state["revision"]:
                raise RevisionConflict(copy.deepcopy(self._state))
            if candidate != self._state:
                if self._state["revision"] == MAX_REVISION:
                    raise LabError("This session reached its revision limit; reopen the lab.")
                candidate["revision"] += 1
                self._state = candidate
            return copy.deepcopy(self._state)


def _is_link(path):
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def _asset_file(root, name):
    if name not in ASSETS:
        raise LabError("The requested lab asset is not available.")
    current = root
    if _is_link(current):
        raise LabError("Lab asset folders and files cannot be links.")
    for part in name.split("/"):
        current = current / part
        if _is_link(current):
            raise LabError("Lab asset folders and files cannot be links.")
    current.resolve(strict=True).relative_to(root)
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    stream = os.fdopen(os.open(current, flags), "rb")
    try:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= MAX_ASSET_BYTES:
            raise LabError("A bundled lab asset is missing, empty, oversized or not a regular file.")
    except BaseException:
        stream.close()
        raise
    return stream, info.st_size


class _HeaderReader:
    """Bound the total HTTP header bytes consumed by the stdlib parser."""
    def __init__(self, stream):
        self.stream, self.remaining = stream, MAX_HEADER_BYTES

    def readline(self, limit=-1):
        cap = self.remaining + 1
        data = self.stream.readline(min(cap, limit) if limit >= 0 else cap)
        self.remaining -= len(data)
        if self.remaining < 0:
            raise http.client.LineTooLong("headers")
        return data


class _HTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False
    allow_reuse_address = False
    request_queue_size = 8

    def __init__(self, owner):
        self.owner = owner
        self._slots = threading.BoundedSemaphore(MAX_CLIENTS)
        self._clients, self._clients_lock = set(), threading.Lock()
        super().__init__(("127.0.0.1", 0), _Handler)
        self.timeout = 0.2

    @staticmethod
    def _abort(request):
        try:
            request.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            request.close()
        except OSError:
            pass

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self._abort(request)
            return
        request.settimeout(SOCKET_SECONDS)
        with self._clients_lock:
            self._clients.add(request)
        try:
            super().process_request(request, client_address)
        except BaseException:
            with self._clients_lock:
                self._clients.discard(request)
            self._slots.release()
            self._abort(request)
            raise

    def process_request_thread(self, request, client_address):
        timer = threading.Timer(REQUEST_SECONDS, self._abort, args=(request,))
        timer.daemon = True
        timer.start()
        try:
            super().process_request_thread(request, client_address)
        finally:
            timer.cancel()
            with self._clients_lock:
                self._clients.discard(request)
            self._slots.release()

    def close_clients(self):
        with self._clients_lock:
            clients = list(self._clients)
        for request in clients:
            self._abort(request)

    def handle_error(self, request, client_address):
        pass  # Never log paths containing a capability token or request bodies.


class _Handler(BaseHTTPRequestHandler):
    server_version = "MarkVirtualLab/1"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def parse_request(self):
        if len(self.raw_requestline) > MAX_REQUEST_LINE_BYTES:
            self.request_version = "HTTP/1.0"
            self.requestline = ""
            self.command = ""
            self.send_error(414)
            return False
        original = self.rfile
        self.rfile = _HeaderReader(original)
        try:
            valid = super().parse_request()
        finally:
            self.rfile = original
        self.close_connection = True
        return valid

    def handle_expect_100(self):
        self.send_error(417)
        return False

    def _headers(self, code, length, content_type):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Connection", "close")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Permissions-Policy", "camera=(self), microphone=(), fullscreen=(self)")
        self.end_headers()
        self.close_connection = True

    def _json(self, code, value):
        raw = json_bytes(value)
        self._headers(code, len(raw), "application/json; charset=utf-8")
        self.wfile.write(raw)

    def send_error(self, code, message=None, explain=None):
        self._json(code, {"error": "The local lab request was rejected."})

    def _route(self):
        owner = self.server.owner
        hosts = self.headers.get_all("Host", [])
        origins = self.headers.get_all("Origin", [])
        if hosts != [owner.authority] or (origins and origins != [owner.origin]):
            self.send_error(403)
            return None
        if self.command == "POST" and origins != [owner.origin]:
            self.send_error(403)
            return None
        if not owner.running:
            self.send_error(410)
            return None
        try:
            url = urlsplit(self.path)
            if url.scheme or url.netloc or "?" in self.path or "#" in self.path or "%" in self.path:
                raise ValueError
            parts = url.path.split("/", 2)
            if (len(parts) != 3 or parts[0] or not parts[1].isascii()
                    or not secrets.compare_digest(parts[1], owner._token)):
                raise ValueError
        except (ValueError, TypeError):
            self.send_error(404)
            return None
        owner.touch()
        return parts[2]

    def do_GET(self):
        route = self._route()
        if route is None:
            return
        if self.headers.get("Transfer-Encoding") or self.headers.get("Content-Length", "0") != "0":
            self.send_error(400)
            return
        if route == "api/state":
            self._json(200, self.server.owner.snapshot())
            return
        name = route or "index.html"
        if name not in ASSETS:
            self.send_error(404)
            return
        try:
            stream, size = _asset_file(self.server.owner.asset_root, name)
        except (OSError, ValueError, RuntimeError):
            self.send_error(404)
            return
        with stream:
            self._headers(200, size, ASSETS[name])
            remaining = size
            while remaining:
                chunk = stream.read(min(65536, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def _body(self):
        lengths = self.headers.get_all("Content-Length", [])
        types = self.headers.get_all("Content-Type", [])
        if (self.headers.get_all("Transfer-Encoding") or len(lengths) != 1
                or len(types) != 1 or types[0].lower().replace(" ", "") not in
                {"application/json", "application/json;charset=utf-8"}):
            raise LabError("A single bounded application/json body is required.")
        if not lengths[0].isascii() or not lengths[0].isdigit():
            raise LabError("Invalid JSON body length.")
        length = int(lengths[0])
        if not 1 <= length <= MAX_BODY_BYTES:
            raise LabError("The JSON request body exceeds its limit.")
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise LabError("The JSON request body was incomplete.")
        return parse_json(raw)

    def do_POST(self):
        route = self._route()
        if route is None:
            return
        if route not in {"api/state", "api/heartbeat"}:
            self.send_error(404)
            return
        try:
            value = self._body()
            if route == "api/state":
                if not isinstance(value, dict) or set(value) != {"expected_revision", "patch"}:
                    raise LabError("State updates require expected_revision and patch.")
                _revision(value["expected_revision"])
                result = self.server.owner.configure(value["patch"], value["expected_revision"])
            else:
                self.server.owner.heartbeat(value)
                result = {"ok": True}
        except RevisionConflict as exc:
            self._json(409, exc.state)
        except (ValueError, TypeError, OverflowError, RecursionError):
            self.send_error(400)
        else:
            self._json(200, result)


class LabServer:
    def __init__(self, asset_root=None, *, idle_seconds=IDLE_SECONDS):
        self.asset_root = Path(asset_root) if asset_root is not None else ASSET_ROOT
        self._idle_seconds = _number(idle_seconds, 0.05, IDLE_SECONDS)
        self._state = SceneState()
        self._token = secrets.token_urlsafe(32)
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread = None
        self._http = None
        self._last_activity = time.monotonic()
        self._created_utc = _stamp()
        self._heartbeat = None
        self._heartbeat_at = None
        self._stop_reason = None

    @property
    def authority(self):
        if self._http is None:
            raise LabError("The local lab is not running.")
        return "127.0.0.1:" + str(self._http.server_address[1])

    @property
    def origin(self):
        return "http://" + self.authority

    @property
    def url(self):
        return self.origin + "/" + self._token + "/"

    @property
    def running(self):
        return (self._thread is not None and self._thread.is_alive() and not self._stop.is_set()
                and time.monotonic() - self._last_activity < self._idle_seconds)

    def touch(self):
        with self._lock:
            self._last_activity = time.monotonic()

    def _require_running(self):
        if not self.running:
            raise LabError("The virtual lab is not running. Open it first.")

    def start(self):
        if self._thread is not None:
            raise LabError("A stopped lab instance cannot be reused; create a new session.")
        try:
            if _is_link(self.asset_root) or not self.asset_root.is_dir():
                raise LabError("The bundled lab assets are missing or linked.")
            self.asset_root = self.asset_root.resolve(strict=True)
            total = 0
            for name in ASSETS:
                stream, size = _asset_file(self.asset_root, name)
                stream.close()
                total += size
            if total > MAX_TOTAL_ASSET_BYTES:
                raise LabError("The bundled lab assets exceed their total size limit.")
            self._http = _HTTPServer(self)
        except (OSError, ValueError, RuntimeError):
            raise LabError("The lab could not start. Install its complete ordinary asset files and check local loopback availability.") from None
        self.touch()
        self._thread = threading.Thread(target=self._serve, name="mark-virtual-lab", daemon=True)
        try:
            self._thread.start()
        except RuntimeError:
            self._http.server_close()
            raise LabError("The local lab server thread could not start.") from None
        return self

    def _serve(self):
        try:
            while not self._stop.is_set():
                if time.monotonic() - self._last_activity >= self._idle_seconds:
                    self._stop_reason = "idle_timeout"
                    break
                self._http.handle_request()
        except (OSError, ValueError):
            if not self._stop.is_set():
                self._stop_reason = "listener_stopped"
        finally:
            self._stop.set()
            self._http.close_clients()
            self._http.server_close()

    def stop(self):
        self._stop_reason = self._stop_reason or "requested"
        self._stop.set()
        if self._http is not None:
            self._http.close_clients()
            self._http.server_close()
        if self._thread is not None and self._thread is not threading.current_thread():
            self._thread.join(timeout=1)

    def snapshot(self):
        self._require_running()
        return self._state.snapshot()

    def configure(self, patch, expected_revision=None):
        self._require_running()
        result = self._state.configure(patch, expected_revision)
        self.touch()
        return result

    def heartbeat(self, value):
        if (not isinstance(value, dict) or set(value) != {"camera_active", "tracking_active", "hands"}
                or type(value["camera_active"]) is not bool or type(value["tracking_active"]) is not bool
                or type(value["hands"]) is not int or not 0 <= value["hands"] <= 2):
            raise LabError("Heartbeat requires two booleans and hands as integer 0–2.")
        self._require_running()
        with self._lock:
            self._heartbeat = {**value, "received_utc": _stamp()}
            self._heartbeat_at = time.monotonic()
        self.touch()

    def status(self):
        with self._lock:
            age = None if self._heartbeat_at is None else max(0, time.monotonic() - self._heartbeat_at)
            browser = copy.deepcopy(self._heartbeat)
        return {"server_running": bool(self.running), "origin": self.origin if self._http else None,
                "created_utc": self._created_utc, "idle_timeout_seconds": self._idle_seconds,
                "state": self._state.snapshot(), "browser_report": browser,
                "browser_report_age_seconds": None if age is None else round(age, 3),
                "browser_report_stale": age is None or age > HEARTBEAT_STALE_SECONDS,
                "camera_independently_verified": False,
                "scope": "Browser reports are not independent camera or gesture verification. Camera frames are not accepted by this service."}


_SERVER = None
_SERVER_LOCK = threading.Lock()


def start_server():
    global _SERVER
    with _SERVER_LOCK:
        if _SERVER is not None and _SERVER.running:
            _SERVER.touch()
            return _SERVER
        if _SERVER is not None:
            _SERVER.stop()
        _SERVER = LabServer().start()
        return _SERVER


def current_server():
    with _SERVER_LOCK:
        return _SERVER if _SERVER is not None and _SERVER.running else None


def stop_server():
    global _SERVER
    with _SERVER_LOCK:
        server, _SERVER = _SERVER, None
        if server is not None:
            server.stop()
        return server is not None


atexit.register(stop_server)
