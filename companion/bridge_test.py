"""Disposable loopback peer for the Android emulator. No user state."""
from pathlib import Path
import secrets
import subprocess
import tempfile
import time
from types import SimpleNamespace
from fastapi import FastAPI
import uvicorn
from vision.phone_link import Link

with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    cert,key=root/"test.pem",root/"key.pem"
    subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-subj","/CN=localhost",
                    "-addext","subjectAltName=DNS:localhost","-keyout",str(key),"-out",str(cert)],check=True,stderr=subprocess.DEVNULL)
    class Demo(Link):
        def pair(self,server,body):
            result=super().pair(server,body)
            for name in ("files","clip","camera","webcam"):self.exchange.grant(name)
            self.exchange.frames["webcam"]=(time.monotonic(),b"abc")
            self.exchange.clip="from test"
            return result
    link=Demo(root,lambda:False,lambda s:None)
    link.exchange.root=root/"inbox"
    server=SimpleNamespace(_pending_keys={"TESTONLY":time.time()+600})
    app=link.attach(server,FastAPI())
    params=link.issue("TESTONLY",cert)[1:].replace("&"," ").replace("="," ")
    Path("/tmp/bridge.params").write_text(params)
    uvicorn.run(app,host="127.0.0.1",port=8001,ssl_keyfile=str(key),ssl_certfile=str(cert))
