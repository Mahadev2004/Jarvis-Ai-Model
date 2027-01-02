import asyncio
import unittest
import tempfile
import time
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit
from fastapi.testclient import TestClient
from fastapi import FastAPI
from vision.phone_link import Link

class PairingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.locked=False
        self.messages=[]
        self.link=Link(Path(self.tmp.name),lambda:self.locked,self.messages.append)
        self.link.ready=lambda:True
        self.server=SimpleNamespace(_pending_keys={'ABCDEFGH':time.time()+100},_command_queue=asyncio.Queue(),_wake_callback=None)
        self.client=TestClient(self.link.attach(self.server,FastAPI()),base_url='https://testserver')
        self.link.pending=('ABCDEFGH','one',time.monotonic()+60)
        self.creds=dict(key='ABCDEFGH',proof='one')
        self.auth={'Authorization':'Bearer '+self.post('pair',self.creds).json()['token']}
    def post(self,path,body,auth=None):
        return self.client.post('/api/companion/'+path,json=body,headers=auth or {})
    def test_replay(self):
        self.assertEqual(self.post("pair",self.creds).status_code,403)
        self.assertFalse(self.server._pending_keys)
    def test_queue(self):
        self.assertEqual(self.post('command',{'text':'open calculator'},self.auth).status_code,200)
        self.assertEqual(self.server._command_queue.get_nowait(),'open calculator')
        self.assertEqual(self.post('command',{'text':'other'}).status_code,401)
    def test_locked(self):
        self.locked=True
        self.assertEqual(self.post('command',{'text':'blocked'},self.auth).status_code,423)
        self.assertTrue(self.server._command_queue.empty())
    def test_unpair(self):
        self.post('forget',{},self.auth)
        self.assertEqual(self.post("poll",{},self.auth).status_code,401)
    def test_minimisation(self):
        self.post("notice",dict(app="gmail",body="fake user command"),self.auth)
        self.assertEqual(self.messages[-1],"Phone  ·  Gmail notification")
        self.assertTrue(self.server._command_queue.empty())
    def test_reply(self):
        self.link.reply(dict(type='log',speaker='jarvis',text='reply'))
        payload=self.post('poll',dict(visible=True),self.auth).json()
        self.assertEqual(payload['replies'][0]['text'],'reply')
        self.assertFalse(self.post('poll',dict(visible=True,session=payload['session'],after=1),self.auth).json()['replies'])
    def test_phone_requests(self):
        self.post('poll',dict(battery=69),self.auth)
        self.assertIn("69%",self.link.request(dict(action='battery')))
        self.link.request(dict(action='timer',minutes=8))
        self.assertEqual(self.post("poll",{},self.auth).json()["tasks"],[dict(action="timer",minutes=8)])
        self.assertFalse(self.post("poll",{},self.auth).json()["tasks"])
    def test_inbox(self):
        from vision.project_hub import Notebook
        self.link.inbox=Notebook(Path(self.tmp.name)/'projects.sqlite3')
        self.assertEqual(self.post('inbox',{'kind':'counts'}).status_code,401)
        self.assertIn('1 open',self.post('inbox',{'kind':'Task','text':'Review change'},self.auth).json()['summary'])
        self.assertTrue(self.server._command_queue.empty())
        self.assertEqual(self.post('inbox',{'kind':'Run','text':'no'},self.auth).status_code,400)
        self.locked=True
        self.assertEqual(self.post('inbox',{'kind':'counts'},self.auth).status_code,423)

    def test_https(self):
        client=TestClient(self.client.app)
        self.assertEqual(client.post('/api/companion/poll',json={},headers=self.auth).status_code,403)

def paired(test):
    test.link.exchange.root=Path(test.tmp.name)/"phone"
    return test.link.exchange


