import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from vision import update_check as check


class UpdateDetection(unittest.TestCase):
    def test_checks_follow_code_changes_only(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"vision").mkdir()
            source = root/"vision"/"desktop.py"
            source.write_text("one")
            first = check.signature(root)
            (root/"config.py").write_text("user setting")
            (root/"memory").mkdir()
            (root/"memory"/"memory_store.json").write_text("{}")
            source.touch()
            self.assertEqual(check.signature(root), first)
            source.write_text("two")
            self.assertNotEqual(check.signature(root), first)

    def test_first_start_cache_recheck_and_update(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(check,"HOME",Path(folder)), \
                patch.object(check,"STAMP",Path(folder)/"stamp"),patch.object(
                    check,"signature",return_value="first") as version:
            self.assertEqual(check.pending(),"first")
            (Path(folder)/"last-check.json").write_text("{}")
            check.record("first")
            self.assertIsNone(check.pending())
            version.return_value="second"
            self.assertEqual(check.pending(),"second")
            check.record("second")
            self.assertIsNone(check.pending())
            check.request()
            self.assertEqual(check.pending(),"second")
