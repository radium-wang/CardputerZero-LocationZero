"""Shared LCD and simulator controller. Device I/O runs outside of the input loop."""

import os
from pathlib import Path

from places import Editor, load_points, save_points

TABS = (("首页", "Home"), ("选点", "Places"), ("地图选点", "Map"), ("设置", "Settings"))
OPTIONS = (
    ("清除定位", "Clear location"),
    ("清除手机配对", "Forget iPhone"),
    ("界面语言", "Language"),
)
MESSAGES = {
    "read_only": ("地点文件异常，已暂停写入", "Check places.json before editing"),
    "no_device": ("请用数据线连接 iPhone", "Connect your iPhone via USB"),
    "multiple": ("请只连接一部手机", "Connect only one iPhone"),
    "changed": ("手机已更换，请重新连接", "Phone changed. Connect again"),
    "trust": ("请解锁手机并选择「信任」", "Unlock iPhone and tap Trust"),
    "trust_pending": ("请在手机上完成信任后按回车", "Finish pairing on iPhone, then press Enter"),
    "developer": ("检查开发者模式和开发者镜像", "Check Developer Mode and DDI"),
    "unsupported": ("需使用 iOS 17.4 或更高版本", "Requires iOS 17.4 or later"),
    "dependency": ("通信组件未就绪，请重新打开应用", "Reopen the app to prepare USB"),
    "timeout": ("操作超时，请重新连接", "Timed out. Reconnect iPhone"),
    "disconnected": ("连接已断开，请重新连接", "Disconnected. Reconnect iPhone"),
    "failed": ("操作失败，请检查连接和开发者模式", "Check USB and Developer Mode"),
    "invalid": ("坐标无效", "Invalid coordinates"),
    "clear_first": ("请先清除模拟定位", "Clear the simulation first"),
    "connect_first": ("请先在首页连接手机", "Connect on the Home tab first"),
    "cleared": ("已请求停止模拟，若未恢复请重启手机", "Stop sent. Restart iPhone if needed"),
    "forgot": ("已取消配对，下次连接需重新信任", "Forgot iPhone. Trust again to connect"),
    "delete_failed": ("删除失败，地点已保留", "Could not delete. Point kept"),
    "save_failed": ("未能保存语言设置", "Could not save the language"),
    "connect": ("请解锁手机，按提示选择「信任」", "Unlock iPhone and tap Trust if asked"),
    "set_location": ("正在设置模拟定位…", "Setting location…"),
    "clear": ("正在停止模拟…", "Stopping simulation…"),
    "unpair": ("正在取消手机配对…", "Forgetting iPhone…"),
}
EMPTY = {"connected": False, "model": "", "ios": "", "location": None, "error": ""}


def preferences():
    return (
        Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "locationzero/language"
    )


