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
