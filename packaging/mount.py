"""Prepare one locally attached phone, never a configured remote host."""

import asyncio
import os
import sys


async def target():
    from pymobiledevice3.usbmux import list_devices

    try:
        devices = await asyncio.wait_for(list_devices(), 6)
    except OSError:
        raise SystemExit("Check the local usbmuxd service and USB Host switch.") from None
    local = [item for item in devices if item.is_usb]
    if len(local) != 1 or not local[0].serial:
        raise SystemExit("Connect exactly one unlocked iPhone by USB.")
    return local[0].serial


def main():
    for key in list(os.environ):
        if key.startswith("PYMOBILEDEVICE3_") or key == "USBMUXD_SOCKET_ADDRESS":
            del os.environ[key]
    os.environ["PYMOBILEDEVICE3_UDID"] = asyncio.run(target())
    os.execl(sys.executable, sys.executable, "-I", "-m", "pymobiledevice3", "mounter", "auto-mount")


if __name__ == "__main__":
    main()
