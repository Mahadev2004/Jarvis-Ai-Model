"""Native companion routes attached to the same Live dashboard and command queue."""
import asyncio
import hashlib
import secrets
import ssl
import threading
import time
from collections import deque
from pathlib import Path

from fastapi import Request, HTTPException

if __package__:
    from .link_exchange import Exchange,OPS,advertise,ask_local
    from .phone_shortcuts import DESTINATIONS,launch
else:
    from link_exchange import Exchange,OPS,advertise,ask_local
    from phone_shortcuts import DESTINATIONS,launch

ACTIONS=(*DESTINATIONS,"share","camera","mic","screen","media","find","battery","timer","clock","wifi","whatsapp")
LABELS={"whatsapp":"WhatsApp","messages":"Messages","gmail":"Gmail","telegram":"Telegram",
        "signal":"Signal","slack":"Slack","instagram":"Instagram","calendar":"Calendar","teams":"Teams"}
def digest(value):
    return hashlib.sha256(value.encode('utf8')).hexdigest()

class Link:
    def __init__(self,folder,locked,notify):
        self.file=Path(folder)/"jarvis-companion.sha256"
        self.vpn_pair=None
        self.session_locked=False
        self.locked=lambda:self.session_locked or locked()
        self.notify=notify
        self.unlock_stamp=None
        self.watch_file=Path(folder)/"link-unlock-alerts"
        self.watch=self.watch_file.is_file()
        self.lock=threading.RLock()
        self.credential=self.file.read_text().strip() if self.file.exists() else ""
        self.exchange=Exchange(self)
        self.inbox=None
        self.pending=None
        self.last=0
        self.battery=-1
        self.tasks=deque(maxlen=8)
        self.replies=deque(maxlen=10)
        self.seq=0
        self.notice_times=deque(maxlen=10)
        self.session=secrets.token_hex(8)
        self.ready=lambda:False

    def watch_unlocks(self,enable):
        with self.lock:
            if enable and self.credential:
                self.watch_file.touch()
                self.watch=True
            else:
                self.watch_file.unlink(missing_ok=True)
                self.watch=False
                self.unlock_stamp=None

    def unlocked(self):
        with self.lock:
            if self.credential and self.watch:self.unlock_stamp=int(time.time())

    def forget(self):
        with self.lock:
            self.watch_unlocks(False)
            self.exchange.reset()
            self.file.unlink(missing_ok=True)
            self.credential=""
            self.pending=None
            self.tasks.clear()
            self.replies.clear()
            self.last=0
            self.battery=-1

    def issue(self,key,cert):
        fingerprint=hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()
        proof=secrets.token_urlsafe(24)
        with self.lock:
            self.pending=(key,proof,time.monotonic()+600)
        return "#pin="+fingerprint+"&proof="+proof

    def pair(self,dashboard,body):
        with self.lock:
            if not self.pending or self.locked():raise HTTPException(403)
            key,proof,expiry=self.pending
            if (time.monotonic()>=expiry or body.get("key")!=key or body.get("proof")!=proof
                or dashboard._pending_keys.get(key,0)<=time.time()):raise HTTPException(403)
            token=secrets.token_urlsafe(40)
            tmp=self.file.with_suffix('.new')
            tmp.write_text(digest(token))
            tmp.chmod(0o600)
            self.watch_unlocks(False)
            tmp.replace(self.file)
            self.exchange.reset()
            self.credential=digest(token)
            dashboard._pending_keys.pop(key,None)
            self.pending=None
            self.tasks.clear()
            self.replies.clear()
            self.battery=-1
            self.last=time.monotonic()
            self.notify("Android paired to JARVIS")
            return {"token":token}

    def reply(self,msg):
        if msg.get("type")=="log" and msg.get("speaker")=="jarvis":
            with self.lock:
                if self.credential and not self.locked() and time.monotonic()-self.last<120:
                    self.seq+=1
                    self.replies.append((self.seq,time.monotonic(),str(msg.get("text",""))[:3000]))

    def request(self,parameters):
        action=parameters.get("action")
        with self.lock:
            if isinstance(action,str) and action in DESTINATIONS and not self.locked():
                return launch(action)
            if self.locked() or not self.credential or time.monotonic()-self.last>50:
                return "Phone unavailable. Open JARVIS Link or enable background connection."
            if action=="battery":
                return f"Phone battery {self.battery}%" if self.battery>=0 else "Battery unavailable"
            if action not in ACTIONS:return "Unsupported phone action"
            minutes=parameters.get("minutes",5)
            if action=="timer" and (type(minutes)!=int or not 1<=minutes<=120):
                return "Specify 1 to 120 minutes"
            if len(self.tasks)>=8:return "Phone busy"
            self.tasks.append((time.monotonic(),{"action":action,"minutes":minutes if action=="timer" else 0}))
            return "Request queued for the phone. Do not claim completion. App launches and timers need a tap on the phone."

    def attach(self,server,app):
        @app.post("/api/companion/{op}")
        async def route(op:str,req:Request):
            if req.url.scheme!="https" or req.headers.get("origin"):raise HTTPException(403)
            limit=540000 if op in ("stream","push") else 16384 if op=="clip" else 8192
            if not req.headers.get("content-length","").isdigit() or int(req.headers["content-length"])>limit:raise HTTPException(413)
            if op=="hello":return {"version":6}
            if op in OPS:
                auth=req.headers.get("authorization","")
                if not self.credential or not auth.startswith("Bearer ") or not secrets.compare_digest(self.credential,digest(auth[7:])):
                    raise HTTPException(401)
            body=await req.json()
            if not isinstance(body,dict):raise HTTPException(400)
            if op=="pair":return self.pair(server,body)
            if op=="ollama":
                text=body.get("text")
                if not isinstance(text,str) or not 1<=len(text)<=4000:raise HTTPException(400)
                with self.lock:
                    ticket=self.exchange.grants.get("ollama")
                    if not self.exchange.active("ollama") or self.credential!=digest(auth[7:]):raise HTTPException(403)
                    if getattr(self,"asking",False):raise HTTPException(429)
                    self.asking=True
                try:
                    answer=await asyncio.to_thread(ask_local,text)
                    with self.lock:
                        if not self.exchange.active("ollama") or ticket!=self.exchange.grants.get("ollama"):raise HTTPException(403)
                        return answer
                finally:self.asking=False
            with self.lock:
                auth=req.headers.get("authorization","")
                if not self.credential or not auth.startswith("Bearer ") or not secrets.compare_digest(self.credential,digest(auth[7:])):
                    raise HTTPException(401)
                if op=="forget":
                    self.forget()
                    return {"ok":True}
                if self.locked():raise HTTPException(423)
                now=time.monotonic()
                self.last=now
                if op in OPS:
                    return self.exchange.dispatch(op,body)
                if op=="shortcut":
                    action=body.get("action")
                    if not isinstance(action,str) or action not in DESTINATIONS:raise HTTPException(400)
                    if not self.exchange.active("media"):raise HTTPException(403)
                    return {"result":launch(action)}
                if op=="poll":
                    battery=body.get("battery",-1)
                    if type(battery)==int and 0<=battery<=100:self.battery=battery
                    after=body.get("after",0)
                    if type(after)!=int:raise HTTPException(400)
                    if body.get("session")!=self.session:after=0
                    data={"session":self.session,"ready":bool(self.ready()),"tasks":[v for t,v in self.tasks if now-t<45],
                          "replies":[{"id":i,"text":s} for i,t,s in self.replies if i>after and now-t<120] if body.get("visible") is True else []}
                    if self.watch and self.unlock_stamp:
                        data["tasks"].append({"action":"unlock_alert","time":self.unlock_stamp})
                        self.unlock_stamp=None
                    self.tasks.clear()
                    return data
                if op=="inbox":
                    if self.inbox is None:
                        if __package__:
                            from .project_hub import Notebook
                        else:
                            from project_hub import Notebook
                        self.inbox=Notebook()
                    kind=body.get("kind")
                    if kind!="counts":
                        value=body.get("text")
                        if kind not in ("Note","Task") or not isinstance(value,str) or not 1<=len(value.strip())<=1200:
                            raise HTTPException(400)
                        self.inbox.add("Phone inbox",value,kind)
                        self.notify("Phone inbox · "+kind+" received")
                    totals=self.inbox.query("SELECT count(*) AS total, sum(state='Open') AS pending FROM records WHERE project='Phone inbox'")[0]
                    return {"summary":f"Phone inbox · {totals['total']} entries · {totals['pending'] or 0} open tasks"}
                if op=="command":
                    text=body.get("text")
                    if not isinstance(text,str) or not 0<len(text.strip())<=1200:raise HTTPException(400)
                    if not self.ready():raise HTTPException(503)
                    if server._command_queue.qsize()>=5:raise HTTPException(429)
                    server._command_queue.put_nowait(text.strip())
                    if server._wake_callback:server._wake_callback()
                    return {"queued":True}
                if op=="notice":
                    label=LABELS.get(str(body.get("app","")))
                    if not label:raise HTTPException(400)
                    if len(self.notice_times)==10 and now-self.notice_times[0]<30:raise HTTPException(429)
                    self.notice_times.append(now)
                    self.notify("Phone  ·  "+label+" notification")
                    return {"ok":True}
                raise HTTPException(404)
        return app

