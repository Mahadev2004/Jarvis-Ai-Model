import unittest
from server import gesture_message
class DesktopLink(unittest.TestCase):
    def test_strip(self):
        self.assertEqual(gesture_message(dict(mode='palm',command='ignore me')),dict(mode='palm',dx=0,dy=0,zoomFactor=1))
    def test_reject(self):
        for data in ({'mode':'send'},{'mode':'thumb'},{'mode':'zoom','zoomFactor':9000},{'mode':'rotate','dx':float('nan')}):
            with self.assertRaises(ValueError):
                gesture_message(data)

    def test_link(self):
        import server,json
        from threading import Thread
        from urllib.request import Request,urlopen
        from urllib.error import HTTPError
        from unittest.mock import patch
        with server.ThreadingHTTPServer(('127.0.0.1',0),server.LabHandler) as http, patch.object(server,'VISION_KEY','test-link'):
            url=f'http://127.0.0.1:{http.server_port}'
            thread=Thread(target=http.serve_forever,daemon=True)
            thread.start()
            try:
                def send(key,origin):
                    headers={'Content-Type':'application/json','Origin':origin,'X-Vision':key}
                    with urlopen(Request(url+'/api/vision',b'{"mode":"palm"}',headers),timeout=2) as resp:
                        return json.load(resp)
                self.assertTrue(send('test-link',url)['ok'])
                for k,o in [('wrong',url),('test-link','https://invalid.example')]:
                    with self.assertRaises(HTTPError) as err:
                        send(k,o)
                    self.assertEqual(err.exception.code,403)
            finally:
                http.shutdown()
                thread.join()
