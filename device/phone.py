"""Location Zero USB session. Only connect() can request a new iPhone trust pairing."""

import asyncio
import math
import os
import threading
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from typing import ClassVar


class _Refused(Exception):
    """A short, translatable failure, with no device identifiers or coordinates."""


def _code(exc):
    if isinstance(exc, _Refused):
        return str(exc)
    if isinstance(exc, TimeoutError):
        return "timeout"
    if isinstance(exc, ImportError):
        return "dependency"
    # Keep discovery and the simulator importable without the optional USB stack.
    for cls in type(exc).__mro__:
        if cls.__name__ == "PairingDialogResponsePendingError":
            return "trust_pending"
        if cls.__name__ in {
            "PairingError",
            "NotTrustedError",
            "FatalPairingError",
            "NotPairedError",
            "PasscodeRequiredError",
            "PasswordRequiredError",
        }:
            return "trust"
        if cls.__name__ in {
            "InvalidServiceError",
            "StartServiceError",
            "DeveloperModeError",
            "DeveloperModeIsNotEnabledError",
            "DeveloperDiskImageNotFoundError",
        }:
            return "developer"
        if cls.__name__ in {
            "DeviceNotFoundError",
            "NoDeviceConnectedError",
            "NotConnectedError",
            "ConnectionTerminatedError",
            "ConnectionError",
            "BadDevError",
        }:
            return "disconnected"
        if cls.__name__ == "ConnectionFailedToUsbmuxdError":
            # On Linux udev starts usbmuxd when the first device arrives.
            return "no_device"
    return "failed"


def _check_iphone(phone):
    if not (phone.product_type or "").startswith("iPhone"):
        raise _Refused("unsupported")
    try:
        version = tuple(map(int, phone.product_version.split(".")[:2]))
    except (AttributeError, ValueError):
        raise _Refused("unsupported") from None
    if version < (17, 4):
        raise _Refused("unsupported")


class _USB:
    """pymobiledevice3 11.77.0. Never browse Bonjour or select a network phone."""

    async def devices(self):
        from pymobiledevice3.usbmux import list_devices

        if "USBMUXD_SOCKET_ADDRESS" in os.environ:
            raise _Refused("dependency")  # only the system's local daemon
        try:
            return [(d.serial, d.devid) for d in await list_devices() if d.is_usb]
        except (FileNotFoundError, ConnectionRefusedError):
            # usbmuxd can be udev-activated only while a device is present.
            raise _Refused("no_device") from None

    @asynccontextmanager
    async def client(self, target, pair=False):
        from pymobiledevice3.lockdown import create_using_usbmux

        serial, devid = target
        async with await create_using_usbmux(
            serial=serial, connection_type="USB", autopair=False
        ) as phone:
            mux = phone.service.mux_device
            if not mux or not mux.is_usb or mux.devid != devid or not mux.matches_udid(serial):
                raise _Refused("changed")
            if pair and not phone.paired:
                # Check the product before presenting a trust dialog on a USB device.
                _check_iphone(phone)
                # A repeated Pair can dismiss the iPhone's passcode sheet. Send
                # once, then let the user finish on the phone. The next explicit
                # Connect checks for an existing pairing before requesting one.
                await phone.pair(timeout=0)
                if not await phone.validate_pairing():
                    raise _Refused("trust")
            if not phone.paired:
                raise _Refused("trust")
            if not phone.udid or not mux.matches_udid(phone.udid):
                raise _Refused("changed")
            yield phone

    async def simulation(self, stack, target):
        from pymobiledevice3.remote.tunnel_service import CoreDeviceTunnelProxy
        from pymobiledevice3.remote.userspace_tunnel import (
            TunnelProvider,
            UserspaceRsdTunnel,
        )
        from pymobiledevice3.services.dvt.instruments.dvt_provider import DvtProvider
        from pymobiledevice3.services.dvt.instruments.location_simulation import (
            LocationSimulation,
        )

        phone = await stack.enter_async_context(self.client(target))
        if not await phone.get_developer_mode_status():
            raise _Refused("developer")

        async def provider():
            # The client is already bound to the checked USB connection above.
            return TunnelProvider(await CoreDeviceTunnelProxy.create(phone))

        rsd = await stack.enter_async_context(UserspaceRsdTunnel(provider_factory=provider))
        if not rsd.udid or not phone.service.mux_device.matches_udid(rsd.udid):
            raise _Refused("changed")
        dvt = await stack.enter_async_context(DvtProvider(rsd))
        service = await stack.enter_async_context(LocationSimulation(dvt))
        lost = asyncio.create_task(dvt.dtx.wait_disconnected())
        stack.callback(lost.cancel)
        return service, lost