def install(main,notify):
    from dashboard import server
    from core.action_loader import ActionRecord
    folder=server.BASE_DIR/"config"
    folder.mkdir(exist_ok=True)
    link=Link(folder,main.inputlock.held,notify)
    class Dashboard(server.DashboardServer):
        @staticmethod
        def _ssl_enabled():return True

        def _build_app(self):
            css=Path(__file__).with_name("vision_web.css")
            if css.is_file():
                style='<style id="vision-glass">'+css.read_text(encoding="utf8")+'</style>'
                for attr in ("_app_html","_login_html"):
                    doc=getattr(self,attr,"")
                    if doc and 'id="vision-glass"' not in doc:
                        setattr(self,attr,doc.replace("</head>",style+"</head>",1))
            return link.attach(self,super()._build_app())

        async def serve(self):
            if not server._ensure_certs():
                notify("Pairing disabled · TLS certificate unavailable")
                return
            advertise(link)
            await super().serve()

        async def broadcast(self,msg):
            link.reply(msg)
            await super().broadcast(msg)

    server.DashboardServer=Dashboard
    class Live(main.JarvisLive):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            link.ready=lambda:bool(getattr(self,"session",None))
        def _make_remote_key(self):
            result=super()._make_remote_key()
            if not result:return result
            url,key,auto,manual,error=result
            cert=folder/"certs/jarvis.crt"
            if not cert.exists():return None
            with link.lock:
                preferred,link.vpn_pair=link.vpn_pair,None
            if preferred and preferred[1]>time.monotonic():
                if __package__:
                    from .link_vpn import pair_url
                else:
                    from link_vpn import pair_url
                try:auto=pair_url(auto,preferred[0])
                except ValueError:
                    notify("VPN QR unavailable. Check Tailscale and try again.")
                    return None
            return url,key,auto+link.issue(key,cert),manual,error
    main.JarvisLive=Live
    discover=main.discover_actions
    def with_phone(*args,**kwargs):
        registry=discover(*args,**kwargs)
        registry._actions["jarvis_phone"]=ActionRecord(name="jarvis_phone",valid=True,tier="core",
            description="Open Microsoft Phone Link (phone_link) for clipboard or screenshots, mobile_devices for connected phone camera settings, windows_camera to open Windows Camera, or camera_settings or clipboard_settings. Only at the user's explicit request, check Android phone battery, find by sound, or request phone file sharing, camera, mic, screen sharing, media controls, timer, clock, WiFi settings or WhatsApp on the phone. A queued action is pending.",
            parameters={"type":"OBJECT","properties":{"action":{"type":"STRING","enum":list(ACTIONS)},"minutes":{"type":"INTEGER"}},"required":["action"]},handler=link.request)
        return registry
    main.discover_actions=with_phone
    return link
