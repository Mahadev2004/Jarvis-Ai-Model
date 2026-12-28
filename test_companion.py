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
