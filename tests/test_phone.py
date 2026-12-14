"""Offline USB session tests. No physical device is opened."""

import asyncio
import os
import sys
import unittest
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "device"))
from phone import _USB, Phone, _Refused


class FakeUSB:
    def __init__(self):
        self.targets = [("private", 7)]
        self.phone = SimpleNamespace(
            product_type="iPhone17,3",
            display_name="iPhone 16",
            product_version="18.4",
            unpair=AsyncMock(),
            pair_record={"HostID": "private-host"},
        )
        self.calls = []
        self.service = SimpleNamespace(set=AsyncMock(), clear=AsyncMock())
        self.closed = 0

    async def devices(self):
        return list(self.targets)

    @asynccontextmanager
    async def client(self, target, pair=False):
        self.calls.append(("client", target, pair))
        yield self.phone

    async def simulation(self, stack, target):
        self.calls.append(("simulation", target))
        self.lost = asyncio.get_running_loop().create_future()
        stack.callback(self.done)
        return self.service, self.lost

    def done(self):
        self.closed += 1
        self.lost.cancel()


class PhoneTests(unittest.TestCase):
    def setUp(self):
        self.usb = FakeUSB()
        self.phone = Phone(self.usb)
        self.addCleanup(self.phone.close)

    def test_explicit_trust_only(self):
        self.assertFalse(self.phone.status()["connected"])
        self.assertEqual(self.phone.unpair()["error"], "disconnected")
        self.assertEqual(self.phone.clear()["error"], "disconnected")
        self.assertEqual(self.phone.set_location(1, 2)["error"], "disconnected")
        self.assertEqual(self.usb.calls, [])
        result = self.phone.connect()
        self.assertEqual(
            result,
            {"connected": True, "model": "iPhone 16", "ios": "18.4", "location": None, "error": ""},
        )
        self.assertEqual(self.usb.calls, [("client", ("private", 7), True)])

    def test_no_or_multiple(self):
        self.usb.targets = []
        self.assertEqual(self.phone.connect()["error"], "no_device")
        self.usb.targets = [("a", 1), ("b", 2)]
        self.assertEqual(self.phone.connect()["error"], "multiple")
        self.assertFalse(self.usb.calls)

    def test_lifetime_clear_unpair(self):
        self.phone.connect()
        self.phone.set_location(1.5, -3.25)
        self.assertEqual(self.phone.status()["location"], (1.5, -3.25))
        self.assertEqual(self.usb.closed, 0)
        self.phone.set_location(-2, 0)
        self.assertEqual(self.usb.calls.count(("simulation", ("private", 7))), 1)
        self.usb.service.set.assert_awaited_with(-2.0, 0.0)
        self.assertEqual(self.phone.unpair()["error"], "clear_first")
        self.usb.phone.unpair.assert_not_awaited()
        result = self.phone.clear()
        self.assertIsNone(result["location"])
        self.assertTrue(result["connected"])
        self.assertEqual(self.usb.closed, 1)
        self.usb.service.clear.assert_awaited_once()
        self.assertFalse(self.phone.unpair()["connected"])
        self.assertEqual(self.usb.calls[-1], ("client", ("private", 7), False))
        self.usb.phone.unpair.assert_awaited_once_with()
        self.assertFalse(self.phone.status()["connected"])

    def test_detach_swap_and_same_phone_replug(self):
        for target in [("other", 7), ("private", 8)]:
            self.usb.targets = [("private", 7)]
            self.phone.connect()
            self.usb.targets = [target]
            self.assertEqual(self.phone.unpair()["error"], "changed")
            self.usb.phone.unpair.assert_not_awaited()
        self.phone.connect()
        self.phone.set_location(3, 4)
        self.usb.targets = []
        result = self.phone.status()
        self.assertEqual(result["error"], "no_device")
        self.assertFalse(result["connected"])
        self.assertIsNone(result["location"])
        self.assertEqual(self.usb.closed, 1)

    def test_lost_dvt(self):
        self.phone.connect()
        self.phone.set_location(1, 2)
        self.phone._loop.call_soon_threadsafe(self.usb.lost.set_result, None)
        self.assertEqual(self.phone.status()["error"], "disconnected")
        self.assertEqual(self.usb.closed, 1)

    def test_rejected_coordinates_preserve_session(self):
        self.phone.connect()
        self.phone.set_location(0, 0)
        for args in [(float("nan"), 1), ("1", 2), (91, 0), (0, 181), (None, 1)]:
            result = self.phone.set_location(*args)
            self.assertEqual(result["error"], "invalid")
            self.assertEqual(result["location"], (0, 0))
        self.usb.service.set.assert_awaited_once()

    def test_unsupported_and_unknown_model(self):
        self.usb.phone.product_version = "17.3.1"
        self.assertEqual(self.phone.connect()["error"], "unsupported")
        self.usb.phone.product_version = "17.4"
        self.usb.phone.display_name = None
        self.assertEqual(self.phone.connect()["model"], "iPhone17,3")

    def test_failed_set_does_not_claim_success_or_leak_ids(self):
        self.phone.connect()
        self.usb.service.set.side_effect = RuntimeError("private")
        result = self.phone.set_location(-1, 2)
        self.assertEqual(result["error"], "failed")
        self.assertIsNone(result["location"])
        self.assertNotIn("private", str(result))
        self.assertEqual(self.usb.closed, 1)

    def test_timeout(self):
        async def block():
            await asyncio.sleep(20)

        self.phone.LIMIT = {**self.phone.LIMIT, "status": 0.01}
        self.usb.devices = block
        self.assertEqual(self.phone.status()["error"], "timeout")

    def test_quit_releases_active_session_only(self):
        self.phone.connect()
        self.phone.set_location(0, 0)
        self.assertEqual(self.phone.close()["error"], "")
        self.phone.close()
        self.usb.service.clear.assert_awaited_once()
        self.assertFalse(self.phone._thread.is_alive())
        self.assertEqual(self.usb.closed, 1)

    def test_real_adapter_forces_usb(self):
        usb = SimpleNamespace(
            is_usb=True, serial="local", devid=3, matches_udid=lambda s: s == "local"
        )
        wifi = SimpleNamespace(is_usb=False, serial="wifi", devid=4)
        service = SimpleNamespace(mux_device=usb)
        phone = SimpleNamespace(service=service, paired=True, udid="local")

        @asynccontextmanager
        async def create():
            yield phone

        async def inspect():
            adapter = _USB()
            self.assertEqual(await adapter.devices(), [("local", 3)])
            async with adapter.client(("local", 3)) as checked:
                self.assertIs(checked, phone)
            with self.assertRaisesRegex(_Refused, "changed"):
                async with adapter.client(("local", 99)):
                    self.fail("Reattached phone accepted")
            phone.paired = False
            phone.pair = AsyncMock()
            phone.product_type = "iPad14,2"
            with self.assertRaisesRegex(_Refused, "unsupported"):
                async with adapter.client(("local", 3), pair=True):
                    self.fail("Unsupported device accepted")
            phone.pair.assert_not_awaited()
            phone.product_type = "iPhone17,2"
            phone.product_version = "18.4"
            phone.validate_pairing = AsyncMock(return_value=False)
            with self.assertRaisesRegex(_Refused, "trust"):
                async with adapter.client(("local", 3), pair=True):
                    self.fail("Invalid pairing accepted")
            phone.pair.assert_awaited_once_with(timeout=0)

        listing = SimpleNamespace(list_devices=AsyncMock(return_value=[wifi, usb]))
        lockdown = SimpleNamespace(create_using_usbmux=AsyncMock(side_effect=lambda **kw: create()))
        with (
            patch.dict(
                sys.modules,
                {"pymobiledevice3.usbmux": listing, "pymobiledevice3.lockdown": lockdown},
            ),
            patch.dict(os.environ),
        ):
            os.environ.pop("USBMUXD_SOCKET_ADDRESS", None)
            asyncio.run(inspect())
        lockdown.create_using_usbmux.assert_awaited_with(
            serial="local", connection_type="USB", autopair=False
        )

    def test_wait_for_passcode_without_another_pair_request(self):
        class PairingDialogResponsePendingError(Exception):
            pass

        device = self.usb.phone
        mux = SimpleNamespace(is_usb=True, devid=7, matches_udid=lambda s: s == "private")
        device.service = SimpleNamespace(mux_device=mux)
        device.paired = False
        device.udid = "private"
        device.pair = AsyncMock(side_effect=PairingDialogResponsePendingError)
        device.validate_pairing = AsyncMock()

        @asynccontextmanager
        async def create(**kwargs):
            self.assertFalse(kwargs["autopair"])
            yield device

        lockdown = SimpleNamespace(create_using_usbmux=AsyncMock(side_effect=create))
        adapter = _USB()
        adapter.devices = self.usb.devices
        session = Phone(adapter)
        self.addCleanup(session.close)
        with patch.dict(sys.modules, {"pymobiledevice3.lockdown": lockdown}):
            self.assertEqual(session.connect()["error"], "trust_pending")
            for _ in range(3):
                self.assertFalse(session.status()["connected"])
            self.assertEqual(lockdown.create_using_usbmux.await_count, 1)
            device.validate_pairing.assert_not_awaited()
            # usbmuxd completed pairing while the user was entering the passcode.
            device.paired = True
            self.assertTrue(session.connect()["connected"])
            device.pair.assert_awaited_once_with(timeout=0)

    def test_real_adapter_tunnel_lifecycle(self):
        closed = []
        fake = self.usb
        fake.phone.service = SimpleNamespace(
            mux_device=SimpleNamespace(matches_udid=lambda s: s == "local")
        )
        fake.phone.get_developer_mode_status = AsyncMock(return_value=True)
        live = _USB()
        live.devices = fake.devices
        live.client = fake.client
        provider = SimpleNamespace(create=AsyncMock(return_value="channel"))
        rsd = SimpleNamespace(udid="local")

        @asynccontextmanager
        async def tunnel(provider_factory):
            self.assertEqual(await provider_factory(), "channel")
            yield rsd
            closed.append("tunnel")

        @asynccontextmanager
        async def dvt(remote):
            self.assertIs(remote, rsd)
            yield SimpleNamespace(dtx=SimpleNamespace(wait_disconnected=asyncio.Event().wait))
            closed.append("provider")

        @asynccontextmanager
        async def simulation(transport):
            yield fake.service
            closed.append("simulation")

        modules = {
            "pymobiledevice3.remote.tunnel_service": SimpleNamespace(
                CoreDeviceTunnelProxy=provider
            ),
            "pymobiledevice3.remote.userspace_tunnel": SimpleNamespace(
                UserspaceRsdTunnel=tunnel, TunnelProvider=lambda channel: channel
            ),
            "pymobiledevice3.services.dvt.instruments.dvt_provider": SimpleNamespace(
                DvtProvider=dvt
            ),
            "pymobiledevice3.services.dvt.instruments.location_simulation": SimpleNamespace(
                LocationSimulation=simulation
            ),
        }
        with patch.dict(sys.modules, modules):
            phone = Phone(live)
            try:
                self.assertTrue(phone.connect()["connected"])
                self.assertEqual(phone.set_location(3, 6)["location"], (3, 6))
                self.assertFalse(closed)
                self.assertEqual(phone.clear()["error"], "")
                self.assertEqual(closed, ["simulation", "provider", "tunnel"])
                fake.phone.get_developer_mode_status.return_value = False
                self.assertEqual(phone.set_location(0, 0)["error"], "developer")
                provider.create.assert_awaited_once_with(fake.phone)
            finally:
                phone.close()


if __name__ == "__main__":
    unittest.main()
