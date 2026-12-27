import json
import os
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
from uuid import uuid4

from vision import project_hub as h
from vision.sakha import view_command


class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        size = int(self.headers.get('Content-Length', 0))
        body = json.loads(self.rfile.read(size)) if size else None
        self.server.calls.append((self.path, body, self.headers))
        self.send_response(self.server.status)
        self.send_header('Content-Type', 'application/json')
        self.end_headers()
        self.wfile.write(b'{"id":"test-only"}')

    do_POST = do_GET


class Workspace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(('127.0.0.1', 0), Fixture)
        cls.thread = Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.thread.join()
        cls.srv.server_close()

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = h.Notebook(Path(tmp.name)/'test.sqlite')
        self.srv.status = 200
        self.srv.calls = []
        base = 'http://127.0.0.1:' + str(self.srv.server_port)
        env = patch.dict(os.environ, {
            'JARVIS_DEMARLY_URL':base+'/api',
            'JARVIS_FOUNDEROS_URL':base+'/api/v1/fos',
            'JARVIS_OPENULTRON_URL':base,
            'JARVIS_FOUNDEROS_COOKIE':'csrf_token=example',
            'JARVIS_OPENULTRON_TOKEN':'test'}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    def test_reopen_and_isolation(self):
        t = self.db.add('Jarvis','Read files','Task')
        self.db.add('Other','Read files')
        self.db.change(t, 'Done')
        db = h.Notebook(self.db.path)
        self.assertEqual([r['state'] for r in db.entries('Jarvis','READ')],['Done'])
        db.change(t, 'Open')
        db.change(t, 'Cancelled')
        with self.assertRaises(ValueError):
            db.change(t, 'Done')
        self.assertFalse(self.srv.calls)

    def test_federated_queries(self):
        for service in h.SERVICES:
            h.search(service, 'voice & UI')
        d,f,u = self.srv.calls
        self.assertEqual(d[0], '/api/knowledge/search?q=voice+%26+UI&limit=8')
        self.assertEqual(f[0], '/api/v1/fos/brain/search?q=voice+%26+UI&limit=8')
        self.assertEqual(u[:2], ('/v1/memory/search', {'query':'voice & UI','top_k':8}))
        self.assertEqual(u[2]['Authorization'],'Bearer test')
        self.assertIsNone(d[2]['Authorization'])
        self.assertIsNone(u[2]['Cookie'])

    def test_dispatch_and_duplicate(self):
        agent = str(uuid4())
        for target in h.SEND:
            t = self.db.add('A','Review changes','Task')
            self.db.send(t,target,agent)
            with self.assertRaises(ValueError):
                self.db.send(t,target,agent)
        d,f,m,u = self.srv.calls
        self.assertEqual(d[0], '/api/handoffs')
        self.assertEqual(d[1]['idempotency_key'], d[2]['Idempotency-Key'])
        self.assertEqual(f[0], '/api/v1/fos/brain/ingest/text')
        self.assertEqual(f[2]['X-CSRF-Token'], 'example')
        self.assertEqual(m[1]['metadata'], {'project':'A'})
        self.assertEqual(u[0], '/v1/managed-agents/'+agent+'/tasks')
        self.assertTrue(all(r['state']=='Submitted' for r in self.db.entries('A')))

    def test_uncertain_write_never_replays(self):
        self.srv.status = 503
        t = self.db.add('Demo','Summary')
        with self.assertRaises(RuntimeError):
            self.db.send(t,h.SEND[2],'')
        self.assertEqual(self.db.entries('Demo')[0]['state'],'Check remote')
        with self.assertRaises(ValueError):
            self.db.send(t,h.SEND[2],'')
        self.assertEqual(len(self.srv.calls),1)

    def test_no_redirect_or_external_host(self):
        self.srv.status = 302
        with self.assertRaises(RuntimeError):
            h.search(h.FOUNDER,'test')
        for url in ('http://example.org:123', 'http://127.0.0.1:12/?x=1','http://a@localhost:12'):
            os.environ['JARVIS_FOUNDEROS_URL'] = url
            with self.assertRaises(ValueError):
                h.endpoint(h.FOUNDER)
        with self.assertRaises(ValueError):
            h.agent_id('../bad')
        self.assertEqual(len(self.srv.calls),1)

    def test_voice(self):
        self.assertEqual(view_command('Jarvis, open projects.'),'projects')
        self.assertIsNone(view_command('What are my open projects?'))
