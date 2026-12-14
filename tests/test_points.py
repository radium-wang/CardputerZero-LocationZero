"""Point editing, numbering, language and persistence without a real phone."""

import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "device"))
sys.path.insert(0, str(ROOT / "simulator"))
from app import App
from demo import Demo
from display import Screen, pack
from places import PLACES, coordinate, load_points


def press(a, *keys):
    for key in keys:
        a.key(key)
    return a


def fill(a, name="Lab 4", number="2", lat="31.240012", lon="-121.33334"):
    return press(a, *name, "enter", *number, "enter", *lat, "enter", *lon, "enter")


class Presets(unittest.TestCase):
    def test_new_row_and_hotkey(self):
        for keys in (("up", "enter"), ("4",)):
            a = press(App(), "right", *keys)
            self.assertIsNone(a.editor.index)
            self.assertEqual(a.editor.values, ["", "7", "", ""])
            fill(a)
            self.assertIsNone(a.editor)
            self.assertEqual(a.place, 1)
            self.assertEqual(a.places[1], ["Lab 4", "Lab 4", 31.240012, -121.33334])
            self.assertEqual(a.places[2:], PLACES[1:])
            self.assertEqual(a.tab, 1)
            self.assertIsNone(a.request)
            press(a, "enter")
            self.assertEqual(a.note, "connect_first")

    def test_edit_move_and_cancel(self):
        a = press(Demo(), "9", "down", "5")
        old = a.places.copy()
        press(a, *"Hello", "enter", "1", "esc")
        self.assertEqual(a.places, old)
        self.assertEqual(a.place, 1)
        press(a, "5", "enter", "1", "enter", "enter", "enter")
        self.assertEqual(a.places[:2], old[1::-1])
        self.assertEqual(a.place, 0)
        self.assertEqual(len(a.places), 6)
        self.assertEqual(a.places[0][:2], PLACES[1][:2])
        fill(press(a, "5"), "Home", "6", "-2.25001", "0")
        self.assertEqual(a.places[-1], ["Home", "Home", -2.25001, 0])
        self.assertEqual(a.place, 5)

    def test_edit_active_point_never_moves_phone(self):
        a = press(Demo(), "enter", "enter", "enter", "right", "5")
        original = a.active
        fill(a)
        self.assertEqual(a.state["location"], tuple(original[2:]))
        self.assertIs(a.active, original)
        self.assertEqual(a.tab, 1)
        a.key("6")
        self.assertEqual(a.state["location"], (31.240012, -121.33334))
        self.assertIs(a.active, a.places[1])
        press(a, "9", "5", *"Test", "enter", "1", "enter", "enter", "enter")
        self.assertEqual(a.active[0], "Test")
        self.assertIs(a.active, a.places[0])

    def test_bounds(self):
        for index, s in [
            (0, " "),
            (1, "0"),
            (1, "8"),
            (2, "91"),
            (2, "-90.001"),
            (2, "1.123456789"),
            (3, "181"),
            (3, "-181"),
            (3, "-"),
            (3, "."),
        ]:
            a = press(Demo(), "right", "4")
            values = ["Home", "1", "0", "0"]
            values[index] = s
            fill(a, *values)
            self.assertEqual(a.editor.field, index)
            self.assertTrue(a.editor.error)
            self.assertEqual(a.places, PLACES)
        a = fill(press(Demo(), "right", "4"), "Lab", "", "-90", "180")
        self.assertEqual(a.place, 6)
        self.assertEqual(a.places[6][2:], [-90, 180])

    def test_numeric_input_and_navigation(self):
        a = press(App(), "right", "4", *"wx3zc968", "left", "backspace", "right", "7")
        self.assertEqual(a.editor.values[0], "wx3zc987")
        press(a, "tab", "1", "tab", *"r5j25", "tab", *"13j72", "enter")
        self.assertEqual(a.places[0][2:], [-5.25, 13.72])
        self.assertIsNone(a.drawer)
        press(a, "7")
        self.assertEqual(a.place, 0)
        self.assertEqual(coordinate(0.00000001), "0.00000001")

    def test_edited_list_survives_restart(self):
        config = ROOT / "language"
        with (
            patch("pathlib.Path.read_text", side_effect=FileNotFoundError),
            patch("app.save_points") as save,
        ):
            a = fill(press(App(config), "right", "4"))
        path, points = save.call_args.args
        self.assertEqual(path, config.with_name("places.json"))
        with patch("pathlib.Path.read_text", return_value=json.dumps(points)):
            self.assertEqual(App(config).places, a.places)

    def test_error_preserves_original_and_edit_buffer(self):
        a = press(App(), "right", "5")
        with patch("app.save_points", side_effect=OSError):
            fill(a)
        self.assertTrue(a.editor.error)
        self.assertEqual(a.places, PLACES)
        self.assertEqual(a.editor.values[0], "Lab 4")
        a.key("enter")
        self.assertIsNone(a.editor)
        with patch("pathlib.Path.read_text", return_value='[["broken"]]'):
            b = press(App(ROOT / "language"), "right", "4")
            self.assertTrue(b.read_only)
            self.assertIsNone(b.editor)
            self.assertEqual(b.note, "read_only")

    def test_languages_and_render(self):
        for en in (False, True):
            a = App()
            a.en = en
            press(a, "right", "5")
            for key in ("tab", "enter", "tab", "tab"):
                self.assertEqual(len(pack(Screen(a).draw())), 108800)
                a.key(key)
            self.assertEqual(a.editor.values[0], PLACES[0][en])
        self.assertEqual(load_points(None), PLACES)


if __name__ == "__main__":
    unittest.main()
