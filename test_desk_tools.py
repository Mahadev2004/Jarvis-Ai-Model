from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock,patch
import json,os,tempfile
from vision import desk_tools as d,personal as p
from vision.project_hub import Notebook

class VoiceTools(TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home=Path(temp.name)
        self.db=Notebook(self.home/'test.sqlite3')
        self.desk=d.Desk(self.db,self.home)
        self.desk.save('output',str(self.home/'my files'))

    def test_voice(self):
        for phrase,action in [('open Claude','open_claude'),('open Claude Code','open_claude_code'),
                ('ask Claude Code to review','ask_claude_code'),('open Claude in Brave','brave_claude'),
                ('ask Ollama to write','ask_ollama'),('list my Ollama models','list_models'),
                ('open my reverse engineering agent','open_agent'),('teach me n eight n','learn_n8n'),
                ('create a PDF about climate','generate_document'),('open my last document','open_last'),
                ('build an n8n workflow for feedback','build_workflow')]:
            self.assertEqual(d.command('Jarvis, '+phrase)['action'],action)
        self.assertIsNone(d.command('show my calendar'))

    def test_no_provider_fallback(self):
        with patch.dict(os.environ,{'ANTHROPIC_API_KEY':'do-not-use','ANTHROPIC_BASE_URL':'https://example.org',
                                  'JARVIS_ANTHROPIC_MODEL':'cloud'}),patch.object(p,'pressure',return_value=False),patch.object(p,'resources',return_value={}),patch.object(p,'preferences',return_value={}),patch.object(d,'executable',return_value='claude'),patch('subprocess.run') as run:
            run.return_value=Mock(returncode=0,stdout='Local answer')
            self.assertEqual(p.answer('test','Claude Code','local:4b'),'Local answer')
            env=run.call_args.kwargs['env']
            self.assertNotIn('ANTHROPIC_API_KEY',env)
            self.assertEqual(env['ANTHROPIC_BASE_URL'],'http://127.0.0.1:11434')
            self.assertEqual(env['ANTHROPIC_MODEL'],'local:4b')
            self.assertIn('--tools',run.call_args.args[0])
            with self.assertRaises(ValueError):p.answer('x','Claude Code','x:cloud')

    def test_discovery(self):
        project=self.home/'src'
        folder=project/'.claude'/'agents'
        folder.mkdir(parents=True)
        (folder/'agent.md').write_text('---\nname: helper\n---\n')
        (project/'.mcp.json').write_text(json.dumps({'mcpServers':{'sample':{'env':{'SECRET':'never-print'}}}}))
        with patch.dict(os.environ,{'CLAUDE_CONFIG_DIR':str(self.home/'.claude')}):
            self.assertEqual(d.registrations(project,self.home),['MCP · sample','Subagent · helper'])

    def test_saves(self):
        first=d.export(self.desk.folder(),'Report','One','docx')
        second=d.export(self.desk.folder(),'Report','Two','docx')
        self.assertNotEqual(first,second)
        self.assertIn('One',d.preview(first))
        self.assertIn('Two',d.preview(second))
        self.assertEqual(self.desk.find('report docx'),[first.resolve()])
        self.assertNotIn('..',d.export(self.desk.folder(),'../../test','OK','txt').name)

    def test_allowed(self):
        denied=self.home/'out.txt'
        denied.write_text('unrelated')
        self.assertFalse(self.desk.allowed(denied))
        secret=d.export(self.desk.folder(),'private_key','test','txt')
        self.assertFalse(self.desk.allowed(secret))
        self.assertFalse(self.desk.find('private'))
        with self.assertRaises(ValueError):d.export(self.desk.folder(),'title','body','exe')

    @patch('httpx.Client')
    def test_workflow(self,client):
        flow=d.workflow('Write a short brief','m')
        self.assertFalse(flow['active'])
        self.assertTrue(flow['nodes'][1]['parameters']['url'].startswith('http://127.0.0.1:11434/'))
        self.desk.save('hooks',{'test':'sample'})
        req={'action':'run_workflow','title':'test','text':'hello'}
        self.assertEqual(d.run(req,lambda *a:False,self.db),'Cancelled.')
        client.assert_not_called()
        d.run(req,lambda *a:True,self.db)
        client.return_value.__enter__.return_value.post.assert_called_once_with('http://127.0.0.1:5678/webhook/sample',json={'text':'hello'})

    def test_document_request(self):
        with patch.object(p,'route',return_value=('Ollama','m',{})),patch.object(p,'answer',return_value='Report body'):
            d.run(d.command('Create a document about Test topic'),lambda *a:True,self.db)
        self.assertIn('Report body',d.preview(self.desk.find('Test topic')[0]))
        d.run({'action':'save_last','text':'Another title','format':'md'},lambda *a:True,self.db)
        self.assertEqual(self.desk.find('another title')[0].read_text(),'Report body')

    def test_discovery_and_rename(self):
        from vision import app_finder as finder
        self.assertEqual(d.command('open Misty Editor')['action'],'discover_app')
        first=finder.Entry('Misty Editor','Start','Publisher.Editor')
        second=finder.Entry('Misty Photo','Start','Publisher.Photo')
        pick=Mock(return_value=second)
        with patch.object(finder,'catalog',return_value=[first,second]),patch.object(finder,'launch') as launch:
            finder.open_named('Misty Editor',self.desk,Mock(),pick)
            pick.assert_not_called()
            launch.assert_called_once_with(first)
            finder.open_named('Misty',self.desk,Mock(),pick)
            pick.assert_called_once()
            launch.assert_called_with(second)
            finder.open_named('Misty',d.Desk(self.db,self.home),Mock(),pick)
            pick.assert_called_once()
            launch.assert_called_with(second)

    def test_catalog_refresh(self):
        from vision import app_finder as finder
        new=finder.Entry('Something New','Start','Publisher.New')
        with patch.object(finder,'catalog',side_effect=[[],[new]]) as catalog,patch.object(finder,'launch') as launch:
            finder.open_named('Something New',self.desk,Mock())
            self.assertEqual(catalog.call_count,2)
            launch.assert_called_once_with(new)

    def test_no_speech_as_shell(self):
        from vision import app_finder as finder
        with patch.object(finder,'catalog',return_value=[]),patch.object(finder,'launch') as launch:
            finder.open_named('totally unknown & exit',self.desk,Mock())
            launch.assert_not_called()
        self.assertIsNone(d.command('open https://example.org'))

class StartupDiscovery(TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home=Path(temp.name).resolve()
        self.desk=d.Desk(Notebook(self.home/'db'),self.home)
        env=patch.dict(os.environ,{'CLAUDE_CONFIG_DIR':str(self.home/'.claude'),'ANTHROPIC_MODEL':'local','JARVIS_OLLAMA_MODEL':''})
        env.start()
        self.addCleanup(env.stop)
        self.project=self.home/'work'
        self.project.mkdir()
        (self.home/'.claude.json').write_text(json.dumps({'projects':{str(self.project):{'mcpServers':{'ghidra-mcp':{'token':'secret'}}}}}))
        self.addCleanup(setattr,d,'_inventory',None)
        d._inventory=None

    def test_agent_approval(self):
        with patch.object(d,'local_model',return_value='local'),patch.object(d,'claude_session') as launch:
            self.assertEqual(d.agent_session(self.desk,lambda *a:False,'describe the project'),'Cancelled.')
            launch.assert_not_called()
            d.agent_session(self.desk,lambda *a:True,'describe the project')
            settings,name,task=launch.call_args.args
            self.assertEqual((settings['project'],name,task),(str(self.project),'MCP · ghidra-mcp','describe the project'))
            self.assertNotIn('project',self.desk.settings)
            (self.project/'.mcp.json').write_text('{"mcpServers":{"reverse-engineer":{}}}')
            self.assertIn('No unique',d.agent_session(self.desk,lambda *a:True,''))
            self.assertEqual(launch.call_count,1)

    def test_offline(self):
        with patch.object(p,'ollama_models',side_effect=OSError),patch.object(d,'n8n',side_effect=OSError),patch.object(d,'executable',return_value='installed'),patch('subprocess.Popen') as launch:
            d.discover(self.desk)
            report=d.status(self.desk)
            self.assertIn('not responding',report)
            self.assertIn('ghidra-mcp',report)
            self.assertNotIn('secret',report)
            launch.assert_not_called()

    def test_preferences(self):
        models=[{'name':'text'},{'name':'local:latest'},{'name':'other'}]
        caps={('text',None):('completion',),('other',None):('completion','tools'),('local:latest',None):('completion','tools')}
        with patch.dict(p.CAPABILITIES,caps),patch.object(p,'resources',return_value={'ram':9}),patch.object(p,'preferences',return_value={}):
            self.assertEqual(d.local_model({},models,True),'local:latest')
            self.assertEqual(d.local_model({'model':'other'},models,True),'other')
            self.assertEqual(d.local_model({},models),'text')
            self.assertRaises(ValueError,d.local_model,{},models[:1],True)

    def test_webhooks(self):
        item={'name':'My Notes','active':True,'nodes':[{'type':'n8n-nodes-base.webhook','parameters':{'httpMethod':'POST','path':'notes'}}]}
        self.assertEqual(d.workflow_hooks([item]),{'my notes':'notes'})
        self.assertEqual(d.workflow_hooks([item,item]),{})
        self.assertEqual(d.workflow_hooks([dict(item,active=False)]),{})
        item['nodes'][0]['parameters']['path']='../bad'
        self.assertEqual(d.workflow_hooks([item]),{})

    def test_commands(self):
        self.assertEqual(d.command('Jarvis, check my local tools')['action'],'check_tools')
        self.assertEqual(d.command('ask my reverse engineering agent to describe my project')['text'],'describe my project')
        self.assertEqual(d.command('use Claude integration helper')['action'],'select_agent')
