from unittest import TestCase
from unittest.mock import patch,Mock
from pathlib import Path
import tempfile,os
from vision import compute,project_mcp as m,connections as c

class StudioTest(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d=m.Desk(m.Notebook(Path(tmp.name)/'db'))
        self.s=compute.Studio(self.d)

    def test_protected_read(self):
        for role in ['Tasks only','Reader']:
            token=m.issue(self.d,'work','bot',role)
            client=m.Session(self.d,'work','bot',token)
            self.assertEqual(client.call('open_tasks',{}),[])
            with self.assertRaises(ValueError):client.call('propose',{'text':'idea'})
            if role=='Tasks only':
                with self.assertRaises(ValueError):client.call('search',{'query':'test'})

    def test_render(self):
        for i in range(3):self.s.enqueue('test','Local document '+str(i))
        self.s.enqueue('private','Private')
        rows=self.s.render('test')
        self.assertEqual(len(rows),3)
        for r in rows:
            self.assertEqual(r['state'],'Done')
            self.assertTrue(Path(r['output']).read_bytes().startswith(b'%PDF'))
        self.assertEqual(self.s.report('private')[0]['state'],'Queued')
        self.assertEqual(self.s.render('test'),rows)

    def test_billing(self):
        self.d.put('test','rates',{'A/M':['2','5']})
        for _ in range(2):self.s.meter('1','test','A','M',500,200)
        self.s.meter('2','test','A','M',None,None)
        row=self.s.costs('test')[0]
        self.assertEqual(row['calls'],2)
        self.assertAlmostEqual(row['estimated_USD'],.002)
        self.assertEqual(row['unpriced'],1)

    @patch.dict(os.environ,{'COMPOSIO_API_KEY':'dummy','COMPOSIO_USER_ID':'u','COMPOSIO_ACCOUNT_ID':'a'})
    @patch('httpx.post')
    def test_connector(self,post):
        with self.assertRaises(ValueError):c.catalog('../test',{})
        post.assert_not_called()
        c.catalog('TOOL_TEST',{'test':1})
        self.assertEqual(post.call_args.kwargs['json']['connected_account_id'],'a')

    @patch.dict(os.environ,{'JARVIS_TELEGRAM_CHAT':'123'})
    @patch.object(c,'telegram')
    def test_telegram(self,t):
        def msg(owner,text):
            return {'message':{'chat':{'type':'private','id':owner},'from':{'id':owner},'text':text}}
        t.return_value=[msg(123,'me'),msg(456,'other')]
        self.assertEqual(c.receive(),'me')

    def test_cloud(self):
        host=compute.Desktop()
        with self.assertRaises(ValueError):host.execute('pass')
        host.sandbox=Mock()
        host.sandbox.commands.run.return_value=Mock(stdout='ok',stderr='')
        self.assertEqual(host.execute('print("ok")')['stdout'],'ok')
        host.stop()
        self.assertIsNone(host.sandbox)

    def test_worker(self):
        self.d.db.add('p','private material')
        self.d.db.add('p','approved task','Task')
        token=m.issue(self.d,'p','bot','Worker')
        client=m.Session(self.d,'p','bot',token)
        with self.assertRaises(ValueError):client.call('search',{'query':'private'})
        m.assign(self.d,self.d.db.entries('p')[0],'bot')
        task=client.call('claim',{})
        self.assertEqual(task['task'],'approved task')
        self.assertEqual(client.call('claim',{}),{'status':'idle'})
        result={'lease':task['lease'],'text':'answer'}
        client.call('submit',result)
        with self.assertRaises(ValueError):client.call('submit',result)
        self.assertEqual(self.d.history('p')[0]['state'],'Review')

    def test_cloud_render(self):
        import shlex,sys,subprocess
        host=compute.Desktop()
        host.sandbox=Mock()
        rendered=[]
        def run(cmd,timeout):
            args=shlex.split(cmd)
            args[0]=sys.executable
            args[-1]=str(self.d.db.path.parent/'remote.pdf')
            subprocess.run(args,check=True,timeout=timeout)
            rendered.append(Path(args[-1]).read_bytes())
        host.sandbox.commands.run.side_effect=run
        host.sandbox.files.read.side_effect=lambda *a,**kw:rendered[0]
        self.s.enqueue('sample','A quoted "line"')
        row=self.d.q('SELECT * FROM renders')[0]
        self.assertEqual(compute.render_cloud(self.s,host,'sample',row)['state'],'Done')
        with self.assertRaises(ValueError):compute.render_cloud(self.s,host,'sample',row)
