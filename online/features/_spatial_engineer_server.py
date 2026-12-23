from __future__ import annotations
import json, mimetypes, secrets, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from . import _spatial_engineer_core as core

ASSET_ROOT=Path(__file__).resolve().parent/'_spatial_engineer_assets'
_SERVER=None; _LOCK=threading.Lock()

class WorkspaceServer:
    def __init__(self,workspace:Path,slug:str):
        self.workspace=workspace; self.slug=slug; self.token=secrets.token_urlsafe(24); self.httpd=None; self.thread=None
    def start(self):
        owner=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*_): pass
            def _auth(self):
                q=parse_qs(urlparse(self.path).query); return q.get('token',[''])[0]==owner.token
            def _send(self,code,body,ctype='application/json; charset=utf-8'):
                raw=body if isinstance(body,bytes) else body.encode('utf-8'); self.send_response(code); self.send_header('Content-Type',ctype); self.send_header('Content-Length',str(len(raw))); self.send_header('Cache-Control','no-store'); self.send_header('X-Content-Type-Options','nosniff'); self.end_headers(); self.wfile.write(raw)
            def do_GET(self):
                p=urlparse(self.path)
                if p.path=='/':
                    html=(ASSET_ROOT/'index.html').read_text(encoding='utf-8').replace('__TOKEN__',owner.token).replace('__SLUG__',owner.slug)
                    return self._send(200,html,'text/html; charset=utf-8')
                if p.path=='/api/state':
                    if not self._auth(): return self._send(403,'{"error":"forbidden"}')
                    try: state=core.load_project(owner.workspace,owner.slug); return self._send(200,json.dumps(state,ensure_ascii=False,allow_nan=False))
                    except Exception: return self._send(500,'{"error":"state_unavailable"}')
                if p.path.startswith('/assets/'):
                    rel=p.path[len('/assets/'):]
                    if '..' in rel or rel.startswith('/') or '\\' in rel: return self._send(404,b'', 'text/plain')
                    path=(ASSET_ROOT/rel).resolve()
                    try: path.relative_to(ASSET_ROOT.resolve())
                    except ValueError: return self._send(404,b'','text/plain')
                    if not path.is_file(): return self._send(404,b'','text/plain')
                    c=mimetypes.guess_type(path.name)[0] or 'application/octet-stream'; return self._send(200,path.read_bytes(),c)
                return self._send(404,b'','text/plain')
            def do_POST(self):
                p=urlparse(self.path)
                if p.path!='/api/part' or not self._auth(): return self._send(403,'{"error":"forbidden"}')
                try:
                    n=int(self.headers.get('Content-Length','0')); 
                    if n<1 or n>8192: raise ValueError
                    data=json.loads(self.rfile.read(n)); action=data.get('action'); part=data.get('part_id')
                    if action=='select': state=core.select_part(owner.workspace,owner.slug,part)
                    elif action=='modify': state,_=core.modify_part(owner.workspace,owner.slug,part,data.get('patch',{}))
                    else: return self._send(400,'{"error":"bad_action"}')
                    return self._send(200,json.dumps(state,ensure_ascii=False))
                except Exception: return self._send(400,'{"error":"invalid_request"}')
        self.httpd=ThreadingHTTPServer(('127.0.0.1',0),Handler); self.thread=threading.Thread(target=self.httpd.serve_forever,daemon=True); self.thread.start(); return self
    @property
    def url(self): return f'http://127.0.0.1:{self.httpd.server_address[1]}/'
    def stop(self):
        if self.httpd: self.httpd.shutdown(); self.httpd.server_close(); self.httpd=None

def start(workspace,slug):
    global _SERVER
    with _LOCK:
        if _SERVER: _SERVER.stop()
        _SERVER=WorkspaceServer(workspace,slug).start(); return _SERVER

def current(): return _SERVER

def stop():
    global _SERVER
    with _LOCK:
        if not _SERVER: return False
        _SERVER.stop(); _SERVER=None; return True
