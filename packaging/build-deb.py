#!/usr/bin/env python3
"""Build the APPLaunch package with just Python, also on macOS."""

import argparse
import gzip
import io
import json
import os
import tarfile
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
ROOT = PACKAGE.parent
DEVICE = ROOT / "device"


def deb_tar(entries, timestamp):
    """Return a gzip-compressed ustar with root-owned, reproducible entries."""
    output = io.BytesIO()
    directories = {"."}

    with (
        gzip.GzipFile(fileobj=output, mode="wb", mtime=timestamp) as compressed,
        tarfile.open(fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT) as archive,
    ):
        for path, contents, mode in entries:
            parts = path.split("/")
            for index in range(1, len(parts)):
                directory = "/".join(parts[:index])
                if directory not in directories:
                    info = tarfile.TarInfo(f"./{directory}/")
                    info.type = tarfile.DIRTYPE
                    info.mode = 0o755
                    info.mtime = timestamp
                    archive.addfile(info)
                    directories.add(directory)
            info = tarfile.TarInfo(f"./{path}")
            info.mode = mode
            info.mtime = timestamp
            info.size = len(contents)
            archive.addfile(info, io.BytesIO(contents))
    return output.getvalue()


def add_member(output, name, contents, timestamp):
    header = f"{name:<16}{timestamp:<12}{0:<6}{0:<6}{0o100644:<8o}{len(contents):<10}`\n"
    output.write(header.encode("ascii"))
    output.write(contents)
    if len(contents) % 2:
        output.write(b"\n")


def payload():
    """Install a flat app directory and keep launch metadata separate."""
    for required in ("applaunch.py", "display.py", "phone.py", "icon.png"):
        if not (DEVICE / required).is_file():
            raise FileNotFoundError(DEVICE / required)
    for source in sorted(DEVICE.iterdir()):
        if source.suffix in {".py", ".png", ".ttf", ".json", ".txt", ".md"}:
            if source.is_symlink() or source.name.startswith(".") or source.name == "mount.py":
                raise ValueError(f"Unexpected asset: {source.name}")
            yield f"usr/lib/locationzero/{source.name}", source.read_bytes(), 0o644

    yield "usr/lib/locationzero/mount.py", (PACKAGE / "mount.py").read_bytes(), 0o644
    yield "usr/bin/locationzero", (PACKAGE / "locationzero").read_bytes(), 0o755
    service = "locationzero-setup.service"
    yield f"usr/lib/systemd/user/{service}", (PACKAGE / service).read_bytes(), 0o644
    menu = "usr/share/APPLaunch"
    desktop = (PACKAGE / "locationzero.desktop").read_bytes()
    yield f"{menu}/applications/locationzero.desktop", desktop, 0o644
    yield f"{menu}/share/images/locationzero.png", (DEVICE / "icon.png").read_bytes(), 0o644
    doc = "usr/share/doc/locationzero"
    yield f"{doc}/copyright", (ROOT / "LICENSE").read_bytes(), 0o644
    for file in ("install.md", "usb.md"):
        yield f"{doc}/{file}", (ROOT / "docs" / file).read_bytes(), 0o644


def build():
    manifest = json.loads((ROOT / "app-builder.json").read_text())
    package = manifest["package_name"]
    version = manifest["version"]
    timestamp = int(os.environ.get("SOURCE_DATE_EPOCH", "0"))
    files = list(payload())
    size = sum((len(data) + 1023) // 1024 for _, data, _ in files)
    control = f"""Package: {package}
Version: {version}
Architecture: arm64
Maintainer: Radium Wang <249038647+radium-wang@users.noreply.github.com>
Section: utils
Priority: optional
Installed-Size: {size}
Depends: python3 (>= 3.13), python3-venv, python3-pil, usbmuxd, ca-certificates, util-linux, systemd
Description: {manifest["description"]}
 Choose a preset or clear a simulated location from the APPLaunch screen.
 On first launch the app downloads its iPhone backend for the current user.
""".encode()
    out = io.BytesIO()
    out.write(b"!<arch>\n")
    add_member(out, "debian-binary", b"2.0\n", timestamp)
    add_member(out, "control.tar.gz", deb_tar([("control", control, 0o644)], timestamp), timestamp)
    add_member(out, "data.tar.gz", deb_tar(files, timestamp), timestamp)
    return f"{package}_{version}_arm64.deb", out.getvalue()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "dist")
    args = parser.parse_args()
    name, data = build()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    path = args.output_dir / name
    path.write_bytes(data)
    print(path)
