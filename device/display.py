"""320 × 170 LCD. The four palettes and side rail follow Controller Bridge."""

from functools import lru_cache
from pathlib import Path

from app import MESSAGES, OPTIONS, TABS
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps
from places import FIELDS, coordinate

BASE = Path(__file__).resolve().parent
INK, DARK = "#fff5de", "#15271f"
THEMES = [
    ("#49321e", "#ffd487", "#77502a", "#7c7566", "#e2d5aa"),
    ("#163c58", "#9fdcff", "#285f83", "#5a788f", "#b4d9e2"),
    ("#123a32", "#a2edc1", "#2b6650", "#5b7e7a", "#b6e1c5"),
    ("#40294e", "#e7c2ff", "#6a467c", "#73708f", "#d7ccec"),
]
# Store's five fixed 56 px slots, with two small outward-facing edge keys.
CENTERS = (9, 48, 104, 160, 216, 272, 310)


@lru_cache
def font(size):
    return ImageFont.truetype(str(BASE / "pixel.ttf"), size, layout_engine=ImageFont.Layout.BASIC)


@lru_cache
def dog():
    with Image.open(BASE / "dog.png") as image:
        return ImageOps.contain(image.convert("RGB"), (103, 103))


def marker(draw, x, y, color="#ff714a", hole="#fff4c3"):
    rows = [
        "   ####   ",
        "  ######  ",
        " ######## ",
        " ###..### ",
        " ##....## ",
        " ##....## ",
        " ###..### ",
        "  ######  ",
        "  ######  ",
        "   ####   ",
        "    ##    ",
    ]
    for j, row in enumerate(rows):
        for i, c in enumerate(row):
            if c != " ":
                draw.point((x + i, y + j), color if c == "#" else hole)


@lru_cache
def phone_art(connected):
    # Draw at half size for crisp 2px edges on the LCD.
    image = Image.new("RGBA", (33, 54))
    d = ImageDraw.Draw(image)
    d.rounded_rectangle((3, 2, 30, 51), 5, "#241f27")
    d.rounded_rectangle((2, 0, 29, 50), 5, "#ffda99")
    d.rounded_rectangle((3, 1, 28, 49), 4, "#1b2431")
    d.rectangle((1, 12, 1, 16), "#ffda99")
    d.rectangle((1, 19, 1, 23), "#ffda99")
    d.rectangle((30, 15, 30, 21), "#ffda99")
    d.rounded_rectangle((4, 2, 27, 48), 3, "#366d80" if connected else "#3a4c60")
    d.rounded_rectangle((12, 3, 19, 4), 1, "#152332")
    d.rectangle((12, 46, 19, 46), INK)
    if connected:
        d.rectangle((5, 27, 26, 43), "#7ebfad")
        d.polygon([(5, 34), (21, 27), (26, 27), (26, 32), (5, 41)], "#dbe8b4")
        d.line((4, 39, 27, 29), "#fff5de", 2)
        d.line((9, 27, 17, 43), "#fff5de", 2)
        d.line((27, 38, 21, 42), "#509fa9", 3)
        d.ellipse((10, 30, 21, 32), "#3e746a")
        pin = Image.new("RGBA", (10, 11))
        marker(ImageDraw.Draw(pin), 0, 0)
        image.alpha_composite(pin.resize((20, 22), Image.Resampling.NEAREST), (6, 9))
    else:
        d.rectangle((12, 12, 19, 15), INK)
        d.rectangle((10, 16, 21, 25), "#ffcf7c")
        d.rectangle((11, 18, 20, 19), "#fff4c3")
        d.line((15, 26, 15, 32, 24, 32, 24, 38, 15, 38, 15, 43), INK, 2)
    return image.resize((66, 108), Image.Resampling.NEAREST)


