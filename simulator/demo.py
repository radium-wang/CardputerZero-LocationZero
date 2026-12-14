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


def send(app, width):
    data = pack(Screen(app).draw(width))
    sys.stdout.buffer.write(struct.pack("<I", len(data)) + data)
    sys.stdout.buffer.flush()


if __name__ == "__main__":
    if "--gallery" in sys.argv:
        gallery(False)
        gallery(True)
    else:
        app = Demo()
        width = 0
        send(app, width)
        for line in sys.stdin:
            app.key(line.strip())
            while True:
                width = slide(width, app)
                if slide(width, app) == width:
                    send(app, width)
                    break
                if os.getenv("LZ_TEST"):
                    continue
                send(app, width)
                time.sleep(1 / 45)