class Phone:
    """Synchronous, serialized facade. The DVT event loop runs even between key presses.

    Call unpair() ONLY after confirmation in the UI. Always close() on exit.
    location is the last acknowledged simulation in this live session, never a GPS reading.
    """

    LIMIT: ClassVar[dict[str, int]] = {
        "status": 4,
        "connect": 35,
        "set": 32,
        "clear": 32,
        "unpair": 12,
        "close": 6,
    }

    def __init__(self, usb=None):
        self._usb = usb or _USB()
        self._target = self._service = self._lost = self._location = None
        self._model = self._ios = ""
        self._stack = AsyncExitStack()
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._run, name="location-usb", daemon=True)
        self._thread.start()
        self._lock = threading.Lock()
        self._closed = False

    def _run(self):
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_forever()
            pending = asyncio.all_tasks(self._loop)
            for task in pending:
                task.cancel()
            if pending:
                self._loop.run_until_complete(asyncio.wait(pending, timeout=1))
            self._loop.run_until_complete(self._loop.shutdown_asyncgens())
        finally:
            self._loop.close()

    def _snapshot(self, error=""):
        return {
            "connected": self._target is not None,
            "model": self._model,
            "ios": self._ios,
            "location": self._location,
            "error": error,
        }

    async def _release(self, forget=True):
        if forget:
            self._target = None
            self._model = self._ios = ""
        self._service = self._lost = self._location = None
        stack, self._stack = self._stack, AsyncExitStack()
        async with asyncio.timeout(4):
            await stack.aclose()

    async def _apply(self, action, args):
        if action == "close":
            # Reuse the existing channel only. Never reopen one for a different phone.
            if self._location is not None:
                await self._service.clear()
            await self._release()
            return
        if action == "set":
            lat, lon = args
            if not all(type(n) in (int, float) and math.isfinite(n) for n in args) or not (
                -90 <= lat <= 90 and -180 <= lon <= 180
            ):
                raise _Refused("invalid")
        devices = await self._usb.devices()
        if not devices:
            raise _Refused("no_device")
        if len(devices) != 1:
            raise _Refused("multiple")
        target = devices[0]
        if self._target is not None and target != self._target:
            raise _Refused("changed")
        if self._lost is not None and self._lost.done():
            raise _Refused("disconnected")
        if action == "status":
            return
        if action == "connect":
            async with self._usb.client(target, pair=True) as phone:
                _check_iphone(phone)
                self._target = target
                self._model = phone.display_name or phone.product_type
                self._ios = phone.product_version
            return
        if self._target is None:
            raise _Refused("disconnected")
        if action == "unpair":
            if self._location is not None:
                raise _Refused("clear_first")
            async with self._usb.client(target) as phone:
                if not (phone.pair_record or {}).get("HostID"):
                    raise _Refused("trust")
                await phone.unpair()
            await self._release()
            return
        if self._service is None:
            self._service, self._lost = await self._usb.simulation(self._stack, target)
        if action == "set":
            await self._service.set(float(lat), float(lon))
            self._location = (lat, lon)
        elif action == "clear":
            await self._service.clear()
            await self._release(forget=False)

    async def _execute(self, action, args):
        try:
            async with asyncio.timeout(self.LIMIT[action]):
                await self._apply(action, args)
            return self._snapshot()
        except (Exception, asyncio.CancelledError) as exc:  # noqa: BLE001 - normalize errors at the USB boundary
            error = _code(exc)
            if error not in {"invalid", "clear_first"}:
                # An uncertain result must never be shown as a live simulation.
                with suppress(Exception):
                    await self._release(forget=error != "developer")
            return self._snapshot(error)

    def _call(self, action, *args):
        with self._lock:
            if self._closed:
                return self._snapshot("" if action == "close" else "disconnected")
            future = asyncio.run_coroutine_threadsafe(self._execute(action, args), self._loop)
            try:
                return future.result(timeout=self.LIMIT[action] + 5)
            except TimeoutError:
                future.cancel()
                # A blocked third-party library cannot accept subsequent operations safely.
                self._closed = True
                return {
                    "connected": False,
                    "model": "",
                    "ios": "",
                    "location": None,
                    "error": "timeout",
                }
            finally:
                if action == "close" or self._closed:
                    self._closed = True
                    self._loop.call_soon_threadsafe(self._loop.stop)
                    self._thread.join(timeout=2)

    def status(self):
        return self._call("status")

    def connect(self):
        return self._call("connect")

    def set_location(self, lat, lon):
        return self._call("set", lat, lon)

    def clear(self):
        return self._call("clear")

    def unpair(self):
        return self._call("unpair")

    def close(self):
        return self._call("close")
