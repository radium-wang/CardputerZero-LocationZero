"""Use the device controller and renderer with an in-memory phone. No USB access."""

import os
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "device"))
from app import EMPTY, App
from display import Screen, pack, slide
from PIL import Image


class Demo(App):
    def key(self, key):
        super().key(key)
        if not self.request:
            return
        (method, args), self.request = self.request, None
        if method == "connect":
            state = dict(EMPTY, connected=True, model="iPhone 16 Pro", ios="18.5")
        elif method == "unpair":
            state = EMPTY.copy()
        else:
            state = dict(self.state, location=args if method == "set_location" else None)
        self.result(method, state)


def gallery(en):
    a = Demo()
    a.en = en
    out = Image.new("RGB", (652, 352), "#111519")
    for key in ("enter", "enter", "enter"):
        a.key(key)
    for i in range(4):
        out.paste(Screen(a).draw(), ((i % 2) * 332, (i // 2) * 182))
        a.key("9")
    out.resize((1304, 704), Image.Resampling.NEAREST).save(
        ROOT / "docs" / ("en.png" if en else "zh.png")
    )


def editor_gallery():
    a = Demo()
    a.key("right")
    out = Image.new("RGB", (652, 352), "#111519")
    steps = [
        (),
        ("4", *"Pier 7", "enter", "2", "enter", *"31.23315", "enter", *"121.49103"),
        ("enter",),
        ("5", "enter", "enter"),
    ]
    for i, keys in enumerate(steps):
        for key in keys:
            a.key(key)
        out.paste(Screen(a).draw(), ((i % 2) * 332, (i // 2) * 182))
    out.resize((1304, 704), Image.Resampling.NEAREST).save(ROOT / "docs" / "editor.png")


def delete_gallery():
    a = Demo()
    out = Image.new("RGB", (652, 170), "#111519")
    for key in ("right", "down"):
        a.key(key)
    out.paste(Screen(a).draw(), (0, 0))
    a.key("7")
    out.paste(Screen(a).draw(), (332, 0))
    out.resize((1304, 340), Image.Resampling.NEAREST).save(ROOT / "docs" / "delete.png")


def stop_gallery():
    a = Demo()
    for key in ("enter", "enter", "enter"):
        a.key(key)
    out = Image.new("RGB", (652, 170), "#111519")
    out.paste(Screen(a).draw(), (0, 0))
    a.key("5")
    out.paste(Screen(a).draw(), (332, 0))
    out.resize((1304, 340), Image.Resampling.NEAREST).save(ROOT / "docs" / "stop.png")


def send(app, width):
    data = pack(Screen(app).draw(width))
    sys.stdout.buffer.write(struct.pack("<I", len(data)) + data)
    sys.stdout.buffer.flush()


if __name__ == "__main__":
    if "--gallery" in sys.argv:
        gallery(False)
        gallery(True)
        editor_gallery()
        delete_gallery()
        stop_gallery()
    else:
        app = Demo()
        width = 0
        send(app, width)
        for line in sys.stdin:
            key = line.rstrip("\r\n")
            dialog = app.dialog
            app.key(key)
            if os.getenv("LZ_TEST"):
                if key == "6" and dialog == "delete":
                    assert app.dialog == "delete" and app.active in app.places
                if key == "5" and app.tab == 0:
                    assert app.note == "cleared" and app.state["connected"]
                    assert app.active is None and app.state["location"] is None
                    print("Verified home stop and retained connection", file=sys.stderr)
                elif key == "5":
                    assert app.editor is not None and app.editor.index == 1
                    assert app.places[1] == ["wasd 1", "wasd 1", -31.8, 120.9]
                if key == "7":
                    assert app.dialog == "delete" and not app.confirm
                if key == "esc" and app.en:
                    assert len(app.places) == 6 and app.active not in app.places
                    assert app.tab == 0 and app.state["location"] == (-31.8, 120.9)
                    print("Verified point name, order, and applied coordinates", file=sys.stderr)
            while True:
                width = slide(width, app)
                if slide(width, app) == width:
                    send(app, width)
                    break
                if os.getenv("LZ_TEST"):
                    continue
                send(app, width)
                time.sleep(1 / 45)
