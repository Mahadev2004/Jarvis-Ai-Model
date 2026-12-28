from unittest import TestCase
from unittest.mock import patch
import tempfile
import pathlib
import uuid
import subprocess
import sys
import asyncio
from types import SimpleNamespace
from vision import orb_hands, operations as op, voice_filter as vf, project_hub as hub


def hand(x, gap=.02):
    points=[(x,.4)]*21
    points[9]=(x,.6)
    points[8]=(x+gap,.4)
    return points


class Integrations(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=pathlib.Path(tmp.name)
        self.db=hub.Notebook(self.folder/'test.sqlite3')

    def test_spin_zoom_and_loss(self):
        t=orb_hands.OrbHands()
        self.assertIsNone(t.update([('Left',hand(.2))]))
        event=t.update([('Left',hand(.3,.08))])
        self.assertEqual(event[0],'SPIN')
        self.assertLess(event[1],0)
        self.assertIsNone(t.update([('Left',hand(.3,.11))]))
        self.assertIsNone(t.update([('Left',hand(.35)),('Right',hand(.6))]))
        event=t.update([('Right',hand(.75)),('Left',hand(.25))])
        self.assertEqual(event[0],'ZOOM')
        self.assertGreater(event[1],1)
        self.assertIsNone(t.update([]))

    def test_voice_confidence_required(self):
        for score,owner,ok in [(None,True,False),(.19,False,False),(.72,True,True)]:
            with patch.object(hub,'request',return_value={'score':score,'owner':owner}):
                self.assertIs(vf.matches(b'test'),ok)

    def test_voice_async(self):
        async def run():
            class Live:pass
            main=SimpleNamespace(JarvisLive=Live,inputlock=SimpleNamespace(held=lambda:False),
                                 types=SimpleNamespace(Blob=lambda **kw:kw))
            vf.install(main)
            live=main.JarvisLive()
            live._wake_enabled=False
            live.ui=SimpleNamespace(muted=False,write_log=lambda line:None)
            live.out_queue=asyncio.Queue()
            events=[]
            async def send(**kw):events.append(kw)
            live.session=SimpleNamespace(send_realtime_input=send)
            for _ in range(3):
                live.out_queue.put_nowait({'data':b'\xff\x07'*2048})
                live.out_queue.put_nowait({'data':bytes(18000)})
            with patch.object(vf,'matches',side_effect=[OSError(),False,True]) as check:
                task=asyncio.create_task(live._send_realtime())
                for _ in range(100):
                    await asyncio.sleep(.005)
                    if len(events)==6:break
                task.cancel()
                with self.assertRaises(asyncio.CancelledError):await task
                self.assertEqual(check.call_count,3)
                self.assertEqual(sum(len(e['audio']['data']) for e in events),22096)
        asyncio.run(run())

    def test_due_and_repeat(self):
        t=self.db.add('A','review','Task')
        row=self.db.entries('A')[0]
        op.schedule(self.db,row,100,86400)
        self.assertEqual(len(list(op.due_now(self.db,200000))),1)
        self.assertFalse(list(op.due_now(self.db,200001)))
        self.db.change(t,'Done')
        self.assertFalse(list(op.due_now(self.db,500000)))

    def test_delegation(self):
        self.db.add('work','review','Task')
        row=self.db.entries('work')[0]
        targets=op.targets('demarly:'+str(uuid.uuid4())+', ultron:reviewer')
        with patch.object(hub,'endpoint'),patch.object(hub,'request',return_value={'id':'abc'}) as call:
            op.delegate(self.db,row,targets)
            self.assertEqual(call.call_count,2)
            with self.assertRaises(ValueError):op.delegate(self.db,row,targets)
            call.return_value={'status':'completed'}
            parent=next(r for r in self.db.entries('work') if r['state']=='Delegated')
            op.status(self.db,parent)
            self.assertTrue(all(r['state']=='Done remotely' for r in self.db.entries('work')))

    def test_git_checks(self):
        def git(*args):
            subprocess.run(['git',*args],cwd=self.folder,check=True,capture_output=True)
        git('init')
        git('-c','user.name=Test','-c','user.email=example@example.org','commit','--allow-empty','-m','OK')
        self.assertIn('OK',op.repo_report(self.folder)['recent commits'])
        self.assertEqual(op.verify_repo(self.folder,'Python tests')['tests_found'],False)

    def test_pilot_switch(self):
        with patch.object(hub,'request',return_value={'on':False}):
            with self.assertRaises(RuntimeError):op.pilot_switch(True)
        with patch.object(hub,'request',return_value={'text':'ok'}) as fn:
            op.pilot_command('open calculator','test')
            self.assertEqual(fn.call_args.args[2]['messages'][0]['content'],'open calculator')

    def test_review_copy_repair(self):
        from vision import coding_session as coding
        repo=self.folder/'source'
        repo.mkdir()
        def git(*args):
            subprocess.run(['git',*args],cwd=repo,check=True,capture_output=True)
        git('init')
        source=repo/'value.py'
        source.write_text('x = 0\n')
        (repo/'test_value.py').write_text('import unittest,value\nclass Example(unittest.TestCase):\n def test_value(self): self.assertEqual(value.x,2)\n')
        git('add','.')
        git('-c','user.name=Test','-c','user.email=example@example.org','commit','-m','fixture')
        first=coding.base_commit(repo)
        def generate(root,goal):
            self.assertNotEqual(root,repo)
            (root/'value.py').write_text('x = 2\n' if 'repair pass' in goal else 'x = 1\n')
        with patch.object(coding,'generate',side_effect=generate):
            result=coding.draft(repo,first,'set x to 2',True,self.folder/'output')
        self.assertEqual([c['passed'] for c in result['checks']],[False,True])
        self.assertTrue(result['applies_to_current_files'])
        self.assertEqual(source.read_text(),'x = 0\n')
        self.assertIn('+x = 2',pathlib.Path(result['draft']).read_text())
