import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import jarvis


class DesktopTests(unittest.TestCase):
    def test_isolation(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "source"
            target = Path(folder) / "runtime"
            (source / "config").mkdir(parents=True)
            (source / "core").mkdir()
            (source / "config/api_keys.json").write_text("do not copy")
            (source / "core/prompt.txt").write_text("upstream")
            (source / "main.py").write_text("self.ui.get_plugin_settings = self._plugin_registry.settings_schemas")
            jarvis.stage(source, target)
            self.assertFalse((target / "config/api_keys.json").exists())
            self.assertIn("Sakha", (target / "core/prompt.txt").read_text(encoding="utf8"))
            self.assertEqual((source / "core/prompt.txt").read_text(), "upstream")
            tools = (target / "features.txt").read_text().split()
            self.assertEqual(len(tools), 26)
            for tool in tools:
                self.assertTrue((target / "features" / (tool+".py")).exists())
            with self.assertRaises(FileExistsError):
                jarvis.stage(source, target)

    @patch("urllib.request.urlopen", side_effect=AssertionError("unexpected network"))
    @patch("jarvis.subprocess.call", return_value=0)
    def test_offline_entrypoints(self, call, network):
        with tempfile.TemporaryDirectory() as temp, patch.object(jarvis,"ROOT",Path(temp)), \
             patch.object(sys,"prefix",sys.base_prefix):
            classic=Path(temp)/".venv-classic"/("Scripts/python.exe" if jarvis.os.name=="nt" else "bin/python")
            for installed in (False,True):
                if installed:
                    classic.parent.mkdir(parents=True)
                    classic.touch()
                for mode,name in [("lite","console_lite.py"),("offline","main.py")]:
                    with patch("sys.argv",["jarvis.py",mode]):
                        self.assertEqual(jarvis.main(),0)
                        expected=str(classic) if installed else sys.executable
                        call.assert_called_with([expected,name],cwd=jarvis.ROOT)

    @patch("jarvis.usable", return_value=True)
    def test_live_reuses_install(self, usable):
        with patch("sys.argv", ["jarvis.py", "live"]), patch.object(jarvis,"LIVE", Path.cwd()), \
             patch.object(jarvis,"PYTHON", Path(jarvis.sys.executable)), \
             patch("jarvis.setup") as setup, patch("jarvis.subprocess.call",return_value=0):
            self.assertEqual(jarvis.main(), 0)
            setup.assert_not_called()

    def test_failed_setup_is_not_published(self):
        import io
        import zipfile
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            payload = io.BytesIO()
            with zipfile.ZipFile(payload,"w") as archive:
                name = "Mark-LVIII-" + jarvis.REV
                archive.writestr(name+"/main.py","self.ui.get_plugin_settings = self._plugin_registry.settings_schemas")
                archive.writestr(name+"/core/prompt.txt","voice")
            payload.seek(0)
            with patch.object(jarvis,"HOME",base), patch.object(jarvis,"LIVE",base/"live"), \
                 patch.object(jarvis,"PYTHON",Path(jarvis.sys.executable)), \
                 patch("urllib.request.urlopen", return_value=payload), \
                 patch("jarvis.install_dependencies",side_effect=OSError("interrupted")):
                with self.assertRaises(OSError):
                    jarvis.setup()
                self.assertFalse(jarvis.LIVE.exists())

    @patch("jarvis.usable", return_value=True)
    def test_default_live(self, usable):
        with patch("sys.argv", ["jarvis.py"]), patch.object(jarvis, "LIVE", Path.cwd()), \
             patch.object(jarvis, "PYTHON", Path(jarvis.sys.executable)), \
             patch("jarvis.subprocess.call", return_value=0) as call:
            jarvis.main()
            self.assertEqual(call.call_args.args[0][-1], str(jarvis.ROOT/"vision"/"run.py"))
            self.assertEqual(call.call_args.kwargs["cwd"], Path.cwd())

    def test_voice(self):
        from vision.sakha import app_aliases, view_command
        self.assertEqual(view_command("Hey Jervis, chehra dikhao."), "face")
        self.assertEqual(view_command("Sakha, wave mode"), "wave")
        self.assertIsNone(view_command("Explain wave mode"))

        handler = app_aliases(lambda parameters: parameters["app_name"])
        params = {"app_name":"Brave draws"}
        self.assertEqual(handler(params), "brave")
        self.assertEqual(params["app_name"], "Brave draws")
        self.assertEqual(handler({"app_name":"Brave Beta"}), "Brave Beta")

    def test_widget_voice(self):
        from vision.sakha import view_command
        self.assertEqual(view_command("Hey Jarvis, open the main window."), "maximize")
        self.assertEqual(view_command("Jarvis, widget mode!"), "widget")
        self.assertIsNone(view_command("Explain widget mode"))
        self.assertIsNone(view_command("Maximize Chrome"))

    @patch("jarvis.time.sleep")
    def test_recovers_truncated_download(self, sleep):
        import io
        import zipfile
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as archive:
            archive.writestr("ok", "complete")
        data.seek(0)
        with tempfile.TemporaryDirectory() as folder, patch(
                "urllib.request.urlopen", side_effect=[io.BytesIO(b"broken"), data]):
            jarvis.download(Path(folder))
            self.assertEqual((Path(folder) / "ok").read_text(), "complete")
            sleep.assert_called_once()

    def test_incomplete_environment_repairs_before_launch(self):
        with patch.object(jarvis, "LIVE", Path.cwd()), patch("sys.argv", ["jarvis.py"]), \
             patch.object(jarvis, "PYTHON", Path(jarvis.sys.executable)), \
             patch("jarvis.usable", return_value=False), patch("jarvis.setup") as setup, \
             patch("jarvis.subprocess.call", return_value=0):
            self.assertEqual(jarvis.main(), 0)
            setup.assert_called_once()
