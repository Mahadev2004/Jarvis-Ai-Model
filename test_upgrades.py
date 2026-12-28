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
        for step in range(3):
            self.assertEqual(self.simulate(Mock(side_effect=[True]*step+[False])),'Cancelled.')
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