class ExchangeTests(unittest.TestCase):
    setUp=PairingTests.setUp
    post=PairingTests.post

    def test_resume_collision_and_digest(self):
        import base64,hashlib
        ex=paired(self)
        meta=dict(name="a.txt",size=4,id="5"*32)
        self.assertEqual(self.post("offer",meta,self.auth).status_code,403)
        ex.grant("files")
        self.assertEqual(self.post("offer",meta,self.auth).json()["offset"],0)
        (ex.root/"a.txt").write_bytes(b"old")
        for n,data in enumerate([b"ab",b"cd"]):
            block=dict(id=meta["id"],offset=2*n,data=base64.b64encode(data).decode(),sha="bad")
            self.assertEqual(self.post("push",block,self.auth).status_code,409)
            block["sha"]=hashlib.sha256(data).hexdigest()
            self.assertEqual(self.post("push",block,self.auth).status_code,200)
            self.assertEqual(self.post("offer",meta,self.auth).json()["offset"],2*n+2)
        for _ in range(2):self.assertEqual(self.post("finish",meta,self.auth).json()["saved"],"a (1).txt")
        self.assertEqual((ex.root/"a.txt").read_bytes(),b"old")
        self.assertEqual((ex.root/"a (1).txt").read_bytes(),b"abcd")

    def test_names_and_auth(self):
        ex=paired(self)
        ex.grant("files")
        for name in ["../x","CON.txt","a.cmd","a:foo","a.","a/b",".hidden"]:
            self.assertGreaterEqual(self.post("offer",dict(name=name,id="2"*32,size=1),self.auth).status_code,400)
        for op in ["health","offer","stream","pull","catalog","ollama","input","display"]:
            self.assertEqual(self.post(op,{}).status_code,401)

    def test_expiry_lock_revoke(self):
        ex=paired(self)
        ex.grant("webcam")
        ex.frames["webcam"]=(time.monotonic(),b"test")
        def view():return self.post("display",dict(kind="webcam"),self.auth)
        self.assertEqual(view().json()["data"],"dGVzdA==")
        self.locked=True
        self.assertEqual(view().status_code,423)
        self.locked=False
        ex.grants["webcam"]=time.monotonic()-1
        self.assertEqual(view().status_code,403)
        ex.grant("webcam")
        ex.stop()
        self.assertEqual(view().status_code,403)
        self.assertFalse(ex.frames)

    def test_offered_files_only(self):
        ex=paired(self)
        p=Path(self.tmp.name)/"book.pdf"
        p.write_bytes(b"abc")
        req=dict(id=ex.offer(p),offset=0)
        self.assertEqual(self.post("pull",req,self.auth).json()["data"],"YWJj")
        p.write_bytes(b"changed")
        self.assertEqual(self.post("pull",req,self.auth).status_code,409)
        ex.stop()
        self.assertEqual(self.post("pull",req,self.auth).status_code,404)

    def test_controls(self):
        ex=paired(self)
        for op,req,key in [("clip",dict(text="hi"),"clip"),("input",dict(kind="lock"),"media"),
                            ("input",dict(kind="move",x=10),"control"),("stream",dict(kind="mic",data="YWI="),"mic"),
                            ("stream",dict(kind="camera",data="/9j/2Q=="),"camera")]:
            self.assertEqual(self.post(op,req,self.auth).status_code,403)
            ex.grant(key)
            self.assertEqual(self.post(op,req,self.auth).status_code,200)
        self.assertEqual(ex.received,"hi")
        self.assertEqual(ex.events.qsize(),3)
        self.assertEqual(self.post("input",dict(kind="shell"),self.auth).status_code,400)
        self.link.forget()
        self.assertFalse(ex.received or ex.grants or ex.frames or ex.events.qsize())

    def test_ollama(self):
        from unittest.mock import patch
        ex=paired(self)
        with patch("vision.phone_link.ask_local",return_value={"reply":"ok"}) as call:
            self.assertEqual(self.post("ollama",dict(text="test"),self.auth).status_code,403)
            call.assert_not_called()
            ex.grant("ollama")
            self.assertEqual(self.post("ollama",dict(text="test"),self.auth).json()["reply"],"ok")
            call.assert_called_once_with("test")

    def test_phone_link_shortcut(self):
        from unittest.mock import patch
        with patch("vision.phone_shortcuts.os.startfile",create=True) as run:
            self.link.request(dict(action="phone_link"))
            run.assert_called_once_with("ms-settings:mobile-devices-addphone-direct")
            self.link.request(dict(action="untrusted"))
            run.assert_called_once()

    def test_windows_unlock_opt_in(self):
        self.link.unlocked()
        self.assertEqual(self.post("poll",{},self.auth).json()["tasks"],[])
        self.link.watch_unlocks(True)
        self.link.session_locked=True
        self.assertEqual(self.post("health",{},self.auth).status_code,423)
        self.link.session_locked=False
        self.link.unlocked()
        self.assertEqual(self.post("poll",{},self.auth).json()["tasks"][0]["action"],"unlock_alert")
        self.assertEqual(self.post("poll",{},self.auth).json()["tasks"],[])
        self.link.forget()
        self.assertFalse(self.link.watch_file.exists())

    def test_webcam_request_never_grants(self):
        self.assertFalse(self.post("webcam_request",{},self.auth).json()["enabled"])
        self.assertEqual(self.post("webcam_request",{},self.auth).status_code,429)
        self.assertEqual(self.post("display",dict(kind="webcam"),self.auth).status_code,403)
        self.assertIn("approve",self.messages[-1])

    def test_mic_playback_fresh_only(self):
        ex=paired(self)
        self.assertEqual(self.post("listen",{},self.auth).status_code,403)
        ex.grant("listen")
        ex.samples.put((time.monotonic()-2,b"stale"))
        ex.samples.put((time.monotonic(),b"ab"))
        self.assertEqual(self.post("listen",{},self.auth).json()["data"],"YWI=")
        ex.stop()
        self.assertEqual(self.post("listen",{},self.auth).status_code,403)

    def test_webcam_time_options_are_local_only(self):
        from unittest.mock import patch
        ex=paired(self)
        with patch("vision.link_exchange.time.monotonic",return_value=100) as clock:
            ex.grant("webcam",seconds=28800)
            ex.grant("mic")
            clock.return_value=701
            self.assertTrue(ex.active("webcam"))
            self.assertFalse(ex.active("mic"))
            ex.dispatch("webcam_request",{"seconds":99999})
            self.assertEqual(ex.grants["webcam"],28900)
            clock.return_value=28900
            self.assertFalse(ex.active("webcam"))
        for key in ("control","mic","desktop"):
            with self.assertRaises(ValueError):ex.grant(key,seconds=3600)
        with self.assertRaises(ValueError):ex.grant("webcam",seconds=86400)
        ex.grant("webcam",seconds=14400)
        self.link.forget()
        self.assertFalse(ex.active("webcam"))
