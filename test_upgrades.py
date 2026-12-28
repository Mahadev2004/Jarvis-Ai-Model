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
        folder=Path(temp.name)
        self.desk=d.Desk(Notebook(folder/'db'),folder)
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

    def test_cancel(self):
        with patch.object(u,'api') as api:
            self.assertEqual(u.handle('upgrade_jarvis','larger widget',self.desk,lambda *a:False),'Cancelled.')
            api.assert_not_called()
            api.return_value={'sha':'main'}
            with patch.object(u,'source',return_value=(self.old,'blob')),patch.object(u,'propose',return_value=(self.new,'engine')):
                self.assertEqual(u.handle('upgrade_jarvis','larger widget',self.desk,Mock(side_effect=[True,False])),'Cancelled.')
                self.assertEqual(api.call_count,1)

    def test_branch(self):
        with patch.object(u,'api',side_effect=[{'sha':'main'},{'sha':'main'},{},{'commit':{'sha':'branch'}},self.pr]) as api,patch.object(u,'source',return_value=(self.old,'blob')),patch.object(u,'propose',return_value=(self.new,'engine')):
            u.handle('upgrade_jarvis','larger widget',self.desk,lambda *a:True)
            branch=api.call_args_list[3].args[1]['branch']
            self.assertTrue(branch.startswith('jarvis/upgrade-'))
            self.assertEqual(api.call_args_list[4].args[1]['head'],branch)
            self.assertEqual(self.path.read_text(),self.old)

    def install(self,yes=True):
        with patch.object(u,'api',side_effect=[self.pr,{'sha':'main'},{'workflow_runs':[self.run_info]}]),patch.object(u,'source',return_value=(self.new,'blob')):
            return u.install(self.desk,lambda *a:yes)

    def test_install(self):
        self.assertEqual(self.install(False),'Cancelled.')
        self.assertIn('Installed',self.install())
        self.assertEqual(self.path.read_text(),self.new)
        self.assertEqual(next(self.path.parent.glob('*.bak')).read_text(),self.old)

    def test_block(self):
        for item,key,value in [(self.run_info,'conclusion','failure'),(self.pr,'merged',False),(self.pr['head'],'sha','different')]:
            with patch.dict(item,{key:value}),self.assertRaises(ValueError):self.install()
        self.path.write_text('local edit')
        with self.assertRaises(ValueError):self.install()
        self.assertEqual(self.path.read_text(),'local edit')
