"""Regression tests for key mappings, navigation, confirmations and the 320×170 output."""

import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "device"))
sys.path.insert(0, str(ROOT / "simulator"))
from app import EMPTY, App
from applaunch import Input, Worker
from demo import Demo
from display import CENTERS, THEMES, Screen, pack, slide
from PIL import Image, ImageChops
from places import PLACES


def play(app, *keys):
    for key in keys:
        app.key(key)
    return app


class Navigation(unittest.TestCase):
    def test_keyboard(self):
        a = Demo()
        controls = Input(a)
        for code in (7, 15, 45, 28, 45, 28):
            self.assertFalse(controls.event(code, 1, 0))
        self.assertEqual(a.tab, 0)
        self.assertEqual(a.state["location"], tuple(PLACES[1][2:]))
        controls.event(46, 1, 0)
        self.assertEqual(a.tab, 1)
        controls.event(1, 1, 1)
        self.assertFalse(controls.event(1, 0, 1.4))
        self.assertEqual(a.tab, 0)
        controls.event(44, 1, 2)
        controls.event(1, 1, 3)
        self.assertFalse(controls.held(3.74))
        self.assertTrue(controls.held(3.75))
        self.assertTrue(controls.event(1, 0, 3.8))
        self.assertEqual(a.tab, 3)

    def test_cardputer_edit_keys(self):
        a = Demo()
        controls = Input(a)

        def tap(code):
            controls.event(code, 1, 0)
            controls.event(code, 0, 0)

        tap(46)  # C: next tab
        tap(5)  # 4: new point
        controls.event(42, 1, 0)
        tap(33)  # Shift+F
        controls.event(42, 0, 0)
        for code in [45, 44, 46, 57, 10, 14, 7, 28, 3, 28, 19, 2, 36, 4, 28, 5, 52, 9, 28]:
            tap(code)
        self.assertIsNone(a.editor)
        self.assertEqual(a.places[1], ["Fxzc 6", "Fxzc 6", -1.3, 4.8])
        self.assertFalse(a.state["connected"])
        tap(6)  # 5: edit
        self.assertEqual(a.editor.index, 1)
        tap(1)
        self.assertIsNone(a.editor)
        self.assertEqual(a.place, 1)
        tap(8)  # 7: open delete confirmation
        self.assertEqual(a.dialog, "delete")
        self.assertFalse(a.confirm)
        tap(46)  # C: select Delete
        tap(7)  # 6 is not confirmation here
        tap(57)  # Space is not confirmation here
        self.assertEqual(a.dialog, "delete")
        self.assertTrue(a.confirm)
        self.assertEqual(len(a.places), len(PLACES) + 1)
        tap(28)  # Enter
        self.assertIsNone(a.dialog)
        self.assertEqual(a.places, PLACES)
        self.assertEqual(a.place, 1)

    def test_shortcuts(self):
        a, b = Demo(), Demo()
        for digit, other in zip(
            "689663896",
            ("enter", "tab", "right", "enter", "enter", "left", "tab", "right", "enter"),
        ):
            a.key(digit)
            b.key(other)
            self.assertEqual(vars(a), vars(b))

    def test_home_stop_with_physical_five(self):
        a = App()
        a.result("set_location", dict(EMPTY, connected=True, location=tuple(PLACES[0][2:])))
        controls = Input(a)
        controls.event(6, 1, 0)  # Linux KEY_5
        controls.event(6, 0, 0)
        self.assertEqual(a.request, ("clear", ()))
        self.assertEqual(a.busy, "clear")
        self.assertIsNotNone(a.active)
        a.result("clear", dict(EMPTY, connected=True))
        self.assertEqual(a.note, "cleared")
        self.assertIsNone(a.active)
        self.assertTrue(a.state["connected"])
        self.assertEqual(a.places, PLACES)
        self.assertEqual(a.tab, 0)

    def test_home_stop_requires_active_simulation_and_idle_home(self):
        a = App()
        for connected in (False, True):
            a.state = dict(EMPTY, connected=connected)
            a.key("5")
            self.assertIsNone(a.request)
        a.state["location"] = (0.0, 0.0)
        play(a, "tab", "5")
        self.assertIsNone(a.request)
        a.key("esc")
        a.busy = "set_location"
        a.key("5")
        self.assertIsNone(a.request)

    def test_drawer_and_back(self):
        a = play(Demo(), "9", "tab", "down")
        self.assertEqual(a.tab, 2)
        self.assertIsNotNone(a.drawer)
        play(a, "esc")
        self.assertEqual(a.tab, 1)
        self.assertIsNone(a.drawer)
        play(a, "tab", "down", "enter", "enter")
        self.assertEqual(a.tab, 2)
        self.assertIsNone(a.request)
        a.key("esc")
        self.assertEqual(a.tab, 0)

    def test_language(self):
        config = Mock()
        config.with_name.return_value.read_text.side_effect = FileNotFoundError
        config.read_bytes.return_value = b"zh"
        a = play(App(config), "left", "up", "enter")
        self.assertTrue(a.en)
        config.write_bytes.assert_called_once_with(b"en")
        config.read_bytes.return_value = b"en"
        self.assertTrue(App(config).en)
        play(a, "6")
        self.assertFalse(a.en)

    def test_forget_is_guarded(self):
        a = play(Demo(), "6", "6", "6", "3", "down", "6")
        self.assertEqual(a.note, "clear_first")
        self.assertIsNone(a.dialog)
        play(a, "up", "6", "6")
        self.assertTrue(a.state["location"])
        play(a, "6", "right", "esc")
        self.assertTrue(a.state["location"])
        play(a, "6", "right", "6")
        self.assertEqual(a.note, "cleared")
        self.assertIsNone(a.state["location"])
        play(a, "down", "6", "6")
        self.assertTrue(a.state["connected"])
        play(a, "6", "down", "6")
        self.assertFalse(a.state["connected"])
        self.assertEqual(a.note, "forgot")

    def test_no_device(self):
        a = play(App(), "9", "6")
        self.assertIsNone(a.request)
        self.assertEqual(a.note, "connect_first")
        b = play(Demo(), "enter", "left", "down", "enter", "right")
        b.result("status", dict(EMPTY, error="no_device"))
        self.assertIsNone(b.dialog)
        b.key("enter")
        self.assertIsNone(b.request)

    def test_all_presets(self):
        for n, (_, _, lat, lon) in enumerate(PLACES):
            a = play(Demo(), "6", "6", *(["down"] * n), "6")
            self.assertEqual(a.state["location"], (lat, lon))
            self.assertEqual(a.tab, 0)

    def test_wait_for_iphone_and_detect_unplug(self):
        a = App()
        a.result("connect", dict(EMPTY, error="trust_pending"))
        a.result("status", dict(EMPTY, detected=True))
        self.assertEqual(a.note, "trust_pending")
        self.assertIsNone(a.request)
        a.result("status", dict(EMPTY, error="no_device"))
        self.assertEqual(a.note, "disconnected")
        self.assertIsNone(a.request)

    def test_background_status(self):
        a = App()
        phone = Mock()
        phone.status.return_value = EMPTY.copy()
        phone.connect.return_value = dict(EMPTY, connected=True)
        with ThreadPoolExecutor(max_workers=1) as pool:
            w = Worker(a, phone, pool)
            w.update(0)
            a.key("6")
            a.key("6")
            w.future.result(timeout=2)
            w.update(1)
            w.future.result(timeout=2)
            w.update(2)
            self.assertTrue(a.state["connected"])
            phone.connect.assert_called_once()
            self.assertEqual(a.busy, "")


