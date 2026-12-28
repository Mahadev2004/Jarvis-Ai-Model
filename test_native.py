import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from vision import project_hub as hub, native_workspace as native, native_pilot, speaker


class Native(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.db=hub.Notebook(self.root/'notes.db')
        self.d=native.Desk(self.db)
        self.db.add('p','Alpha\nUseful data')
        self.db.add('q','Alpha secret')
        self.db.add('p','Check [[Alpha]] then review [[Missing]]','Task')
        self.row=self.db.entries('p')[0]

    def test_local_handoffs_without_servers(self):
        with patch.object(hub,'request',side_effect=AssertionError),patch.object(native,'ask',side_effect=AssertionError):
            brief=self.d.prepare(self.row)
            self.assertNotIn('secret',str(brief))
            result=self.d.run(self.row,['Planner','Reviewer','Research'],brief)
            self.assertIn('Missing',result['Reviewer'])
            self.assertIn('Useful data',result['Research'])
            self.assertEqual(len(self.d.prepare(self.row)['handoffs']),3)
            key=self.d.history('p')[0]['id']
            self.d.decide('p',key,True)
            with self.assertRaises(ValueError):self.d.decide('p',key,True)
            self.assertEqual(len(self.db.entries('p')),3)
            self.assertEqual(len(self.d.graph('p')['links'])>=1,True)

    def test_budget_and_history(self):
        self.d.put('p','limit',1)
        with patch.object(native,'ask',return_value='draft') as model:
            self.d.run(self.row,['Sales'],{},True)
            with self.assertRaises(ValueError):self.d.run(self.row,['Sales'],{},True)
            self.assertEqual(model.call_count,1)
        history=native.Desk(self.db).history('p')
        self.d.decide('p',history[0]['id'],False)
        self.assertFalse(self.d.prepare(self.row)['handoffs'])

    def test_model_failure(self):
        with patch.object(native,'ask',side_effect=TimeoutError):
            self.d.run(self.row,['Sales'],{},True)
        self.assertEqual(self.d.history('p')[0]['state'],'Failed')

    def test_modules(self):
        self.d.module('p','Partners',['Name','Terms'])
        self.assertNotIn('Partners',self.d.modules('q'))
        key=self.d.save('p','Partners',{'Name':'Emily','Terms':'pending'})
        self.d.save('p','Partners',{'Name':'Emily','Terms':'approved'},key)
        self.assertIn('approved',str(self.d.find('p','Emily')))
        self.d.save('p','Funnel',dict(zip(native.DEFAULTS['Funnel'],['Joe','Won','200','Follow up'])))
        self.assertEqual(self.d.metrics('p')['pipeline']['Won']['amount'],200)

    def test_import(self):
        f=self.root/'test.md'
        f.write_text('a'*8500)
        self.assertEqual(self.d.ingest('p',f)['saved notes'],2)

    def test_pilot(self):
        self.assertEqual(native_pilot.parse('move 12 34\nscroll -3\ntype Hello')[2],('write','Hello'))
        for s in ['press enter','run shell','click x 0','mute\n'*13,'']:
            with self.assertRaises(ValueError):native_pilot.parse(s)

    def test_speaker(self):
        with patch.object(speaker,'DIR',self.root),patch.object(speaker,'PRINT',self.root/'owner.npy'),patch.object(speaker,'MODEL',self.root/'model'),patch.object(speaker,'embed',return_value=np.array([1.,0.])):
            speaker.MODEL.touch()
            clip=np.ones(24000,dtype='f')
            speaker.enroll([clip]*3)
            self.assertIsNone(speaker.score(clip[:640]))
            self.assertAlmostEqual(speaker.score(clip),1)
            speaker.forget()
            self.assertIsNone(speaker.score(clip))

    def test_android_independent(self):
        home=Path('companion/src/in/jarvis/link/Home.java').read_text(encoding='utf8')
        self.assertNotIn('com.ultron.phone',home)
        self.assertIn('automation.runSteps(steps)',home)
        automation=Path('companion/src/in/jarvis/link/Automation.java').read_text(encoding='utf8')
        self.assertIn('h.executeLocal(cmd)',automation)
        self.assertIn('Peer.home!=h',automation)

    def test_daily_review(self):
        native.schedule_local(self.db,self.row,10)
        with patch.object(native,'ask',side_effect=AssertionError):
            self.assertEqual(native.run_due(self.db,999999),['p'])
            self.assertFalse(native.run_due(self.db,999999))
            self.db.change(self.row['id'],'Done')
            self.assertFalse(native.run_due(self.db,1999999))
        self.assertEqual(len(self.d.history('p')),3)

    def test_local_mcp(self):
        from vision.project_mcp import issue,Session
        token=issue(self.d,'p','helper')
        client=Session(self.d,'p','helper',token)
        def call(name,**args):
            return client.respond({'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':name,'arguments':args}})['result']
        self.assertNotIn('secret',str(call('search',query='Alpha')))
        self.assertIn('Check',str(call('open_tasks')))
        self.assertIn('pending human review',str(call('propose',text='idea')))
        self.assertEqual(len(self.db.entries('p')),2)
        self.assertEqual(self.d.history('p')[0]['state'],'Review')
        issue(self.d,'p','helper')
        self.assertTrue(call('open_tasks')['isError'])

    def test_providers(self):
        for name,(prefix,url) in native.PROVIDERS.items():
            with patch.dict('os.environ',{prefix+'_API_KEY':'dummy','JARVIS_'+prefix+'_MODEL':'example'}),patch('httpx.post') as post:
                post.return_value.json.return_value={'content':[{'type':'text','text':'yes'}],'choices':[{'message':{'content':'yes'}}]}
                result=self.d.run(self.row,['Reviewer'],{},name)
                self.assertEqual(result,{'Reviewer':'yes'})
                self.assertEqual(post.call_args.args[0],url)
                self.assertFalse(post.call_args.kwargs['follow_redirects'])
                self.assertNotIn('dummy',str(self.d.history('p')))
