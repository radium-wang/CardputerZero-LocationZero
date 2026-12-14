"""Build the display font from the 12px proportional Fusion Pixel WOFF2 release."""

import sys
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from fontTools import subset
from fontTools.ttLib import TTFont

root = Path(__file__).resolve().parents[1] / "device"
with ZipFile(sys.argv[1]) as archive:
    src = archive.read("fusion-pixel-12px-proportional-zh_hans.ttf.woff2")
font = TTFont(BytesIO(src), recalcTimestamp=False)
font.flavor = None
corpus = "".join(f.read_text() for f in root.iterdir() if f.suffix in (".py", ".json"))
chars = set(map(chr, range(32, 127))) | {c for c in corpus if ord(c) > 127}
missing = chars - set(map(chr, font.getBestCmap()))
if missing:
    raise ValueError(f"Missing characters {missing}")
s = subset.Subsetter()
s.populate(text="".join(sorted(chars)))
s.subset(font)
font.save(root / "pixel.ttf")
