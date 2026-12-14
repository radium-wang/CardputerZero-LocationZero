"""Inspect a fresh package in memory. Never install it or open a USB device."""

import asyncio
import io
import json
import os
import runpy
import struct
import subprocess
import sys
import tarfile
import unittest
from email.parser import BytesParser
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "packaging"


def unpack(data):
    members = {}
    stream = io.BytesIO(data)
    assert stream.read(8) == b"!<arch>\n"
    while header := stream.read(60):
        assert header[58:] == b"`\n"
        size = int(header[48:58])
        members[header[:16].decode().strip()] = stream.read(size)
        stream.read(size % 2)
    return members


def files(data):
    result = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        for item in archive:
            assert item.uid == item.gid == 0 and not item.mode & 0o6022
            assert not item.name.startswith("/") and ".." not in item.name.split("/")
            if item.isdir():
                continue
            key = item.name.removeprefix("./")
            assert item.isfile() and key not in result
            result[key] = (archive.extractfile(item).read(), item.mode)
    return result


class PackageTest(unittest.TestCase):
    def test_build(self):
        build = runpy.run_path(str(PACK / "build-deb.py"))["build"]
        name, data = build()
        self.assertEqual((name, data), build())
        members = unpack(data)
        self.assertEqual(members["debian-binary"], b"2.0\n")
        meta = files(members["control.tar.gz"])
        self.assertEqual(set(meta), {"control"})
        fields = BytesParser().parsebytes(meta["control"][0])
        manifest = json.loads((ROOT / "app-builder.json").read_text())
        self.assertEqual(fields["Version"], manifest["version"])
        self.assertEqual(fields["Architecture"], "arm64")
        self.assertEqual(fields["Package"], "locationzero")
        self.assertEqual(name, f"locationzero_{fields['Version']}_arm64.deb")
        for dep in ["python3-pil", "python3-venv", "usbmuxd", "util-linux", "systemd"]:
            self.assertIn(dep, fields["Depends"])
        installed = files(members["data.tar.gz"])
        self.assertEqual(installed["usr/bin/locationzero"][1], 0o755)
        subprocess.run(["sh", "-n"], input=installed["usr/bin/locationzero"][0], check=True)
        app = "usr/lib/locationzero/"
        menu = "usr/share/APPLaunch/"
        for source in (ROOT / "device").iterdir():
            if source.suffix in {".py", ".png", ".ttf", ".json", ".txt", ".md"}:
                self.assertEqual(installed[app + source.name][0], source.read_bytes())
        self.assertEqual(installed[app + "mount.py"][0], (PACK / "mount.py").read_bytes())
        unit = "usr/lib/systemd/user/locationzero-setup.service"
        self.assertTrue(manifest["store"]["permissions"]["background_service"])
        self.assertTrue(manifest["store"]["permissions"]["network"])
        self.assertEqual(
            installed[unit], ((PACK / "locationzero-setup.service").read_bytes(), 0o644)
        )
        service = installed[unit][0].decode().splitlines()
        self.assertIn("Type=oneshot", service)
        self.assertIn("ExecStart=/usr/bin/locationzero setup", service)
        self.assertNotIn("[Install]", service)
        self.assertNotIn("RemainAfterExit=yes", service)
        for key in installed:
            self.assertTrue(
                key.startswith((app, menu, "usr/share/doc/locationzero/"))
                or key in ("usr/bin/locationzero", unit),
                key,
            )
        desktop = installed[menu + "applications/locationzero.desktop"][0].decode().splitlines()
        self.assertIn("Exec=/usr/bin/locationzero", desktop)
        self.assertIn("Name=" + manifest["app_name"], desktop)
        self.assertIn("Icon=share/images/locationzero.png", desktop)
        icon = installed[menu + "share/images/locationzero.png"][0]
        self.assertEqual(icon, (ROOT / manifest["store"]["icon"]).read_bytes())
        self.assertEqual(struct.unpack_from(">II", icon, 16), (256, 256))

    def test_setup_script(self):
        # Stub the downloaded runtime, file writes and lock. The real setup
        # function runs under sh, with no network, USB or user files involved.
        script = (PACK / "locationzero").read_text()
        verify = script.split(" -I -c '", 1)[1].split('\' "$version"', 1)[0]
        compile(verify, "locationzero verify", "exec")
        setup = script.split("setup() {", 1)[1].split("\n}", 1)[0]
        setup = setup.replace('9>"$data_dir/setup.lock"', "9>/dev/null")
        setup = setup.replace("/usr/bin/python3", "fake_venv")
        stubs = """
set -eu
backend=fake_pip
version=11.77.0
data_dir=/nonexistent
env_dir=$data_dir
mkdir() { :; }
stage() { echo "stage:$1"; }
flock() { [ "$1" != -n ] || [ "$mode" != locked ]; }
ready() { [ "$mode" = locked ]; }
verify() { [ "$mode" = installed ] || [ "$mode" = downloaded ]; }
fake_venv() { :; }
fake_pip() {
    [ "$PIP_CONFIG_FILE" = /dev/null ] && [ "$TMPDIR" = "$HOME/.cache/locationzero/tmp" ] || return 2
    case "$*" in
        *"--isolated"*"--index-url https://pypi.org/simple"*"pymobiledevice3==11.77.0") ;;
        *) return 3 ;;
    esac
    if [ "$mode" = offline ]; then return 1; fi
    if [ "$mode" = fresh ]; then mode=downloaded; fi
}
"""
        for mode, stages, code in [
            ("fresh", ["preparing", "installing", "verifying", "ready"], 0),
            ("installed", ["preparing", "ready"], 0),
            ("offline", ["preparing", "installing", "failed"], 1),
            ("broken", ["preparing", "installing", "verifying", "failed"], 1),
            ("locked", [], 0),
        ]:
            with self.subTest(mode=mode):
                result = subprocess.run(
                    ["sh", "-c", stubs + "setup() {" + setup + "\n}\nsetup"],
                    check=False,
                    env={"mode": mode, "HOME": "/nonexistent"},
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(result.returncode, code, result.stderr)
                self.assertEqual(
                    [line[6:] for line in result.stdout.splitlines() if line.startswith("stage:")],
                    stages,
                )

    def test_mount_restricts_target(self):
        mount = runpy.run_path(str(PACK / "mount.py"))
        usb = SimpleNamespace(is_usb=True, serial="USB")
        peer = SimpleNamespace(is_usb=False, serial="WIFI")
        mux = SimpleNamespace(list_devices=AsyncMock())
        modules = {"pymobiledevice3": SimpleNamespace(usbmux=mux), "pymobiledevice3.usbmux": mux}
        with patch.dict(sys.modules, modules):
            for connected in [[], [peer], [usb, usb]]:
                mux.list_devices.return_value = connected
                with self.assertRaises(SystemExit):
                    asyncio.run(mount["target"]())
            mux.list_devices.return_value = [peer, usb]
            env = {"PYMOBILEDEVICE3_UDID": "OTHER", "USBMUXD_SOCKET_ADDRESS": "REMOTE"}
            with patch.dict(os.environ, env), patch("os.execl") as execl:
                mount["main"]()
                self.assertNotIn("USBMUXD_SOCKET_ADDRESS", os.environ)
                self.assertEqual(os.environ["PYMOBILEDEVICE3_UDID"], "USB")
                self.assertEqual(
                    execl.call_args.args[-3:], ("pymobiledevice3", "mounter", "auto-mount")
                )


if __name__ == "__main__":
    unittest.main()
