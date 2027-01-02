import subprocess
import unittest
from unittest.mock import Mock, patch
from vision import launch_checks as checks


class AutomaticSetup(unittest.TestCase):
    def test_no_install_for_working_model_or_unrecognized_synthetic_voice(self):
        repair = Mock()
        for code in (0, 42):
            self.assertEqual(checks.ensure("wake", lambda: code, repair), code)
        repair.assert_not_called()

    def test_repair_and_recheck_missing_package(self):
        probe, repair = Mock(side_effect=[1, 0]), Mock(return_value=0)
        self.assertEqual(checks.ensure("camera", probe, repair), 0)
        self.assertEqual(probe.call_count, 2)
        repair.assert_called_once()

    def test_failed_install_does_not_loop(self):
        probe = Mock(return_value=1)
        self.assertEqual(checks.ensure("tiny", probe, lambda: 1), 1)
        probe.assert_called_once()

    def test_driver_timeout(self):
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("probe", 8)):
            self.assertEqual(checks.execute(["probe"], timeout=8), 1)

    def test_device_failures_allow_launch(self):
        with patch.dict("sys.modules", air_camera=Mock()), patch.object(
                checks, "ensure", return_value=0), patch.object(checks, "execute", return_value=1):
            self.assertEqual(checks.run(), (True, "camera, microphone"))
