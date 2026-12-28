import http.client
import json
import threading
import unittest
from unittest.mock import patch

from console_lite import Console, HTTPServer


class ConsoleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = HTTPServer(("127.0.0.1", 0), Console)
        threading.Thread(target=cls.http.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()

    def request(self, method="GET", path="/", data=None, **headers):
        client = http.client.HTTPConnection(*self.http.server_address, timeout=3)
        options = {"Origin": f"http://127.0.0.1:{self.http.server_port}",
                   "Content-Type": "application/json", **headers}
        # An absent payload must not send literal JSON null. On Windows, unread
        # bytes can reset the socket before the client receives a rejection.
        body = None if data is None else json.dumps(data)
        client.request(method, path, body, options)
        response = client.getresponse()
        result = response.status, response.read()
        client.close()
        return result

    def test_ui(self):
        status, page = self.request()
        self.assertEqual(status, 200)
        self.assertIn(b'data-local="yes"', page)
        self.assertEqual(self.request(path="/config.py")[0], 404)

    def test_cross_origin(self):
        self.assertEqual(self.request("POST", "/command", Origin="https://example.org")[0], 403)
        self.assertEqual(self.request(Host="example.org")[0], 404)

    @patch("console_lite.subprocess.Popen")
    def test_unknown_app(self, launch):
        self.assertEqual(self.request("POST", "/command", {"action":"open","text":"other"})[0], 400)
        launch.assert_not_called()

    @patch("console_lite.subprocess.run")
    def test_chat(self, run):
        run.return_value.stdout = '"Hello"'
        self.assertEqual(self.request("POST", "/command", {"action":"chat","text":"Hi"}), (200,b'"Hello"'))
        self.assertEqual(run.call_args.kwargs["input"], "Hi")
