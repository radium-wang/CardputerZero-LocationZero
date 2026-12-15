"""Offline tests for the first-run LCD and non-blocking installer client."""

import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "device"))
from app import App
from display import Screen, pack
from setup_backend import CLI, Setup


class FirstRun(unittest.TestCase):
    def setUp(self):
        self.app = App()
        self.setup = Setup(self.app)
        self.setup.state = Mock()
        self.popen = self.enterContext(patch("setup_backend.subprocess.Popen"))
        self.job = self.popen.return_value
        self.job.poll.return_value = None
        self.run = self.enterContext(patch("setup_backend.subprocess.run"))
        self.switch = self.enterContext(patch("setup_backend.os.execv"))

    def test_download_once_then_enter_verified_environment(self):
        self.assertTrue(self.setup.update(0))
        command = self.popen.call_args.args[0]
        self.assertEqual(command[:2], ["/usr/bin/systemd-run", "--user"])
        self.assertEqual(command[-2:], [CLI, "setup"])
        self.assertIn("--collect", command)
        self.assertNotIn("--no-block", command)
        # Preserve the safety limits of the original standalone unit.
        reference = Path(__file__).resolve().parents[1] / "packaging/locationzero-setup.service"
        for line in reference.read_text().split("[Service]")[1].splitlines():
            if line and not line.startswith("ExecStart="):
                self.assertIn(f"--property={line}", command)
        for n, stage in enumerate(["preparing", "installing", "verifying"], 1):
            self.setup.state.read_text.return_value = stage
            self.setup.update(n)
            self.assertEqual(self.app.setup, stage)
            self.app.key("enter")
            self.assertIsNone(self.app.request)
            self.assertEqual(len(pack(Screen(self.app).draw())), 108800)
        self.popen.assert_called_once()
        self.job.poll.return_value = 0
        self.run.return_value.returncode = 0
        self.setup.update(4)
        self.assertEqual(self.app.setup, "ready")
        self.setup.update(5)
        self.switch.assert_called_once_with(CLI, [CLI])

    def test_retry_on_error(self):
        self.setup.update(0)
        self.job.poll.return_value = 1
        self.setup.update(1)
        self.assertEqual(self.app.setup, "failed")
        self.setup.update(2)
        self.app.key("enter")
        self.setup.update(3)
        self.assertEqual(self.popen.call_count, 2)
        self.job.poll.return_value = 0
        self.run.return_value.returncode = 1
        self.setup.update(4)
        self.assertEqual(self.app.setup, "failed")
        self.switch.assert_not_called()

    def test_ready_does_not_discard_an_edit(self):
        self.setup.update(0)
        for key in ("right", "4", "w", "7"):
            self.app.key(key)
        self.job.poll.return_value = 0
        self.run.return_value.returncode = 0
        self.setup.update(1)
        self.setup.update(2)
        self.switch.assert_not_called()
        self.assertEqual(self.app.editor.values[0], "w7")
        self.app.key("esc")
        self.app.key("esc")
        self.setup.update(3)
        self.switch.assert_called_once()

    def test_offline_session_can_close(self):
        self.setup.update(0)
        self.setup.close()
        self.job.terminate.assert_called_once()
        self.job.wait.assert_called_once()
        self.run.assert_not_called()
