"""Paired Link operations. No arbitrary host paths or background capture."""
import base64
import binascii
import hashlib
import ipaddress
import os
from pathlib import Path
import queue
import re
import secrets
import shutil
import socket
import threading
import time

from fastapi import HTTPException

LIMIT = 196608
MAX = 1024**3
OPS = {"listen","webcam_request","ollama","offer","push","finish","catalog","pull","clip","paste","display","stream","input","health"}
MEDIA = {"play","next","previous","louder","quieter","mute","lock","ring"}
STREAMS = {"camera","screen","mic"}
INPUT = {"move","tap","scroll","text","enter","backspace"}


def reject(code=400):
    raise HTTPException(code)


def block(value,limit=LIMIT):
    if not isinstance(value,str) or len(value)>4*limit//3+4:
        reject(413)
    try:
        data=base64.b64decode(value,validate=True)
    except (ValueError,binascii.Error):
        reject()
    if not 0<len(data)<=limit:
        reject(413)
    return data


def filename(value):
    if (not isinstance(value,str) or not 1<=len(value)<=128 or
        re.search(r'[\\/:*?"<>|\x00-\x1f\u202a-\u202e]',value) or
        value.startswith(".") or value[-1] in ". " or
        re.fullmatch(r"con|prn|aux|nul|com\d|lpt\d",value.split(".")[0],re.I)):
        reject()
    if Path(value).suffix.lower() in {".exe",".cmd",".bat",".ps1",".vbs",".scr",".lnk",".url",".hta",".msi",".reg",".com",".pif",".js",".dll",".scf",".cpl"}:
        reject(403)
    return value


