import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from vision import github_update as gu


class GithubUpdate(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        overrides = patch.multiple(gu,ROOT=self.base/"app",LIVE=self.base/"live",HOME=self.base/"backup")
        overrides.start()
        self.addCleanup(overrides.stop)
        self.old = {"vision/demo.py":b"x=1","online/tools/demo.py":b"x=1","gone.py":b"pass"}
        self.new = {"vision/demo.py":b"x=2","online/tools/demo.py":b"x=2","added.py":b"pass"}
        self.prev = {"sha":"a"*40,"files":{n:gu.blob(b) for n,b in self.old.items()}}
        for n,b in self.old.items():
            gu.atomic(gu.ROOT/n,b)
        gu.atomic(gu.LIVE/"tools/demo.py",b"x=1")
        gu.atomic(gu.ROOT/gu.STAMP,json.dumps(self.prev).encode())

    def test_update_and_preservation(self):
        protected = [gu.ROOT/n for n in ("config.py",".env","memory/memory_data.json",
                     "identity/face_name.txt","notes.txt")] + [gu.LIVE/"config/api_keys.json"]
        for p in protected:
            gu.atomic(p,b"local-only")
        with patch.object(gu,"api",return_value={"object":{"sha":"b"*40}}),patch.object(
                gu,"gate"),patch.object(gu,"snapshot",return_value=self.new):
            self.assertTrue(gu.update()[0])
            self.assertFalse(gu.update()[0])
        self.assertTrue(all(p.read_bytes()==b"local-only" for p in protected))
        self.assertFalse((gu.ROOT/"gone.py").exists())
        self.assertEqual((gu.LIVE/"tools/demo.py").read_bytes(),b"x=2")
        self.assertEqual(next(gu.HOME.glob("*/app/gone.py")).read_bytes(),b"pass")
        self.assertFalse(any(gu.HOME.rglob("config.py")))

    def test_conflict(self):
        gu.atomic(gu.ROOT/"vision/demo.py",b"local edit")
        with self.assertRaises(gu.Hold):
            gu.apply(self.prev,"b"*40,self.new)
        self.assertFalse((gu.ROOT/"added.py").exists())

    def test_offline_and_pause(self):
        with patch.dict("os.environ",{"GITHUB_ACTIONS":"false","JARVIS_RELOADED":""}),patch.object(
                gu,"api",side_effect=TimeoutError) as net:
            self.assertFalse(gu.startup(True))
            self.assertIn("unavailable",gu.status())
            gu.atomic(gu.HOME/"paused",b"")
            self.assertFalse(gu.startup(True))
            net.assert_called_once()

    def test_unverified(self):
        with patch.object(gu,"api",return_value={"workflow_runs":[]}):
            with self.assertRaises(gu.Hold):
                gu.gate("b"*40,"a"*40)
        for name in ("../x.py","C:/x.py","vision/a:stream.py","config.py","config/api_keys.json",
                     "memory/memory_store.json","identity/face_name.txt","vision/CON.py",".env"):
            self.assertFalse(gu.managed(name),name)

    def test_interruption(self):
        real = gu.atomic
        def interrupt(path,data):
            if path==gu.ROOT/"vision/demo.py":
                raise KeyboardInterrupt
            real(path,data)
        with patch.object(gu,"atomic",side_effect=interrupt),self.assertRaises(KeyboardInterrupt):
            gu.apply(self.prev,"b"*40,self.new)
        gu.restore()
        self.assertFalse((gu.ROOT/"added.py").exists())
        self.assertEqual((gu.LIVE/"tools/demo.py").read_bytes(),b"x=1")
        self.assertTrue((gu.ROOT/"gone.py").exists())

    def test_invalid_archive(self):
        sha="b"*40
        buf=io.BytesIO()
        names=["jarvis.py","vision/run.py","vision/github_update.py","Start-JARVIS.cmd","Start-JARVIS.pyw"]
        with zipfile.ZipFile(buf,"w") as z:
            for name in names:
                z.writestr("Jarvis-Ai-Model-"+sha+"/"+name,b"incorrect")
        tree=[dict(path=n,type="blob",mode="100644",sha=gu.blob(b"correct")) for n in names]
        with patch.object(gu,"api",return_value={"tree":tree}),patch.object(gu,"fetch",return_value=buf.getvalue()):
            with self.assertRaises(gu.Hold):
                gu.snapshot(sha)

    def test_display_version_and_manual_check(self):
        self.assertEqual(gu.version(),"aaaaaaaa")
        with patch.object(gu,"api",return_value={"object":{"sha":"a"*40}}):
            self.assertIn("Up to date",gu.check_only())
        with patch.object(gu,"api",side_effect=TimeoutError):
            self.assertIn("Cannot reach",gu.check_only())
        gu.atomic(gu.ROOT/gu.STAMP,b"broken")
        self.assertEqual(gu.version(),"Unknown")
        self.assertIn("Release information",gu.check_only())

    def test_manual_check_is_read_only_and_honors_gate(self):
        with patch.object(gu,"api",return_value={"object":{"sha":"b"*40}}),patch.object(
                gu,"gate") as gate,patch.object(gu,"snapshot") as download:
            self.assertIn("Available · bbbbbbbb",gu.check_only())
            gate.assert_called_once_with("b"*40,"a"*40)
            gu.atomic(gu.HOME/"paused",b"")
            self.assertIn("Enable startup",gu.check_only())
            self.assertTrue((gu.HOME/"paused").exists())
            gate.side_effect=gu.Hold("Waiting for Windows tests")
            self.assertIn("Waiting",gu.check_only())
            download.assert_not_called()
            self.assertEqual(gu.version(),"aaaaaaaa")

    def test_receipt_from_previous_release(self):
        gu.apply(self.prev,"b"*40,self.new)
        summary,detail = gu.receipt()
        self.assertIn("aaaaaaaa  →  bbbbbbbb",summary)
        self.assertIn("Added   added.py",detail)
        self.assertIn("Removed   gone.py",detail)
        self.assertIn("Updated   vision/demo.py",detail)
        self.assertNotIn("config.py",detail)

    def test_retry_only_on_approval(self):
        from unittest.mock import Mock
        for approved in (True,False):
            ask = Mock(return_value=approved)
            with patch.dict("os.environ",{"GITHUB_ACTIONS":"false","JARVIS_RELOADED":""}),patch.object(
                    gu,"update",side_effect=[TimeoutError(),(True,"Updated")]) as update:
                self.assertEqual(gu.startup(True,ask),approved)
                self.assertEqual(update.call_count,1+approved)
                ask.assert_called_once()
                self.assertEqual(ask.call_args.args[-1],"Try repair")

    def test_second_failure_does_not_loop(self):
        from unittest.mock import Mock
        ask = Mock(return_value=True)
        with patch.dict("os.environ",{"GITHUB_ACTIONS":"false","JARVIS_RELOADED":""}),patch.object(
                gu,"update",side_effect=gu.Retryable("Incomplete download")) as update:
            self.assertFalse(gu.startup(True,ask))
            self.assertEqual(update.call_count,2)
            self.assertEqual(ask.call_count,2)
            self.assertEqual(ask.call_args.args[0],"Update still pending")

    def test_no_prompt_if_current_and_no_repair_on_conflict(self):
        from unittest.mock import Mock
        ask = Mock(return_value=True)
        with patch.dict("os.environ",{"GITHUB_ACTIONS":"false","JARVIS_RELOADED":""}),patch.object(
                gu,"update",side_effect=[(False,"Up to date"),gu.Hold("Local edit")]) as update:
            self.assertFalse(gu.startup(True,ask))
            ask.assert_not_called()
            self.assertFalse(gu.startup(True,ask))
            ask.assert_called_once_with("Update deferred","Local edit")
            self.assertEqual(update.call_count,2)
