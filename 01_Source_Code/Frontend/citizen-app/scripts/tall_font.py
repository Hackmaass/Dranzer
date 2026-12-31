# /// script
# dependencies = ["fonttools", "brotli"]
# ///
"""The tall letters for the installed app: League Gothic for Latin and Teko for Devanagari in one file, because Android takes
only one file for a family. Both are under the SIL Open Font License. Run in frontend/citizen-app: uv run scripts/tall_font.py"""
import tempfile
from pathlib import Path

from fontTools.merge import Merger
from fontTools.subset import Options, Subsetter
from fontTools.ttLib import TTFont
from fontTools.ttLib.scaleUpem import scale_upem

DEVANAGARI = {*range(0x0900, 0x0980), 0x200C, 0x200D, 0x25CC}
folder = Path(tempfile.mkdtemp())
parts = []
for name in ("league-gothic", "teko"):
    font = TTFont(f"public/fonts/{name}.woff2")
    font.flavor = None
    scale_upem(font, 1000)
    codes = {code for code in font.getBestCmap() if (code in DEVANAGARI) == (name == "teko")}
    options = Options(layout_features=["*"], hinting=False, notdef_outline=True)
    subsetter = Subsetter(options)
    subsetter.populate(unicodes=codes)
    subsetter.subset(font)
    parts.append(str(folder / f"{name}.ttf"))
    font.save(parts[-1])

tall = Merger().merge(parts)
boxes = [tall["glyf"][name] for name in tall.getGlyphOrder() if tall["glyf"][name].numberOfContours]
print("highest", max(box.yMax for box in boxes), "lowest", min(box.yMin for box in boxes))
# Android cuts off what is outside these two. Together they are the line height in theme.ts.
top, bottom = 925, 325
tall["hhea"].ascent, tall["hhea"].descent, tall["hhea"].lineGap = top, -bottom, 0
os2 = tall["OS/2"]
os2.sTypoAscender, os2.sTypoDescender, os2.sTypoLineGap, os2.usWinAscent, os2.usWinDescent = top, -bottom, 0, top, bottom
for record in tall["name"].names:
    if record.nameID in (1, 4, 16):
        record.string = "Takrarsathi Tall"
    elif record.nameID == 6:
        record.string = "TakrarsathiTall"
tall.save("assets/fonts/tall.ttf")
print("assets/fonts/tall.ttf", Path("assets/fonts/tall.ttf").stat().st_size, "bytes")