class Display(unittest.TestCase):
    def test_stop_shortcut_only_while_simulating(self):
        def slot(app):
            x = CENTERS[2]
            return Screen(app).draw().crop((x - 27, 144, x + 28, 170))

        for en in (False, True):
            a = play(Demo(), "enter")
            a.en = en
            idle = slot(a)
            self.assertEqual(len(idle.getcolors()), 1)
            play(a, "enter", "enter")
            active = slot(a)
            for top, bottom in ((0, 13), (13, 26)):  # label and key number
                self.assertGreater(len(active.crop((0, top, 55, bottom)).getcolors()), 1)
            a.key("5")
            self.assertIsNone(ImageChops.difference(idle, slot(a)).getbbox())

    def test_delete_modal_centered_over_dimmed_original(self):
        for en in (False, True):
            a = play(App(), "right", "down", "down", "down")
            a.en = en
            original = Screen(a).draw()
            dimmed = original.point(lambda v: v * 0.4)
            for key in ("7", "right"):
                a.key(key)
                overlay = Screen(a).draw()
                # The exclusive bbox checks that every pixel outside the modal,
                # including the shortcut labels and rail, stays in place at 40%.
                changed = ImageChops.difference(overlay, dimmed).getbbox()
                self.assertEqual(changed, (24, 19, 296, 151))
            a.key("esc")
            self.assertIsNone(ImageChops.difference(Screen(a).draw(), original).getbbox())

    def test_rail_and_shortcuts(self):
        self.assertEqual(CENTERS[1:-1], (48, 104, 160, 216, 272))
        for lang in [True, False]:
            for tab in range(4):
                a = App()
                a.en = lang
                a.tab = tab
                image = Screen(a).draw()
                bg, key, _, _, _ = THEMES[tab]
                self.assertEqual(image.size, (320, 170))
                self.assertEqual(len(pack(image)), 108800)
                self.assertEqual(
                    image.getpixel((300, 5 + 41 * tab)),
                    Image.new("RGB", (1, 1), key).getpixel((0, 0)),
                )
                self.assertEqual(
                    image.getpixel((77, 150)), Image.new("RGB", (1, 1), bg).getpixel((0, 0))
                )
                if tab == 3:
                    self.assertEqual(
                        image.crop((300, 166, 320, 170)).getcolors(), [(80, image.getpixel((0, 0)))]
                    )
                a.key("tab")
                width = 0
                for _ in range(14):
                    width = slide(width, a)
                    self.assertLessEqual(width, 72)
                self.assertEqual(width, 72)
                self.assertEqual(
                    Screen(a).draw().getpixel((248, 5 + 41 * tab)),
                    image.getpixel((300, 5 + 41 * tab)),
                )
                a.key("tab")
                for _ in range(14):
                    width = slide(width, a)
                self.assertEqual(width, 0)

    def test_rgb565(self):
        self.assertEqual(
            pack(Image.frombytes("RGB", (3, 1), bytes([255, 0, 0, 0, 255, 0, 0, 0, 255]))),
            bytes([0, 248, 224, 7, 31, 0]),
        )


if __name__ == "__main__":
    unittest.main()
