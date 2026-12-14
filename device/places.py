"""Local presets and edit buffer. Coordinates are always latitude, longitude."""

import json
import math
import os
import re
import tempfile
from pathlib import Path

PLACES = json.loads(Path(__file__).with_name("places.json").read_text(encoding="utf-8"))
FIELDS = (("名称", "Name"), ("序号", "Position"), ("纬度", "Latitude"), ("经度", "Longitude"))
MAX_NAME = 24


def load_points(path):
    if path is None:
        return list(PLACES)
    try:
        points = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return list(PLACES)
    if not isinstance(points, list):
        raise TypeError("Bad preset list")
    for p in points:
        if (
            not isinstance(p, list)
            or len(p) != 4
            or not all(
                isinstance(v, str) and v.isprintable() and v.strip() and len(v) <= MAX_NAME
                for v in p[:2]
            )
            or not all(type(v) in (int, float) and -m <= v <= m for v, m in zip(p[2:], (90, 180)))
        ):
            raise ValueError("Bad preset")
    return points


def save_points(path, points):
    if path is None:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(points, ensure_ascii=False, allow_nan=False, indent=2)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=".places-", delete=False
    ) as f:
        f.write(data + "\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(f.name, path)


def coordinate(value):
    return f"{value:.8f}".rstrip("0").rstrip(".")


class Editor:
    """Select an existing field on entry. Typing replaces it, arrows place a caret."""

    def __init__(self, points, index, en):
        self.index = index
        self.last = len(points) + (index is None)
        self.original = points[index] if index is not None else None
        if self.original:
            self.values = [self.original[en], str(index + 1), *map(coordinate, self.original[2:])]
        else:
            self.values = ["", str(self.last), "", ""]
        self.name = self.values[0]
        self.focus(0)

    def focus(self, field):
        self.field = field % 4
        self.cursor = len(self.values[self.field])
        self.selected = self.cursor > 0
        self.error = None

    def key(self, key):
        """True requests validation and save, without sending a location to USB."""
        i = self.field
        text = self.values[i]
        if i > 0 and key in ("f", "x", "z", "c"):
            key = {"f": "up", "x": "down", "z": "left", "c": "right"}[key]
        if key in ("up", "down", "tab", "enter"):
            if key == "enter" and i == 3:
                return True
            self.focus(i + (-1 if key == "up" else 1))
        elif key in ("left", "right"):
            if self.selected:
                self.cursor = 0 if key == "left" else len(text)
            else:
                self.cursor = max(0, min(len(text), self.cursor + (-1 if key == "left" else 1)))
            self.selected = False
        elif key == "backspace":
            if self.selected:
                self.values[i], self.cursor = "", 0
            elif self.cursor:
                self.values[i] = text[: self.cursor - 1] + text[self.cursor :]
                self.cursor -= 1
            self.selected = False
            self.error = None
        elif len(key) == 1:
            if i >= 2:
                key = {"j": ".", "h": ".", "r": "-", ",": "."}.get(key.lower(), key)
            if i == 0 and not (key.isascii() and key.isprintable()):
                return False
            if i > 0 and key not in ("0123456789" if i == 1 else "-.0123456789"):
                return False
            pos = 0 if self.selected else self.cursor
            candidate = key if self.selected else text[:pos] + key + text[pos:]
            if len(candidate) > (MAX_NAME, 6, 13, 13)[i]:
                self.error = ("输入过长", "Input too long")
                return False
            if i >= 2 and not re.fullmatch(r"-?[0-9]*(?:\.[0-9]*)?", candidate):
                self.error = ("请检查坐标格式", "Check coordinate format")
                return False
            self.values[i], self.cursor = candidate, pos + 1
            self.selected = False
            self.error = None
        return False

    def validated(self):
        name, position, *coords = self.values
        name = name.strip()
        if not name:
            self.focus(0)
            self.error = ("请输入名称", "Enter a name")
            return None
        if not position.isdigit() or not 1 <= int(position) <= self.last:
            self.focus(1)
            self.error = (f"序号范围 1 - {self.last}", f"Position must be 1 - {self.last}")
            return None
        numbers = []
        for i, (s, limit) in enumerate(zip(coords, (90, 180)), 2):
            try:
                v = float(s)
            except ValueError:
                v = math.nan
            if not -limit <= v <= limit:
                self.focus(i)
                self.error = (
                    f"{FIELDS[i][0]}范围 -{limit} 到 {limit}",
                    f"{FIELDS[i][1]} must be -{limit} to {limit}",
                )
                return None
            if len(s.partition(".")[2]) > 8:
                self.focus(i)
                self.error = ("最多输入八位小数", "Use at most 8 decimal places")
                return None
            numbers.append(v)
        names = self.original[:2] if self.original and name == self.name else [name, name]
        return int(position) - 1, [*names, *numbers]
