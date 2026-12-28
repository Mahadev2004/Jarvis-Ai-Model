import json
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch,Mock
from vision import desk_tools as d, personal as p, upgrades as u
from vision.project_hub import Notebook


class Routing(TestCase):
    def test_classification(self):
        for phrase,kind in [('upgrade yourself to tint the widget','upgrade_jarvis'),
                            ('upgrade jarvis to support more themes','upgrade_jarvis'),
                            ('check github','github_status'),('connect to github','connect_github'),
                            ('install Jarvis upgrade','install_upgrade'),('draft a request','auto_task'),
                            ('build a workflow for notes','build_workflow'),('debug this function','auto_task'),
                            ('explain the structure of my project','open_agent'),
                            ('create a PDF about trees','generate_document')]:
            self.assertEqual(d.command('Jarvis, '+phrase)['action'],kind)

    def test_reset_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            db=Notebook(Path(tmp)/'test.db')
            d.Desk(db).save('model','fixed')
            d.run(d.command('use automatic model selection'),Mock(),db)
            self.assertFalse(d.Desk(db).settings['model'])

    def test_wake(self):
        from main import command_from
        self.assertEqual(command_from('Jarvis, install Jarvis upgrade'),'install Jarvis upgrade')

    def test_specialist(self):
        models=[dict(name=x) for x in ('general','qwen-coder','math')]
        with patch.object(p,'preferences',return_value={}),patch.dict(p.os.environ,{'JARVIS_OLLAMA_MODEL':''}):
            for task,name in [('draft a letter','general'),('debug code','qwen-coder'),('solve equation','math')]:
                self.assertEqual(p.select_model(models,{'ram':10},task=task),name)
            self.assertEqual(p.select_model(models,{'ram':10},'general',task='debug code'),'general')

    def test_fallback(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(p,'route',side_effect=[('Claude Code','cli',{}),('Ollama','local',{})]),patch.object(p,'answer',side_effect=[ValueError(),'ok']):
            db=Notebook(Path(tmp)/'test.db')
            self.assertIn('Ollama',d.run(d.command('debug this code'),Mock(),db))
            self.assertEqual(db.query('SELECT route,state FROM personal_jobs'),[{'route':'Ollama','state':'Done'}])

    def test_specific(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(d,'agent_session',return_value='review') as agent:
            db=Notebook(Path(tmp)/'test.db')
            self.assertEqual(d.run({'action':'auto_task','text':'explain the structure of my project'},Mock(),db),'review')
            agent.assert_called_once()


class Upgrade(TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder=Path(temp.name).resolve()
        self.desk=d.Desk(Notebook(folder/'db'),folder)
        folder=folder/'vision'
        folder.mkdir()
        root=patch.object(u,'ROOT',folder)
        root.start()
        self.addCleanup(root.stop)
        self.path=folder/'compact.py'
        self.old='size = 10\n'
        self.new='size = 12\n'
        self.path.write_text(self.old)
        self.pr={'number':12,'html_url':'pr','merged':True,'base':{'ref':'main'},'head':{'sha':'branch'}}
        self.run_info={'conclusion':'success','head_sha':'main','event':'push'}
        self.desk.save('pending_upgrade',dict(name='compact.py',head='branch',number=12,before=u.digest(self.old),after=u.digest(self.new)))

    def test_edit(self):
        def make(old,new):return u.edit(self.old,json.dumps({'edits':[{'old':old,'new':new}]}))
        self.assertEqual(make('10','12'),self.new)
        for before,after in [('10','('),('missing','12'),('10','10')]:
            with self.assertRaises(ValueError):make(before,after)

    def setup_project(self):
        self.tree={'vision/compact.py':dict(path='vision/compact.py',mode='100644')}
        self.head={'sha':'main','commit':{'tree':{'sha':'tree'}}}
        self.new_sources={'vision/timer.py':'def minutes(): return 25\n',
                          'vision/compact.py':'from .timer import minutes\nsize = minutes()\n',
                          'test_minutes.py':'import unittest\nfrom vision.timer import minutes\nclass Timer(unittest.TestCase):\n    def test_duration(self): self.assertEqual(minutes(),25)\n'}
        self.replies=[json.dumps({'files':[dict(path=n,goal='implement minutes()') for n in self.new_sources]}),
                      self.new_sources['vision/timer.py'],
                      json.dumps({'edits':[dict(old=self.old,new=self.new_sources['vision/compact.py'])]}),
                      self.new_sources['test_minutes.py']]

    def test_voice_feature(self):
        req=d.command('Jarvis, develop a new feature for daily planning')
        self.assertEqual(req['action'],'upgrade_jarvis')
        self.assertIn('daily planning',req['text'])

    def test_paths(self):
        self.setup_project()
        for path in ('../outside.py','vision/../../f.py','C:/bad.py','vision/.env','vision/UPGRADES.py','vision/con.py',
                     'config.py','unknown/module.py','vision/COMPACT.py','vision/module.py:foo'):
            self.assertFalse(u.permitted(path,self.tree))
        self.assertTrue(u.permitted('vision/focus.py',self.tree))
        self.assertTrue(u.permitted('test_focus.py',self.tree))

    def simulate(self,approve):
        self.setup_project()
        self.api=Mock(side_effect=[self.head,{'tree':list(self.tree.values())},self.head,{'sha':'tree2'},
                                   {'sha':'branch'},{},self.pr])
        with patch.object(u,'api',self.api),patch.object(u,'source',return_value=self.old),patch.object(p,'route',return_value=('Ollama','local',{})),patch.object(p,'answer',side_effect=self.replies):
            return u.handle('upgrade_jarvis','create a focus timer feature',self.desk,approve)

    def test_cancel(self):
        approve=Mock(return_value=False)
        self.assertEqual(self.simulate(approve),'Cancelled.')
        approve.assert_called_once()
        self.assertTrue(all(len(c.args)==1 for c in self.api.call_args_list))

    def test_branch(self):
        self.simulate(lambda *a:True)
        calls=self.api.call_args_list
        self.assertEqual([c.args[0] for c in calls[3:]],['git/trees','git/commits','git/refs','pulls'])
        self.assertEqual({e['path']:e['content'] for e in calls[3].args[1]['tree']},self.new_sources)
        self.assertEqual(calls[4].args[1]['parents'],['main'])
        self.assertTrue(calls[5].args[1]['ref'].startswith('refs/heads/jarvis/upgrade-'))
        self.assertEqual(self.path.read_text(),self.old)
        self.assertFalse((u.ROOT/'timer.py').exists())
        self.assertIn('Installed',self.install())
        for n,v in self.new_sources.items():self.assertEqual((u.ROOT.parent/n).read_text(),v)

    def install(self,yes=True):
        if not hasattr(self,'new_sources'):self.new_sources={'vision/compact.py':self.new}
        entries=[dict(path=n,mode='100644') for n in self.new_sources]
        with patch.object(u,'api',side_effect=[self.pr,{'sha':'main'},{'workflow_runs':[self.run_info]},{'tree':entries},{'sha':'main'}]),patch.object(u,'source',side_effect=lambda n,ref:self.new_sources[n]):
            return u.install(self.desk,lambda *a:yes)

    def test_legacy_install(self):
        self.assertEqual(self.install(False),'Cancelled.')
        self.assertIn('Installed',self.install())
        self.assertEqual(self.path.read_text(),self.new)
        self.assertEqual(next(u.ROOT.parent.glob('JARVIS-backup-*/vision/compact.py')).read_text(),self.old)

    def test_block(self):
        for item,key,value in [(self.run_info,'conclusion','failure'),(self.pr,'merged',False),(self.pr['head'],'sha','different')]:
            with patch.dict(item,{key:value}),self.assertRaises(ValueError):self.install()
        self.path.write_text('local edit')
        with self.assertRaises(ValueError):self.install()
        self.assertEqual(self.path.read_text(),'local edit')

    def test_conflict_stops_batch(self):
        self.simulate(lambda *a:True)
        (u.ROOT.parent/'test_minutes.py').write_text('my changes')
        with self.assertRaises(ValueError):self.install()
        self.assertEqual(self.path.read_text(),self.old)
        self.assertFalse((u.ROOT/'timer.py').exists())

    def test_rollback(self):
        self.simulate(lambda *a:True)
        original=u.os.link
        def fail_last(src,dst):
            if dst.name=='test_minutes.py':raise OSError('disk error')
            original(src,dst)
        with patch.object(u.os,'link',side_effect=fail_last),self.assertRaisesRegex(ValueError,'rolled back'):
            self.install()
        self.assertEqual(self.path.read_text(),self.old)
        self.assertFalse((u.ROOT/'timer.py').exists())
        self.assertTrue(u.pending(self.desk))

    def test_require_test(self):
        self.setup_project()
        data=json.loads(self.replies[0])
        data['files'].pop()
        with patch.object(p,'route',return_value=('Ollama','test',{})),patch.object(p,'answer',return_value=json.dumps(data)):
            with self.assertRaises(ValueError):u.plan('create timer',self.tree)

    def test_large_single_request(self):
        self.setup_project()
        paths=[f'vision/focus_{i}.py' for i in range(43)]
        rows=[dict(path=n,goal='define duration') for n in paths]
        rows.extend([dict(path='vision/compact.py',goal='wire duration',after=paths),
                     dict(path='test_minutes.py',goal='test duration',after=['vision/compact.py'])])
        pages=[json.dumps(dict(files=rows[i:i+5],next=f'remaining from {i+5}' if i+5<len(rows) else ''))
               for i in range(0,len(rows),5)]
        self.new_sources={n:'def duration(): return 25\n#'+('x'*2300)+'\n' for n in paths}
        self.new_sources.update({'vision/compact.py':'from .focus_0 import duration\nsize = duration()\n',
             'test_minutes.py':'import unittest\nfrom vision.focus_0 import duration\nclass Test(unittest.TestCase):\n    def test_duration(self): self.assertEqual(duration(),25)\n'})
        replies=pages+[json.dumps({'edits':[{'old':self.old,'new':v}]}) if n=='vision/compact.py' else v for n,v in self.new_sources.items()]
        uploaded={}
        trees=['tree']
        def github(path,body=None):
            if path=='commits/main':return self.head
            if path=='git/trees/main?recursive=1':return {'tree':list(self.tree.values())}
            if path=='git/trees':
                self.assertEqual(body['base_tree'],trees[-1])
                self.assertLessEqual(len(body['tree']),u.PHASE_SIZE)
                uploaded.update({r['path']:r['content'] for r in body['tree']})
                trees.append('tree-'+str(len(trees)))
                return {'sha':trees[-1]}
            if path=='git/commits':
                self.assertEqual(body['tree'],trees[-1])
                self.assertEqual(uploaded,self.new_sources)
                return {'sha':'branch'}
            if path=='git/refs':return {}
            if path=='pulls':return self.pr
            self.fail(path)
        progress=[]
        approve=Mock(return_value=True)
        with patch.object(u,'api',side_effect=github),patch.object(u,'source',return_value=self.old),patch.object(p,'route',return_value=('Ollama','local',{})),patch.object(p,'answer',side_effect=replies):
            result=d.run(d.command('Jarvis, develop a new feature for focus timers'),approve,self.desk.db,progress=progress.append)
        approve.assert_called_once()
        self.assertGreater(len(approve.call_args.args[1]),90000)
        self.assertIn('files 45',result)
        self.assertEqual(len(trees)-1,10)
        self.assertTrue(any('Phase 10/10' in m for m in progress))
        self.desk=d.Desk(self.desk.db)
        self.assertEqual(len(u.pending(self.desk)['files']),45)
        self.assertIn('Installed 45',self.install())
        for n,v in self.new_sources.items():self.assertEqual((u.ROOT.parent/n).read_text(),v)

    def test_stop_between_files(self):
        import threading
        self.setup_project()
        stop=threading.Event()
        approve=Mock()
        def answer(prompt,*args):
            if 'File: vision/timer.py' in prompt:stop.set()
            return self.replies.pop(0)
        with patch.object(u,'api',side_effect=[self.head,{'tree':list(self.tree.values())}]) as api,patch.object(u,'source',return_value=self.old),patch.object(p,'route',return_value=('Ollama','local',{})),patch.object(p,'answer',side_effect=answer):
            result=u.handle('upgrade_jarvis','create a timer',self.desk,approve,stop=stop)
        self.assertIn('Stopped',result)
        self.assertEqual(api.call_count,2)
        self.assertIsNone(u.checkpoint(self.desk.db))
        approve.assert_not_called()
        self.assertEqual(self.path.read_text(),self.old)

    def test_dependencies(self):
        self.assertEqual(u.phases({'b.py':('caller',['a.py']),'a.py':('helper',[])},{})[1],[['a.py'],['b.py']])
        for bad in [{'a.py':('cycle',['a.py'])},{'a.py':('unknown',['gone.py'])}]:
            with self.assertRaises(ValueError):u.phases(bad,{})

    def test_stalled_planner(self):
        self.setup_project()
        page=json.dumps({'files':[dict(path='vision/compact.py',goal='wire')],'next':'more'})
        with patch.object(p,'route',return_value=('Ollama','local',{})),patch.object(p,'answer',return_value=page) as answer:
            with self.assertRaises(ValueError):u.plan('create timer',self.tree)
            self.assertEqual(answer.call_count,3)

    def test_resource_retry(self):
        with patch.object(p,'route',side_effect=[ValueError('No local capacity.'),('Ollama','small',{})]),patch.object(p,'answer',return_value='valid'),patch.object(u.time,'sleep') as wait:
            self.assertEqual(u.generate('test','request',str)[0],'valid')
            wait.assert_called_once_with(1)

    def test_process_exit_and_automatic_classic_recovery(self):
        import subprocess,sys
        self.setup_project()
        # Exit without cleanup during phase two, after one of its two files.
        child=r"""
import os,sys
from pathlib import Path
from vision import upgrades as u,desk_tools as d
from vision.project_hub import Notebook
db=Notebook(Path(sys.argv[1]))
u.ROOT=db.path.parent/'vision'
u.api=lambda path:{'sha':'main'}
u.inventory=lambda sha:{'vision/compact.py':{'mode':'100644'}}
u.source=lambda n,ref:'size = 10\n'
files={'vision/timer.py':('helper',[]),'vision/compact.py':('wire',['vision/timer.py']),'test_minutes.py':('test',['vision/timer.py'])}
u.plan=lambda *a:u.phases(files,{})
def make(task,goals,n,old,context):
    if n=='test_minutes.py':os._exit(43)
    return ('def minutes(): return 25\n' if not old else 'size = 12\n'),'Ollama'
u.propose=make
u.handle('upgrade_jarvis','create a timer',d.Desk(db),lambda *a:False)
"""
        proc=subprocess.run([sys.executable,'-B','-c',child,str(self.desk.db.path)],timeout=30)
        self.assertEqual(proc.returncode,43)
        db=Notebook(self.desk.db.path)
        saved=u.checkpoint(db)
        self.assertEqual(saved['completed'],1)
        self.assertEqual(len(saved['done']),2)
        with patch.object(d,'Desk',return_value=d.Desk(db)),patch.object(u,'api',return_value=self.head),patch.object(u,'inventory',return_value=self.tree),patch.object(u,'source',return_value=self.old),patch.object(u,'plan') as plan,patch.object(u,'propose',return_value=(self.new_sources['test_minutes.py'],'local')) as make,patch.object(d,'classic_approve',return_value=False) as review,patch('builtins.print'):
            d.recover_classic()
            plan.assert_not_called()
            make.assert_called_once()
            self.assertEqual(make.call_args.args[2],'test_minutes.py')
            self.assertIn('def minutes()',make.call_args.args[4])
            review.assert_called_once()
        self.assertIsNone(u.checkpoint(db))
        self.assertEqual(self.path.read_text(),self.old)

    def test_pause_and_conflict(self):
        import threading
        self.setup_project()
        stop=threading.Event()
        stop.suspended=True
        def report(msg):
            if ' · saved' in msg:stop.set()
        with patch.object(u,'api',return_value=self.head),patch.object(u,'inventory',return_value=self.tree),patch.object(u,'source',return_value=self.old),patch.object(p,'route',return_value=('Ollama','local',{})),patch.object(p,'answer',side_effect=self.replies):
            u.handle('upgrade_jarvis','add timer feature',self.desk,Mock(),report,stop)
        self.assertEqual(u.checkpoint(self.desk.db)['completed'],1)
        with patch.object(u,'api',return_value={'sha':'different'}),self.assertRaisesRegex(ValueError,'main changed'):
            u.handle('resume_upgrade','',self.desk,Mock())
        self.path.write_text('local edits')
        with patch.object(u,'api',return_value=self.head),patch.object(u,'inventory',return_value=self.tree),patch.object(u,'source',return_value=self.old),patch.object(u,'propose') as make,self.assertRaisesRegex(ValueError,'conflicts'):
            u.handle('resume_upgrade','',self.desk,Mock())
        make.assert_not_called()
        self.assertEqual(self.path.read_text(),'local edits')
        self.assertIsNotNone(u.checkpoint(self.desk.db))

    def test_no_repeat_publication(self):
        self.setup_project()
        self.pr['head']['repo']={'full_name':u.REPO}
        with patch.object(u,'api',side_effect=[self.head,{'tree':list(self.tree.values())},self.head,{'sha':'tree2'},{'sha':'branch'},{},OSError()]),patch.object(u,'source',return_value=self.old),patch.object(p,'route',return_value=('Ollama','local',{})),patch.object(p,'answer',side_effect=self.replies),self.assertRaisesRegex(ValueError,'Check branch'):
            u.handle('upgrade_jarvis','add timer feature',self.desk,lambda *a:True)
        with patch.object(u,'api',return_value=[self.pr]) as api:
            u.handle('resume_upgrade','',self.desk,Mock())
            api.assert_called_once()
            self.assertTrue(api.call_args.args[0].startswith('pulls?'))
            self.assertEqual(len(api.call_args.args),1)
        self.assertIsNone(u.checkpoint(self.desk.db))
        self.assertEqual(u.pending(self.desk)['number'],12)

    def test_corrupt_state(self):
        u.checkpoint(self.desk.db)
        u.save_checkpoint(self.desk.db,dict(version=1,task='saved'))
        self.desk.db.query("UPDATE upgrade_drafts SET body='{}'")
        with self.assertRaisesRegex(ValueError,'integrity'):u.handle('resume_upgrade','',self.desk,Mock())

    def test_network_recovery_without_command(self):
        self.setup_project()
        with patch.object(u,'api',side_effect=[ValueError('GitHub request failed.'),self.head,{'tree':list(self.tree.values())}]),patch.object(u,'source',return_value=self.old),patch.object(p,'route',return_value=('Ollama','local',{})),patch.object(p,'answer',side_effect=self.replies),patch.object(u.time,'sleep') as wait:
            self.assertEqual(u.handle('upgrade_jarvis','add timer feature',self.desk,lambda *a:False),'Cancelled.')
            wait.assert_called_once_with(5)
        self.assertIsNone(u.checkpoint(self.desk.db))
