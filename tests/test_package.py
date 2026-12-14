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
        for dep in ["python3-pil", "python3-venv", "usbmuxd"]:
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
        for key in installed:
            self.assertTrue(
                key.startswith((app, menu, "usr/share/doc/locationzero/"))
                or key == "usr/bin/locationzero",
                key,
            )
        desktop = installed[menu + "applications/locationzero.desktop"][0].decode().splitlines()
        self.assertIn("Exec=/usr/bin/locationzero", desktop)
        self.assertIn("Name=" + manifest["app_name"], desktop)
        self.assertIn("Icon=share/images/locationzero.png", desktop)
        icon = installed[menu + "share/images/locationzero.png"][0]
        self.assertEqual(icon, (ROOT / manifest["store"]["icon"]).read_bytes())
        self.assertEqual(struct.unpack_from(">II", icon, 16), (256, 256))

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
