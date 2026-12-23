import json
from http.server import ThreadingHTTPServer
from threading import Thread
import unittest
from urllib.request import urlopen, Request
from server import LabHandler
import server as lab_server
from bridge_state import LabBridge


class HttpAPIIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        lab_server.COMMAND_BUS = LabBridge()
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), LabHandler)
        cls.address = f'http://127.0.0.1:{cls.server.server_port}'
        cls.worker = Thread(target=cls.server.serve_forever, daemon=True)
        cls.worker.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.worker.join(timeout=2)

    def post(self, path, payload):
        request = Request(self.address+path, data=json.dumps(payload).encode(), method='POST', headers={'Content-Type': 'application/json'})
        with urlopen(request, timeout=4) as response:
            return response.status,json.loads(response.read())

    def test_health_and_static_webpage(self):
        with urlopen(self.address+'/api/health',timeout=4) as response:
            self.assertTrue(json.loads(response.read())['ok'])
        with urlopen(self.address+'/',timeout=4) as response:
            self.assertIn(b'JARVIS Science Lab',response.read())

    def test_read_only_capability_catalog(self):
        with urlopen(self.address + '/api/mark/catalog', timeout=4) as response:
            result = json.load(response)
        self.assertEqual(result['plugin_id'], 'mark-science-lab')
        self.assertIn('quantum', result['modules'])
        self.assertIn('starMass', result['parameter_limits']['astronomy'])
        self.assertEqual(result['endpoints']['execute'], '/api/mark/execute')

    def test_live_command_dispatch(self):
        status, body=self.post('/api/mark/dispatch',{'command':'open astronomy','current_module':'physics'})
        self.assertEqual(status,202)
        idx=body['event']['id']
        with urlopen(self.address+f'/api/mark/events?after={idx-1}',timeout=4) as response:
            events=json.loads(response.read())['events']
        self.assertTrue(any(row['id']==idx and row['intent']['module']=='astronomy' for row in events))

    def test_structured_action_ack_and_live_status(self):
        import urllib.error
        with self.assertRaises(urllib.error.HTTPError) as offline:
            self.post('/api/mark/execute',{'intent': {'action':'select_module','module':'quantum'}})
        self.assertEqual(offline.exception.code,409)
        state={'module':'physics','playing':True,'parameters':{'gravity':9.81},'metrics':{'energy':-4}}
        self.post('/api/mark/state', {'client_id':'browser_testing_123','state':state})
        status, body=self.post('/api/mark/execute',{'intent':{'action':'set_parameter','module':'physics','parameter':'gravity','value':8.5}})
        self.assertEqual(status,202)
        eid=body['event']['id']
        with urlopen(self.address+f'/api/mark/events?after={eid-1}&client_id=browser_testing_123') as response:
            self.assertEqual(json.load(response)['events'][0]['id'],eid)
        state['parameters']['gravity']=8.5
        _,ack=self.post('/api/mark/ack',{'event_id':eid,'client_id':'browser_testing_123','ok':True,'state':state,'details':{'note':'updated'}})
        self.assertEqual(ack['status'],'applied')
        with urlopen(self.address+f'/api/mark/result?event_id={eid}') as response:
            self.assertEqual(json.load(response)['state']['parameters']['gravity'],8.5)
        with urlopen(self.address+'/api/mark/status') as response:
            self.assertEqual(json.load(response)['state']['parameters']['gravity'],8.5)

    def test_invalid_parameter_rejected(self):
        import urllib.error
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.post('/api/mark/execute',{'intent': {'action':'set_parameter','module':'quantum','parameter':'shots','value':123}})
        self.assertEqual(error.exception.code,400)


if __name__=='__main__':
    unittest.main()