class Exchange:
    def __init__(self,link,root=None):
        self.link=link
        self.root=root or Path.home()/"Downloads"/"JARVIS Link"
        self.reset()

    def reset(self):
        for _,_,part in getattr(self,"uploads",{}).values():
            try:part.unlink(missing_ok=True)
            except OSError:pass
        self.samples=queue.Queue(5)
        self.requested=0
        self.grants={}
        self.frames={}
        self.events=queue.Queue(32)
        self.clip=""
        self.received=""
        self.outgoing={}
        self.uploads={}
        self.done={}
        self.status="Ready"

    def grant(self,feature,enable=True,*,seconds=600):
        if seconds!=600 and (feature!="webcam" or seconds not in (3600,14400,28800)):
            raise ValueError("Invalid sharing duration")
        with self.link.lock:
            self.grants[feature]=time.monotonic()+seconds if enable else 0
            if not enable:
                self.frames.pop(feature,None)
                if feature=="listen":self.samples=queue.Queue(5)
                if feature=="clip":
                    self.clip=self.received=""

    def active(self,key):
        return bool(self.link.credential and not self.link.locked() and
                    self.grants.get(key,0)>time.monotonic())

    def offer(self,path):
        p=Path(path)
        name=filename(p.name)
        if not p.is_file() or p.is_symlink() or p.stat().st_size>MAX:
            raise ValueError("Select a regular file up to 1 GB.")
        with self.link.lock:
            if not self.link.credential or self.link.locked():
                raise ValueError("Pair and unlock first.")
            if len(self.outgoing)>=100:
                raise ValueError("Clear shared files first.")
            ident=secrets.token_hex(16)
            self.outgoing[ident]=(p,p.stat(),name)
            return ident

    def dispatch(self,op,b):
        if op=="listen":
            if not self.active("listen"):reject(403)
            while True:
                try:stamp,pcm=self.samples.get_nowait()
                except queue.Empty:return {"data":""}
                if time.monotonic()-stamp<.7:return {"data":base64.b64encode(pcm).decode()}
        if op=="webcam_request":
            if not self.active("webcam"):
                if self.requested and time.monotonic()-self.requested<45:reject(429)
                self.requested=time.monotonic()
                self.link.notify("Phone requests webcam · approve in F8 → Link controls → Share webcam")
            return {"enabled":self.active("webcam")}
        if op=="health":
            return dict(version=6,ready=True,enabled=[k for k in self.grants if self.active(k)])
        if op=="catalog":
            return {"files":[dict(id=i,name=n,size=s.st_size) for i,(p,s,n) in self.outgoing.items()]}
        ident=b.get("id")
        if op in ("pull","push","finish","offer") and (not isinstance(ident,str) or not re.fullmatch("[0-9a-f]{32}",ident)):
            reject()
        offset=b.get("offset")
        if op=="pull":
            if ident not in self.outgoing:reject(404)
            p,stamp,name=self.outgoing[ident]
            if type(offset)!=int or not 0<=offset<=stamp.st_size:reject()
            if p.is_symlink() or not p.is_file():reject(409)
            with p.open("rb") as f:
                s=os.fstat(f.fileno())
                if (s.st_size,s.st_mtime_ns,s.st_ino)!=(stamp.st_size,stamp.st_mtime_ns,stamp.st_ino):reject(409)
                f.seek(offset)
                count=b.get("limit",LIMIT)
                if type(count)!=int or not 1<=count<=LIMIT:reject()
                data=f.read(count)
            return dict(data=base64.b64encode(data).decode(),sha=hashlib.sha256(data).hexdigest())
        if op in ("offer","push","finish"):
            if not self.active("files"):reject(403)
            if ident in self.done:
                return self.done[ident]
            if op=="offer":
                n=filename(b.get("name"))
                size=b.get("size")
                if type(size)!=int or not 0<=size<=MAX:reject(413)
                self.root.mkdir(exist_ok=True,parents=True)
                if self.root.is_symlink():reject(403)
                if ident not in self.uploads:
                    if len(self.uploads)>=24 or sum(t[1] for t in self.uploads.values())+size>MAX*2:reject(429)
                    part=self.root/(".incoming-"+secrets.token_hex(12)+".part")
                    part.touch(exist_ok=False)
                    self.uploads[ident]=(n,size,part)
                name,total,path=self.uploads[ident]
                if (n,size)!=(name,total):reject(409)
                return dict(offset=path.stat().st_size)
            if ident not in self.uploads:reject(404)
            name,total,path=self.uploads[ident]
            if path.is_symlink() or not path.is_file():reject(409)
            at=path.stat().st_size
            if op=="push":
                if type(offset)!=int or offset!=at:reject(409)
                data=block(b.get("data"))
                if at+len(data)>total:reject(413)
                if hashlib.sha256(data).hexdigest()!=b.get("sha"):reject(409)
                if shutil.disk_usage(self.root).free<len(data)+32*1024**2:reject(507)
                with path.open("ab") as dst:dst.write(data)
                self.status=f"Receiving {name} · {at+len(data)} / {total} bytes"
                return dict(offset=at+len(data))
            if at!=total:reject(409)
            dest=self.root/name
            for i in range(101):
                try:
                    os.link(path,dest)
                    break
                except FileExistsError:
                    dest=self.root/(Path(name).stem+f" ({i+1})"+Path(name).suffix)
            else:reject(409)
            path.unlink()
            del self.uploads[ident]
            self.done[ident]=dict(offset=total,saved=dest.name)
            if len(self.done)>100:self.done.pop(next(iter(self.done)))
            self.status="Received · "+dest.name
            self.link.notify("Phone file saved in Downloads / JARVIS Link")
            return self.done[ident]
        if op in ("clip","paste"):
            if not self.active("clip"):reject(403)
            if op=="paste":return {"text":self.clip}
            text=b.get("text")
            if not isinstance(text,str) or not 1<=len(text)<=4096:reject()
            self.received=text
            self.link.notify("Phone sent text · open Link controls")
            return {"ok":True}
        kind=b.get("kind")
        if not isinstance(kind,str):reject()
        if op=="display":
            if kind not in ("desktop","webcam") or not self.active(kind):reject(403)
            when,frame=self.frames.get(kind,(0,b""))
            return {"data":base64.b64encode(frame).decode() if time.monotonic()-when<3 else ""}
        if op=="stream":
            if kind not in STREAMS or not self.active(kind):reject(403)
            data=block(b.get("data"),32768 if kind=="mic" else 393216)
            if kind=="mic":
                if len(data)%2:reject()
                self.enqueue(kind,data)
            else:
                if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):reject()
                self.frames[kind]=(time.monotonic(),data)
            return {"ok":True}
        if op=="input":
            if kind not in MEDIA|INPUT:reject()
            if not self.active("media" if kind in MEDIA else "control"):reject(403)
            x,y,text=b.get("x",0),b.get("y",0),b.get("text","")
            if any(type(v)!=int or abs(v)>500 for v in (x,y)):reject()
            if not isinstance(text,str) or len(text)>250 or not text.isprintable() and text:reject()
            self.enqueue(kind,(x,y,text))
            return {"queued":True}
        reject(404)

    def enqueue(self,kind,data):
        try:self.events.put_nowait((time.monotonic(),kind,data))
        except queue.Full:reject(429)

    def stop(self):
        with self.link.lock:
            self.samples=queue.Queue(5)
            self.grants.clear()
            self.frames.clear()
            self.outgoing.clear()
            self.clip=self.received=""
            self.events=queue.Queue(32)


def advertise(link):
    """LAN discovery replies contain no token, hostname, command or device ID."""
    def listen():
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
                sock.bind(("",45871))
                while True:
                    data,peer=sock.recvfrom(64)
                    if data==b"JARVIS-LINK-1" and link.credential and ipaddress.ip_address(peer[0]).is_private:
                        sock.sendto(data,peer)
        except OSError:
            link.notify("Link discovery unavailable · use the paired IP")
    threading.Thread(target=listen,daemon=True).start()


def ask_local(text):
    import json
    import http.client

    def request(path,body=None):
        client=http.client.HTTPConnection("127.0.0.1",11434,timeout=45)
        try:
            client.request("POST" if body else "GET","/api/"+path,
                           json.dumps(body) if body else None,{"Content-Type":"application/json"})
            result=client.getresponse()
            if result.status!=200:reject(503)
            return json.loads(result.read(1048576))
        finally:
            client.close()
    try:
        models=request("tags")["models"]
        model=min((m for m in models if "embed" not in m["name"].lower()),key=lambda m:m.get("size",0))
        result=request("generate",dict(model=model["name"],prompt=text,stream=False,options={"num_predict":384}))
        return {"reply":result["response"][:6000]}
    except (ValueError,KeyError,TypeError,OSError,http.client.HTTPException):
        reject(503)