def icon():
    image = Image.new("RGBA", (32, 32))
    d = ImageDraw.Draw(image)
    d.rounded_rectangle((0, 0, 31, 31), 7, "#49321e")
    d.ellipse((5, 22, 26, 26), "#77502a")
    d.ellipse((10, 23, 21, 24), "#ffd487")
    pin = Image.new("RGBA", (10, 11))
    marker(ImageDraw.Draw(pin), 0, 0)
    image.alpha_composite(pin.resize((20, 22), Image.Resampling.NEAREST), (6, 3))
    return image.resize((256, 256), Image.Resampling.NEAREST)


class Screen:
    def __init__(self, app):
        self.app = app
        self.tr = app.tr
        self.bg, self.key, self.fill, self.muted, self.sub = THEMES[app.tab]
        self.image = Image.new("RGB", (320, 170), self.bg)
        self.d = ImageDraw.Draw(self.image)

    def text(self, x, y, s, color=INK, size=12, anchor="lm", limit=None):
        f = font(size)
        if limit and f.getlength(s) > limit:
            while s and f.getlength(s + "…") > limit:
                s = s[:-1]
            s += "…"
        self.d.text((x, y), s, font=f, fill=color, anchor=anchor)

    def rail(self, width):
        # Same full-height rail, tab offsets and drawer geometry as Controller Bridge.
        a = self.app
        for i, (_, key, fill, muted, _) in enumerate(THEMES):
            y = 5 + 41 * i
            if a.tab == i:
                self.d.rectangle((300, y, 319, y + 37), fill)
                self.d.rectangle((300, y, 301, y + 37), key)
                title = ("HM", "PT", "MP", "ST")[i] if a.en else TABS[i][0][:2]
                for j, t in enumerate(title):
                    self.text(311, y + 12 + 13 * j, t, key, 12, "mm")
            else:
                self.d.rectangle((315, y, 319, y + 37), muted)
        if width:
            x = 320 - width
            self.d.rectangle((x, 0, 319, 169), self.bg)
            for i, (bg, key, _, muted, _) in enumerate(THEMES):
                y = 5 + 41 * i
                self.d.rectangle((x, y, x + 71, y + 37), key if a.tab == i else bg)
                self.d.rectangle((x, y, x + 3, y + 37), key if a.tab == i else muted)
                self.text(
                    x + 37, y + 19, TABS[i][a.en], DARK if a.tab == i else "#b7c8c9", 12, "mm"
                )

    def shortcuts(self):
        a = self.app
        tr = self.tr
        if a.busy or a.editor:
            return
        action = (
            tr("选点", "Places") if a.state["connected"] else tr("连接", "Link"),
            tr("应用", "Set") if a.place >= 0 else tr("新建", "New"),
            "",
            tr("选择", "Select"),
        )[a.tab]
        labels = ["◂", "", "", action, "", tr("页签", "Tabs"), "▸"]
        if a.can_stop:
            labels[2] = tr("停止模拟", "Stop")
        if a.tab == 1 and a.place >= 0:
            labels[1:3] = [tr("新建", "New"), tr("编辑", "Edit")]
            if not a.read_only:
                labels[4] = tr("删除", "Delete")
        if a.tab == 0 and a.setup:
            labels[3] = tr("重试", "Retry") if a.setup == "failed" else ""
        if a.drawer is not None:
            labels = ["◂", "", "", tr("进入", "Open"), "", "", ""]
        if a.tab == 3:
            labels[-1] = ""
        if a.dialog and a.dialog != "delete":
            labels = ["", "", "", tr("确认", "OK"), "", "", ""]
        for number, (x, label) in enumerate(zip(CENTERS, labels), 3):
            if label:
                self.text(x, 151, label, self.sub, 10, "mm")
                self.text(x, 163, str(number), self.key, 10, "mm")

    def home(self):
        a, tr = self.app, self.tr
        s = a.state
        connected = s["connected"]
        art = phone_art(connected)
        self.image.paste(art, (8, 15), art)
        self.text(87, 17, "Location Zero", self.key)
        if a.setup:
            steps = {
                "start": ("准备通信组件", "Preparing USB"),
                "preparing": ("准备通信组件", "Preparing USB"),
                "installing": ("下载并安装组件", "Installing USB"),
                "verifying": ("检查通信组件", "Checking USB"),
                "ready": ("通信组件已就绪", "USB is ready"),
                "failed": ("安装未完成", "Setup failed"),
            }
            title = tr(*steps[a.setup])
            self.text(87, 45, title, size=16)
            if a.setup == "failed":
                self.text(87, 77, tr("请检查网络连接", "Check your connection"), self.sub)
                self.text(87, 104, tr("按回车重试", "Press Enter to retry"), self.key)
            else:
                self.text(87, 76, tr("首次使用，请保持联网", "Keep Wi-Fi connected"), self.sub)
                self.text(87, 101, tr("可先到选点页编辑地点", "You can edit places meanwhile"))
                step = {"start": 1, "preparing": 1, "installing": 2, "verifying": 3, "ready": 3}[
                    a.setup
                ]
                for i in range(3):
                    x = 87 + 68 * i
                    self.d.rectangle((x, 119, x + 61, 122), self.key if i < step else self.fill)
            return
        status = tr("已连接", "Linked") if connected else tr("未连接", "Offline")
        self.text(290, 17, "● " + status, "#aceec1" if connected else self.sub, 12, "rm")
        if connected:
            self.text(87, 43, s["model"], size=18, limit=208)
            self.text(87, 64, "iOS " + s["ios"] + "  ·  USB", self.sub)
            loc = s["location"]
            if a.busy == "clear":
                self.text(87, 91, tr(*MESSAGES["clear"]), self.key)
            elif a.note == "cleared":
                self.text(87, 91, tr("已请求停止模拟", "Stop request sent"), self.key)
                self.text(87, 111, tr("若未恢复，请重启手机", "Restart iPhone if needed"))
            elif loc is not None:
                point = a.active
                name = point[a.en] if point else tr("自定坐标", "Custom")
                self.text(87, 91, tr("模拟 · ", "Sim · ") + name, self.key, limit=206)
                self.text(87, 111, f"{coordinate(loc[0])}, {coordinate(loc[1])}")
            else:
                self.text(87, 91, tr("当前定位", "Location"), self.key)
                self.text(87, 111, tr("当前未模拟", "No active simulation"))
        else:
            detected = not s["error"] and s.get("detected")
            self.text(87, 45, tr("连接 iPhone", "Connect iPhone"), size=18)
            self.text(87, 74, tr("USB 开关拨到 Host", "Set USB switch to Host"), self.sub)
            self.text(
                87,
                94,
                tr("解锁手机并选择「信任」", "Unlock iPhone and tap Trust")
                if detected
                else tr("数据线接左侧 USB 口", "Use the left USB port"),
            )
            self.text(87, 117, tr("按回车或 6 连接", "Press Enter or 6 to link"), self.key)

    def places(self):
        a = self.app
        self.text(10, 13, self.tr("预设选点", "Preset locations"), self.key)
        count = len(a.places)
        current = f"{a.place + 1:02}" if a.place >= 0 else "+"
        self.text(289, 13, f"{current} / {count:02}", self.sub, 12, "rm")
        first = min(max(a.place - 1, 0), max(0, count - 3))
        for row, i in enumerate([-1, *range(first, min(first + 3, count))]):
            y = 36 + 22 * row
            active = a.place == i
            if active:
                self.d.rectangle((8, y - 10, 289, y + 9), self.key)
            fg = DARK if active else INK
            if i == -1:
                self.text(18, y, "+", DARK if active else self.key)
                self.text(43, y, self.tr("新建点", "New point"), DARK if active else self.key)
                continue
            place = a.places[i]
            self.text(15, y, f"{i + 1:02}", fg if active else self.sub)
            self.text(43, y, place[a.en], fg, limit=184 if a.active is place else 235)
            if a.active is place:
                self.text(280, y, self.tr("使用中", "Active"), fg if active else self.key, 12, "rm")
        if a.place >= 0:
            lat, lon = a.places[a.place][2:]
            marker(self.d, 11, 121)
            self.text(31, 127, f"{coordinate(lat)}, {coordinate(lon)}", self.key)
        else:
            self.text(
                11,
                127,
                self.tr("输入名称、序号和经纬度", "Enter name, position and coordinates"),
                self.sub,
            )

    def edit_point(self):
        e = self.app.editor
        tr = self.tr
        self.text(
            10,
            13,
            tr("新建点", "New point") if e.index is None else tr("编辑点", "Edit point"),
            self.key,
        )
        self.text(289, 13, f"{e.field + 1} / 4", self.sub, 12, "rm")
        for i, (label, value) in enumerate(zip(FIELDS, e.values)):
            y = 37 + i * 23
            focused = i == e.field
            color = DARK if focused else INK
            if focused:
                self.d.rectangle((8, y - 10, 289, y + 10), self.key)
            self.text(16, y, label[self.app.en], DARK if focused else self.sub)
            if not value:
                self.text(93, y, "...", self.bg if focused else self.sub)
            else:
                f = font(12)
                x = 91
                if focused and e.selected:
                    self.d.rectangle(
                        (x - 2, y - 8, min(287, x + round(f.getlength(value)) + 1), y + 8), self.bg
                    )
                    color = INK
                if focused and not e.selected:
                    start = 0
                    while f.getlength(value[start : e.cursor]) > 193:
                        start += 1
                    self.text(x, y, value[start:], color, limit=196)
                    caret = x + round(f.getlength(value[start : e.cursor]))
                    self.d.line((caret, y - 7, caret, y + 7), DARK)
                else:
                    self.text(x, y, value, color, limit=196)
        hints = (
            ("英文、数字和空格", "Letters, numbers and spaces"),
            (f"序号范围 1 - {e.last}", f"Position 1 - {e.last}"),
            ("纬度 -90 到 90", "Latitude -90 to 90"),
            ("经度 -180 到 180", "Longitude -180 to 180"),
        )
        self.text(10, 129, tr(*(e.error or hints[e.field])), "#ffbb88" if e.error else self.sub)
        self.text(10, 157, "Tab " + tr("换项", "Next"), self.sub)
        if e.field >= 2:
            self.text(143, 157, "J  .    R  -", self.sub, 12, "mm")
        self.text(
            289,
            157,
            "Enter " + (tr("保存", "Save") if e.field == 3 else tr("下一项", "Next")),
            self.key,
            12,
            "rm",
        )

    def map_page(self):
        self.text(10, 14, self.tr(*TABS[2]), self.key)
        self.image.paste(dog(), (11, 28))
        lines = (
            ("Map picking might", "eat too much RAM,", "so I skipped it for now.")
            if self.app.en
            else ("地图选点怕是有点占内存，", "我暂时没做捏")
        )
        for i, line in enumerate(lines):
            self.text(128, 78 + (2 * i - len(lines) + 1) * 11, line, INK if not i else self.key)

    def settings(self):
        a = self.app
        self.text(10, 14, self.tr(*TABS[3]), self.key)
        for i, option in enumerate(OPTIONS):
            y = 41 + 28 * i
            fg = DARK if a.setting == i else INK
            if a.setting == i:
                self.d.rectangle((8, y - 12, 289, y + 11), self.key)
            self.text(16, y, option[a.en], fg)
            self.text(281, y, ("English" if a.en else "简体中文") if i == 2 else "▸", fg, 12, "rm")
        hints = (
            ("若未恢复真实定位，请重启手机", "Restart iPhone if GPS does not return"),
            ("仅取消当前手机与这台 Zero 的配对", "Only forget this iPhone on this Zero"),
            ("按回车切换至英文", "Press Enter to switch to Chinese"),
        )
        self.text(10, 125, self.tr(*hints[a.setting]), self.sub)

    def delete_dialog(self):
        a, tr = self.app, self.tr
        point = a.places[a.place]
        self.image.paste(self.image.point(lambda v: v * 0.4), (0, 0))
        self.d.rectangle((24, 19, 295, 150), self.bg, self.key)
        self.text(36, 36, tr("删除这个点？", "Delete this point?"), self.key, 16)
        self.text(283, 36, f"#{a.place + 1:02}", self.sub, 12, "rm")
        self.text(36, 59, point[a.en], limit=247)
        self.text(36, 77, f"{coordinate(point[2])}, {coordinate(point[3])}", self.sub)
        hint = (
            tr("删除后，手机仍使用当前模拟定位", "The simulated location will stay active")
            if point is a.active
            else tr("删除后无法撤销", "This cannot be undone")
        )
        self.text(36, 96, hint, self.sub, limit=247)
        for i, label in enumerate((tr("取消", "Cancel"), tr("删除", "Delete"))):
            x = 36 + 129 * i
            selected = i == a.confirm
            color = "#ffae96" if i else self.key
            self.d.rectangle((x, 112, x + 118, 138), color if selected else self.bg, color)
            self.text(x + 59, 125, label, DARK if selected else color, 12, "mm")

    def modal(self):
        a, tr = self.app, self.tr
        forget = a.dialog == "unpair"
        heading = (
            tr("取消手机配对？", "Forget this iPhone?")
            if forget
            else tr("清除模拟定位？", "Clear simulated location?")
        )
        self.text(10, 19, heading, self.key, 16)
        self.text(10, 47, a.state["model"])
        self.text(
            10,
            68,
            tr("下次连接需要在手机上重新信任。", "You will need to trust this Zero again.")
            if forget
            else tr("若未恢复真实定位，请重启手机。", "Restart iPhone if GPS does not return."),
            self.sub,
        )
        for i, label in enumerate(
            (tr("取消", "Cancel"), tr("取消配对", "Forget") if forget else tr("清除", "Clear"))
        ):
            x = 10 + i * 125
            self.d.rectangle(
                (x, 95, x + 113, 122), self.key if i == a.confirm else self.bg, self.key
            )
            self.text(x + 57, 109, label, DARK if i == a.confirm else INK, 12, "mm")

    def draw(self, width=None):
        a = self.app
        if a.editor:
            self.edit_point()
        elif a.dialog and a.dialog != "delete":
            self.modal()
        else:
            (self.home, self.places, self.map_page, self.settings)[a.tab]()
        notice = a.busy or a.note
        if a.tab == 0 and a.state["connected"] and notice in ("clear", "cleared"):
            notice = ""  # Home shows stop progress in place of the simulated coordinates.
        if not notice and not a.tab and a.state["error"] in ("dependency", "multiple"):
            notice = a.state["error"]
        if notice:
            self.d.rectangle((6, 102, 294, 136), self.bg, self.key)
            self.text(
                150,
                119,
                self.tr(*MESSAGES.get(notice, MESSAGES["failed"])),
                self.key,
                12,
                "mm",
                279,
            )
        self.shortcuts()
        if width is None:
            width = 72 if a.drawer is not None else 0
        self.rail(width)
        if a.dialog == "delete":
            self.delete_dialog()
        return self.image


def slide(width, app):
    target = 72 if app.drawer is not None else 0
    step = max(3, round(abs(target - width) * 0.32))
    return width + min(step, max(-step, target - width))


def pack(image):
    # Compose the two bytes of each RGB565 pixel in Pillow's native loops.
    r, g, b = image.split()
    lo = Image.merge("LA", (b.point(lambda n: n // 8), r.point(lambda n: n // 8 * 8)))
    green = Image.merge("LA", (g.point(lambda n: n // 4 % 8 * 32), g.point(lambda n: n // 32)))
    return ImageChops.add(lo, green).tobytes()
