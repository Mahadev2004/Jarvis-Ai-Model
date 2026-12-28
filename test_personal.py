from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock,patch
from PIL import Image
from vision import personal as p, personal_pilot as pilot, personal_link as link, personal_accounts as auth
from vision.project_hub import Notebook
import json,threading,tempfile,os

FREE=dict(cpu=20,ram=10,battery=60,gpu=5,vram=4096)

class Personal(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db=Notebook(Path(tmp.name)/'test.db')
        self.jobs=p.Jobs(self.db)

    def test_routing(self):
        self.assertEqual(p.choose('write code','Auto',FREE,'m',True)[0],'Claude Code')
        self.assertEqual(p.choose('write code','Local only',FREE,'m',True)[0],'Ollama')
        with self.assertRaises(ValueError):p.choose('test','Auto',dict(FREE,gpu=95),'m',False)
        for stat in [dict(FREE,ram=1),dict(FREE,battery=9),dict(FREE,cpu=95),dict(FREE,vram=400)]:
            with self.assertRaises(ValueError):p.choose('task','Local only',stat,'m',True)
        with self.assertRaises(ValueError):p.choose('task','Local only',FREE,None,True)

    def test_small_model(self):
        with patch.dict(os.environ,{'JARVIS_OLLAMA_MODEL':''}),patch.object(p,'preferences',return_value={}):
            self.assertEqual(p.select_model([{'name':'m','size':3*2**30},{'name':'x','size':15*2**30}],FREE),'m')

    def test_recovery(self):
        key=self.jobs.add('a','task')
        self.jobs.start(key,'Ollama','m')
        with self.assertRaises(ValueError):self.jobs.start(key,'Claude Code','')
        with patch.object(p,'SESSION','new'):
            jobs=p.Jobs(self.db)
            self.assertEqual(jobs.rows('a')[0]['state'],'Interrupted')
            self.assertEqual(jobs.rows('b'),[])
            jobs.start(key,'Claude Code','')
            jobs.cancel(key)
            self.assertEqual(jobs.finish(key,'late result'),0)

    def test_fail_closed(self):
        key=self.jobs.add('a','task')
        with patch.object(p,'answer',side_effect=TimeoutError('private')) as call:
            self.jobs.run(key,'Ollama','m')
            call.assert_called_once()
        row=self.jobs.rows('a')[0]
        self.assertEqual(row['state'],'Failed')
        self.assertNotIn('private',row['result'])

    def test_rules(self):
        self.jobs.watch('a','Folder','test','Create task')
        messages=[]
        for state in ['initial','initial','new','new']:
            self.jobs.tick(lambda _: (state,state),messages.append)
        self.assertEqual(len(messages),1)
        self.assertEqual(self.db.entries('a')[0]['body'],'Folder · new')

    def test_device_session(self):
        first=link.Link(lambda _:None,lambda:True)
        second=link.Link(lambda _:None,lambda:True)
        self.addCleanup(first.stop)
        with patch.object(link,'private',return_value='127.0.0.1'),patch.object(p,'resources',return_value=FREE),patch.object(p,'local_answer',return_value='ok') as answer:
            invite=first.host('127.0.0.1','demo')
            second.pair(invite)
            self.assertEqual(second.ask('hi'),'ok')
            second.pair(json.dumps(dict(json.loads(invite),token='x'*43)))
            with self.assertRaises(p.httpx.HTTPStatusError):second.ask('hi')
            answer.assert_called_once_with('hi','demo')
        with self.assertRaises(ValueError):link.private('8.8.8.8')

    def test_account_refresh(self):
        vault=Mock()
        vault.get_password.return_value=json.dumps({'refresh_token':'old','client_id':'c'})
        auth.cache.clear()
        with patch.object(auth,'vault',return_value=vault),patch.object(auth.httpx,'post') as post:
            post.return_value.json.return_value={'access_token':'test','refresh_token':'new','expires_in':3600}
            self.assertEqual(auth.token('Microsoft'),'test')
            self.assertEqual(auth.token('Microsoft'),'test')
            post.assert_called_once()
            self.assertIn('new',vault.set_password.call_args.args[-1])
            auth.disconnect('Microsoft')
            self.assertNotIn('Microsoft',auth.cache)

    def test_pilot_limits(self):
        for c in ['click 1999 600','type hello\nenter','press enter','run script','scroll 99']:
            with self.assertRaises(ValueError):pilot.parse(c,100,100)
        self.assertEqual(pilot.parse('click 500 250',801,401),('click',400,100))

    def test_pilot_loop(self):
        gui=Mock()
        gui.size.return_value=(800,600)
        gui.screenshot.return_value=Image.new('RGB',(800,600))
        stop=threading.Event()
        with patch.object(pilot.time,'monotonic',side_effect=range(500)),patch.object(stop,'wait'):
            brain=Mock(side_effect=[{'action':'scroll -2'},{'action':'done'}])
            result=pilot.loop('read','m',stop,Mock(),Mock(),gui,brain)
            self.assertIn('completion',result)
            gui.scroll.assert_called_once_with(-2)
            self.assertEqual(brain.call_count,2)
            with self.assertRaises(ValueError):
                pilot.loop('read','m',stop,lambda *a:False,Mock(),gui,lambda *a:{'action':'click 20 20'})
            gui.click.assert_not_called()
            stop.set()
            with self.assertRaises(ValueError):pilot.loop('read','m',stop,Mock(),Mock(),gui,brain)

    def test_claude_event(self):
        self.jobs.watch('a','Claude finished','','Create task')
        notes=[]
        self.jobs.tick(p.event,notes.append)
        key=self.jobs.add('a','Review my project','Claude Code')
        self.jobs.start(key,'Claude Code','example')
        self.jobs.finish(key,'Done')
        self.jobs.tick(p.event,notes.append)
        self.jobs.tick(p.event,notes.append)
        self.assertEqual(len(notes),1)
        self.assertEqual(len(self.db.entries('a')),1)
