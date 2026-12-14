#!/usr/bin/python3
"""APPLaunch framebuffer and Linux input adapter for Cardputer Zero."""

import os
import select
import signal
import struct
import time
from concurrent.futures import ThreadPoolExecutor

from app import EMPTY, App, preferences
from display import Screen, pack, slide
from phone import Phone

EVENT = struct.Struct("@llHHi")
HOLD = 0.75
KEYS = {
    1: "esc",
    102: "esc",
    15: "tab",
    109: "tab",
    28: "enter",
    57: "enter",
    103: "up",
    108: "down",
    105: "left",
    106: "right",
    33: "up",
    45: "down",
    44: "left",
    46: "right",
    17: "up",
    31: "down",
    30: "left",
    32: "right",
    **{i + 1: str(i) for i in range(3, 10)},
}


class Input:
    """Dispatch short Esc on release. A held Esc never also generates Back."""

    esc = None

    def __init__(self, app):
        self.app = app

    def held(self, now):
        return self.esc is not None and now - self.esc >= HOLD

    def event(self, code, value, now):
        key = KEYS.get(code)
        if key == "esc":
            if value == 1 and self.esc is None:
                self.esc = now
            elif value == 0 and self.esc is not None:
                if self.held(now):
                    return True
                self.esc = None
                self.app.key("esc")
        elif key and (value == 1 or value == 2 and key in ("left", "right", "up", "down")):
            self.app.key(key)
        return False


class Worker:
    def __init__(self, app, phone, pool):
        self.app, self.phone, self.pool = app, phone, pool
        self.future = None
        self.poll = 0

    def update(self, now):
        a = self.app
        changed = False
        if self.future is not None:
            if not self.future.done():
                return False
            try:
                state = self.future.result()
            except (OSError, RuntimeError, ValueError):
                state = dict(EMPTY, error="failed")
            if self.method == "status":
                state["detected"] = not state["error"]
            changed = self.method != "status" or a.state != state
            a.result(self.method, state)
            self.future = None
            self.poll = now + 2
        if a.request:
            (self.method, args), a.request = a.request, None
        elif now >= self.poll:
            self.method, args = "status", ()
        else:
            return changed
        self.future = self.pool.submit(getattr(self.phone, self.method), *args)
        return changed


def run(fb, keys, app, worker):
    controls = Input(app)
    dirty = True
    width = 0
    while True:
        now = time.monotonic()
        if controls.held(now):
            return
        new_width = slide(width, app)
        if worker.update(now) or dirty or new_width != width:
            width = new_width
            fb.seek(0)
            frame = pack(Screen(app).draw(width))
            if fb.write(frame) != len(frame):
                raise OSError("Short framebuffer write")
            dirty = False
        delay = max(0, 1 / 45 - (time.monotonic() - now)) if slide(width, app) != width else 0.05
        if select.select([keys], [], [], delay)[0]:
            data = os.read(keys.fileno(), EVENT.size * 32)
            if not data:
                return
            for _, _, kind, code, value in EVENT.iter_unpack(data):
                if kind == 1 and code in KEYS:
                    if controls.event(code, value, time.monotonic()):
                        return
                    dirty = True


def main():
    def stop(*args):
        raise KeyboardInterrupt()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGHUP, stop)
    keyboard = os.getenv("APPLAUNCH_LINUX_KEYBOARD_DEVICE") or "/dev/input/cardputer-zero-internal"
    lcd = os.getenv("APPLAUNCH_LINUX_FBDEV_DEVICE") or "/dev/fb0"
    app = App(preferences())
    with (
        open(lcd, "r+b", buffering=0) as fb,
        open(keyboard, "rb", buffering=0) as keys,
        ThreadPoolExecutor(max_workers=1) as pool,
    ):
        phone = Phone()
        try:
            run(fb, keys, app, Worker(app, phone, pool))
        except KeyboardInterrupt:
            pass
        finally:
            pool.submit(phone.close).result()


if __name__ == "__main__":
    main()
