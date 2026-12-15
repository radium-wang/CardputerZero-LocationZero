"""First run. A user service owns the download, independently of the LCD app."""

import os
import subprocess
from pathlib import Path

CLI = "/usr/bin/locationzero"
STAGES = {"preparing", "installing", "verifying"}


class Setup:
    def __init__(self, app):
        self.app = app
        self.state = Path.home() / ".local/share/locationzero/setup.state"
        self.job = None
        self.check_at = 0
        app.setup = "start"

    def start(self):
        # A transient user unit needs no system-wide unit file. Type=oneshot
        # keeps the client waiting for the install result. The CLI's flock
        # serializes concurrent launches, including manual retries.
        self.job = subprocess.Popen(
            [
                "/usr/bin/systemd-run",
                "--user",
                "--quiet",
                "--collect",
                "--property=Type=oneshot",
                "--property=TimeoutStartSec=45min",
                "--property=Nice=10",
                "--property=NoNewPrivileges=yes",
                "--property=UMask=0077",
                CLI,
                "setup",
            ],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.app.setup = "preparing"

    def update(self, now):
        a = self.app
        before = a.setup
        if before == "failed":
            return False
        try:
            if before == "start":
                self.start()
                self.check_at = now + 0.5
            elif before == "ready":
                # Never interrupt an unsaved edit or change tabs underneath the user.
                if a.tab == 0 and a.drawer is None:
                    os.execv(CLI, [CLI])
            elif now >= self.check_at:
                self.check_at = now + 0.5
                result = self.job.poll()
                if result is not None:
                    a.setup = "failed"
                    if (
                        result == 0
                        and subprocess.run([CLI, "ready"], timeout=5, check=False).returncode == 0
                    ):
                        a.setup = "ready"
                else:
                    try:
                        stage = self.state.read_text(encoding="ascii").strip()
                    except FileNotFoundError:
                        stage = ""
                    if stage in STAGES:
                        a.setup = stage
        except (OSError, UnicodeError, subprocess.SubprocessError):
            a.setup = "failed"
        return a.setup != before

    def close(self):
        # Closing this client leaves the service running in the user's session.
        if self.job is not None and self.job.poll() is None:
            self.job.terminate()
            self.job.wait(timeout=3)
