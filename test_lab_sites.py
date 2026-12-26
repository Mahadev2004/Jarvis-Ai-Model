import unittest
from unittest.mock import patch
from vision.lab_sites import SITES, MODULES, destination, launch
from vision.sakha import view_command

class SiteTests(unittest.TestCase):
    def test_aliases(self):
        for site in SITES:
            self.assertEqual(view_command("Jarvis, open "+site), "site/"+site)
            for section, aliases in MODULES[site].items():
                for alias in aliases:
                    self.assertEqual(view_command(alias+" lab kholo"), "site/"+site+"#"+section)

    def test_existing_commands(self):
        self.assertEqual(view_command("open science lab"), "lab")
        self.assertEqual(view_command("wave mode"), "wave")
        for cmd in ("open PowerPoint", "explain cosmos", "open cosmos and run calculator"):
            self.assertIsNone(destination(cmd))

    @patch("webbrowser.open",return_value=True)
    def test_deep_link(self, browser):
        launch(destination("Open neural network lab"))
        browser.assert_called_once_with("https://jarvis-forge.clymber-lab.workers.dev/#network",new=2)
        with self.assertRaises(ValueError):
            launch("forge#network/other")

    @patch("webbrowser.open",return_value=False)
    def test_cli(self, browser):
        import jarvis
        with patch("sys.argv", ["jarvis.py","nexus"]):
            self.assertEqual(jarvis.main(),0)
        browser.assert_called_once_with("https://jarvis-nexus.clymber-lab.workers.dev/",new=2)


class BridgeTests(unittest.TestCase):
    def setUp(self):
        from vision.lab_bridge import Bridge
        self.bridge = Bridge()
        self.addCleanup(self.bridge.server.server_close)
        self.addCleanup(self.bridge.server.shutdown)
        self.links = {}

    def pair(self, site):
        self.links[site] = self.bridge.link(site).split('.')[1]

    def post(self, site, route, data=None, token=None, origin=None):
        from http.client import HTTPConnection
        from vision.lab_bridge import ORIGINS
        import json
        conn = HTTPConnection('127.0.0.1', self.bridge.server.server_port, timeout=3)
        self.addCleanup(conn.close)
        conn.request('POST', '/'+route, json.dumps(data or {}), {
            'Authorization':'Bearer '+(token or self.links[site]),
            'Origin':origin or ORIGINS[site]})
        res = conn.getresponse()
        return res.status, json.loads(res.read() or b'{}')

    def test_controls(self):
        self.pair('genesis')
        self.assertIsNone(self.bridge.send('open PowerPoint'))
        self.assertIsNone(self.bridge.send('pause and delete all'))
        self.assertTrue(self.bridge.send('Jarvis, set gravity to three point seven.'))
        self.assertEqual(self.post('genesis','poll'),(200,{'actions':['set gravity to 3.7']}))

    def test_revocation(self):
        self.pair('cosmos')
        old = self.links['cosmos']
        self.pair('cosmos')
        self.assertEqual(self.post('cosmos','focus',token=old)[0],403)
        self.assertEqual(self.post('cosmos','focus',origin='https://example.com')[0],403)
        self.pair('forge')
        self.assertEqual(self.post('cosmos','focus',token=self.links['forge'])[0],403)
        self.assertEqual(self.post('cosmos','shell')[0],403)
        self.assertEqual(self.post('cosmos','focus')[0],200)
        self.assertEqual(self.bridge.active,'cosmos')

    def test_summary_only(self):
        self.pair('forge')
        self.pair('nexus')
        row = dict(mode='network',date='2026-12-26',result='Epochs 100')
        self.assertEqual(self.post('forge','snapshot',dict(row,notes='private'))[0],200)
        self.assertEqual(self.post('nexus','poll')[1]['runs'],[dict(row,site='Forge')])
