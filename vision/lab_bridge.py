"""One session per assistant. No file access, model keys or shell commands."""
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hmac
import json
import re
import secrets
import threading
import time

ORIGINS = {n: f"https://jarvis-{n}.clymber-lab.workers.dev"
           for n in ("cosmos", "genesis", "forge", "nexus")}
ACTIONS = (
    r"pause|resume|play|reset|restart|next|previous|save snapshot|save run|"
    r"zoom in|zoom out|rotate left|rotate right|train|train network|undo|"
    r"measure|apply [hxyzst](?: gate)?|show (?:water|methane|ammonia|carbon dioxide)|"
    r"(?:set |change )?(?:star mass|mass|speed|gravity|length|angle|tilt|twist|"
    r"amplitude|frequency|source a|source b|rate|heart rate|learning rate|"
    r"force|span|separation|harmonic|throat|energy|rho|modulus|stroke width|inclination|elevation) (?:to )?\d{1,4}(?:\.\d{1,4})?"
)


def command(text):
    text = re.sub(r"\s+", " ", text.lower().strip().strip(".,!?।"))
    text = re.sub(r"^(?:hey )?(?:jarvis|sakha|jervis)[, ]+", "", text)
    text = re.sub(r"^(?:please )?(?:lab |simulation )?", "", text)
    text = re.sub(r" (?:the )?simulation$", "", text)
    text = re.sub(r" (?:solar masses|degrees|epochs|hertz|meters|metres)$", "", text)
    text = re.sub(r"\b(zero|one|two|three|four|five|six|seven|eight|nine|ten)\b",
                  lambda m: str("zero one two three four five six seven eight nine ten".split().index(m[0])), text)
    text = re.sub(r"(\d) point (\d)", r"\1.\2", text)
    return text if re.fullmatch(ACTIONS, text) else None


class Bridge:
    def __init__(self):
        self.condition = threading.Condition()
        self.tokens = {}
        self.queues = {}
        self.seen = {}
        self.snapshots = deque(maxlen=100)
        self.active = None
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.bridge = self
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def link(self, site):
        with self.condition:
            self.tokens[site] = secrets.token_urlsafe(32)
            self.queues[site] = deque(maxlen=16)
            self.active = site
            self.seen[site] = time.monotonic()
            self.condition.notify_all()
            return f"{self.server.server_port}.{self.tokens[site]}"

    def send(self, text):
        action = command(text)
        with self.condition:
            if not action or not self.active or time.monotonic()-self.seen[self.active] > 18:
                return None
            self.queues[self.active].append((time.monotonic(),action))
            self.condition.notify_all()
            return f"Sent to {self.active.title()}: {action}"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def setup(self):
        super().setup()
        self.connection.settimeout(15)

    def reply(self, status, obj=None):
        self.send_response(status)
        if getattr(self, "site", None):
            self.send_header("Access-Control-Allow-Origin", ORIGINS[self.site])
            self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
            self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
            self.send_header("Access-Control-Allow-Private-Network", "true")
            self.send_header("Access-Control-Max-Age", "600")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        if obj is not None:
            try:
                self.wfile.write(json.dumps(obj).encode())
            except OSError:
                pass

    def do_OPTIONS(self):
        self.do_POST()

    def do_POST(self):
        b = self.server.bridge
        site = self.site = next((s for s,u in ORIGINS.items() if u == self.headers.get("Origin")), None)
        if not site or self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}" or self.path not in ("/poll","/snapshot","/focus"):
            return self.reply(403)
        if self.command == "OPTIONS":
            return self.reply(204)
        token = b.tokens.get(site)
        if not token or not hmac.compare_digest(self.headers.get("Authorization","").encode(),("Bearer "+token).encode()):
            return self.reply(403)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 <= size <= 8192:
                raise ValueError()
            data = json.loads(self.rfile.read(size) or b'{}')
            if not isinstance(data,dict):
                raise ValueError()
        except (ValueError, OSError, RecursionError):
            return self.reply(400)
        with b.condition:
            if token != b.tokens[site]:
                return self.reply(403)
            if self.path == "/snapshot":
                if site == "nexus" or not all(isinstance(data.get(k),str) for k in ("date","mode","result")):
                    return self.reply(400)
                b.snapshots.append(dict(site=site.title(),date=data["date"][:40],mode=data["mode"][:32],result=data["result"][:1024]))
                b.condition.notify_all()
                result = {}
            elif self.path == "/focus":
                b.active = site
                b.seen[site] = time.monotonic()
                result = {}
            else:
                b.seen[site] = time.monotonic()
                def ready():
                    return (token != b.tokens[site] or b.queues[site] or
                            site=="nexus" and b.snapshots and data.get("cursor")!=b.snapshots[-1]["date"])
                b.condition.wait_for(ready, timeout=8)
                if token != b.tokens[site]:
                    return self.reply(403)
                result = {"actions":[v for stamp,v in b.queues[site] if time.monotonic()-stamp<15]}
                b.queues[site].clear()
                if site=="nexus" and b.snapshots and data.get("cursor")!=b.snapshots[-1]["date"]:
                    result["runs"]=list(b.snapshots)
        self.reply(200,result)


_session = None


def pair(site):
    global _session
    if _session is None:
        _session = Bridge()
    return _session.link(site)


def control(text):
    if _session:
        return _session.send(text)