class App:
    def __init__(self, config=None):
        self.config = config
        self.en = False
        if config:
            try:
                self.en = config.read_bytes().strip() == b"en"
            except OSError:
                pass
        self.tab = self.place = self.setting = 0
        self.editor = None
        self.active = None
        self.points_file = config.with_name("places.json") if config is not None else None
        self.read_only = False
        try:
            self.places = load_points(self.points_file)
        except (OSError, ValueError, TypeError):
            self.places = load_points(None)
            self.read_only = True
        if not self.places:
            self.place = -1
        self.drawer = None
        self.dialog = None
        self.confirm = False
        self.state = EMPTY.copy()
        self.busy = self.note = ""
        self.setup = ""
        self.request = None

    def tr(self, zh, en):
        return en if self.en else zh

    @property
    def can_stop(self):
        return (
            self.tab == 0
            and not self.setup
            and self.state["connected"]
            and self.state["location"] is not None
        )

    def toggle_language(self):
        self.en = not self.en
        if self.config:
            try:
                self.config.parent.mkdir(parents=True, exist_ok=True)
                self.config.write_bytes(b"en" if self.en else b"zh")
            except OSError:
                self.note = "save_failed"

    def schedule(self, operation, *args):
        self.request = (operation, args)
        self.busy = operation

    def result(self, operation, state):
        self.state = state
        if state["location"] is None:
            self.active = None
        if operation == "status":
            if self.note in ("trust", "trust_pending") and state["error"] in (
                "no_device",
                "disconnected",
                "changed",
                "multiple",
            ):
                self.note = "disconnected" if state["error"] == "no_device" else state["error"]
            if not state["connected"] and self.dialog in ("clear", "unpair"):
                self.dialog = None
                self.note = "disconnected"
            return
        self.busy = ""
        self.note = state["error"]
        if self.note:
            return
        if operation == "set_location":
            self.active = self.places[self.place]
            self.tab = 0
        elif operation == "clear":
            self.note = "cleared"
        elif operation == "unpair":
            self.note = "forgot"

    def switch(self, tab):
        self.tab = tab % len(TABS)
        self.note = ""

    def edit(self, index):
        if self.read_only:
            self.note = "read_only"
        else:
            self.editor = Editor(self.places, index, self.en)

    def save(self):
        form = self.editor
        result = form.validated()
        if result is None:
            return
        position, point = result
        points = self.places.copy()
        if form.index is not None:
            points.pop(form.index)
        points.insert(position, point)
        try:
            save_points(self.points_file, points)
        except OSError:
            form.error = ("保存失败，请重试", "Could not save. Try again")
            return
        # Renaming or reordering the active entry keeps its badge. Changing
        # coordinates leaves the live phone and its last applied name untouched.
        if (
            self.active is not None
            and self.active is form.original
            and point[2:] == self.active[2:]
        ):
            self.active = point
        self.places = points
        self.place = position
        self.editor = None

    def delete_point(self):
        # Only change the visible list after the local save succeeds. The live
        # USB session keeps its own reference to the last applied point.
        points = self.places.copy()
        points.pop(self.place)
        try:
            save_points(self.points_file, points)
        except OSError:
            self.note = "delete_failed"
            return
        self.places = points
        self.place = min(self.place, len(points) - 1)

    def accept(self):
        if self.dialog:
            action, self.dialog = self.dialog, None
            if not self.confirm:
                return
            if action == "delete":
                self.delete_point()
            else:
                self.schedule(action)
        elif self.tab == 0:
            if self.setup:
                if self.setup == "failed":
                    self.setup = "start"
                return
            if self.state["connected"]:
                self.switch(1)
            else:
                self.schedule("connect")
        elif self.tab == 3 and self.setting == 2:
            self.toggle_language()
        elif self.tab == 1 and self.place == -1:
            self.edit(None)
        elif self.tab in (1, 3):
            if not self.state["connected"]:
                self.note = "connect_first"
            elif self.tab == 1:
                self.schedule("set_location", *self.places[self.place][2:])
            elif self.setting == 1 and self.state["location"] is not None:
                self.note = "clear_first"
            else:
                self.dialog = ("clear", "unpair")[self.setting]
                self.confirm = False

    def key(self, key):
        if self.busy:
            return
        self.note = ""
        if self.editor is not None:
            if key == "esc":
                self.editor = None
            elif self.editor.key(key):
                self.save()
            return
        # Confirm deletion with the physical Enter key only. The darkened
        # background still shows the original shortcuts, but none are active.
        if self.dialog == "delete" and key not in (
            "esc",
            "enter",
            "left",
            "right",
            "up",
            "down",
            "f",
            "x",
            "z",
            "c",
            "w",
            "a",
            "s",
            "d",
        ):
            return
        key = {
            "3": "prev",
            "6": "enter",
            "8": "tab",
            "9": "next",
            "f": "up",
            "x": "down",
            "z": "left",
            "c": "right",
            "w": "up",
            "s": "down",
            "a": "left",
            "d": "right",
            " ": "enter",
        }.get(key, key)
        step = -1 if key in ("up", "left", "prev") else 1
        if self.dialog:
            if key == "esc":
                self.dialog = None
            elif key in ("up", "down", "left", "right"):
                self.confirm = not self.confirm
            elif key == "enter":
                self.accept()
        elif self.drawer is not None:
            if key == "esc":
                self.switch(self.drawer)
                self.drawer = None
            elif key in ("tab", "enter"):
                self.drawer = None
            elif key in ("up", "down", "left", "right", "prev", "next"):
                self.switch(self.tab + step)
        elif key == "5" and self.can_stop:
            self.schedule("clear")
        elif self.tab == 1 and key == "4":
            self.edit(None)
        elif self.tab == 1 and key == "5" and self.place >= 0:
            self.edit(self.place)
        elif self.tab == 1 and key == "7" and self.place >= 0:
            if self.read_only:
                self.note = "read_only"
            else:
                self.dialog = "delete"
                self.confirm = False
        elif key == "tab":
            self.drawer = self.tab
        elif key == "esc":
            self.switch(0)
        elif key in ("prev", "next", "left", "right"):
            self.switch(self.tab + step)
        elif key in ("up", "down"):
            if self.tab == 1:
                self.place = (self.place + 1 + step) % (len(self.places) + 1) - 1
            elif self.tab == 3:
                self.setting = (self.setting + step) % len(OPTIONS)
        elif key == "enter":
            self.accept()
