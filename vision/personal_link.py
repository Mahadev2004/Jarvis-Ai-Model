"""Temporary private-LAN text inference. No shell, files, tools or desktop controls."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import datetime as dt
import ipaddress
import json
from pathlib import Path
import secrets
import socket
import ssl
import threading
import tempfile
import time
import httpx

if __package__:from . import personal
else:import personal


def private(value):
    addr=ipaddress.IPv4Address(value)
    if not any(addr in ipaddress.ip_network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16')):
        raise ValueError('Use a private LAN IPv4 address.')
    return str(addr)


def certificate(address):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes,serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    key=ec.generate_private_key(ec.SECP256R1())
    name=x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,'JARVIS local session')])
    now=dt.datetime.now(dt.timezone.utc)
    cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
        .serial_number(x509.random_serial_number()).not_valid_before(now-dt.timedelta(minutes=1))
        .not_valid_after(now+dt.timedelta(hours=2))
        .add_extension(x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address(address))]),critical=False)
        .add_extension(x509.BasicConstraints(ca=True,path_length=0),critical=True).sign(key,hashes.SHA256()))
    pem=cert.public_bytes(serialization.Encoding.PEM)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    with tempfile.TemporaryDirectory() as temp:
        file=Path(temp)/'server.pem'
        file.write_bytes(pem+key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        ctx.load_cert_chain(str(file))
    return ctx,pem.decode()


class Link:
    def __init__(self,notify,allowed):
        self.notify,self.allowed=notify,allowed
        self.server=None
        self.remote=None
        self.authority=None
        self.until=0
        self.limit=threading.Lock()

    def stop(self):
        self.remote=None
        self.authority=None
        self.until=0
        server,self.server=self.server,None
        if server:
            threading.Thread(target=lambda:(server.shutdown(),server.server_close()),daemon=True).start()

    def host(self,address,model):
        address=private(address)
        ctx,pem=certificate(address)
        self.stop()
        owner=self
        token=secrets.token_urlsafe(32)
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                if (self.path!='/ask' or not owner.allowed() or owner.authority!=token
                    or time.monotonic()>=owner.until or not secrets.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+token).encode())):
                    self.send_error(403);return
                if not owner.limit.acquire(False):self.send_error(429);return
                try:
                    size=int(self.headers.get('Content-Length','0'))
                    if not 0<size<=100000:raise ValueError()
                    body=json.loads(self.rfile.read(size))
                    prompt=body['prompt']
                    if not isinstance(prompt,str) or not 1<=len(prompt)<=16000:raise ValueError()
                    stats=personal.resources()
                    if personal.pressure(stats):self.send_error(503);return
                    owner.notify('Paired computer requested local inference')
                    result=personal.local_answer(prompt,model)
                    if owner.authority!=token or not owner.allowed() or time.monotonic()>=owner.until:
                        self.send_error(403);return
                    content=json.dumps({'answer':result}).encode()
                    self.send_response(200)
                    self.send_header('Content-Type','application/json')
                    self.send_header('Content-Length',str(len(content)))
                    self.end_headers()
                    self.wfile.write(content)
                except Exception:self.send_error(502)
                finally:owner.limit.release()
        class Server(ThreadingHTTPServer):
            def get_request(self):
                raw,client=super().get_request()
                raw.settimeout(6)
                return ctx.wrap_socket(raw,server_side=True,do_handshake_on_connect=False),client
        self.server=Server((address,0),Handler)
        self.authority=token
        self.until=time.monotonic()+3600
        threading.Thread(target=self.server.serve_forever,daemon=True).start()
        def expire():
            if self.authority==token:self.stop()
        timer=threading.Timer(3600,expire)
        timer.daemon=True
        timer.start()
        return json.dumps({'address':address,'port':self.server.server_port,'certificate':pem,'token':token})

    def pair(self,text):
        data=json.loads(text)
        address=private(data['address'])
        port=int(data['port'])
        if not 1024<=port<=65535 or len(data['token'])!=43:raise ValueError('Invalid invitation.')
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.load_verify_locations(cadata=data['certificate'])
        self.remote=(f'https://{address}:{port}/ask',ctx,data['token'])
        return address

    def ask(self,prompt):
        if not self.remote:raise ValueError('Pair a computer first.')
        url,ctx,token=self.remote
        with httpx.Client(verify=ctx,trust_env=False,timeout=200) as client:
            r=client.post(url,json={'prompt':prompt},headers={'Authorization':'Bearer '+token})
            r.raise_for_status()
            return r.json()['answer']
