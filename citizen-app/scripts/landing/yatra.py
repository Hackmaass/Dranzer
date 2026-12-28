"""Repairs Yatra One for Marathi, from the original file: python yatra.py <yatra-one-devanagari-400-normal.woff2>  (needs fonttools, brotli)

1. Its table for Marathi names only one rule, so text marked lang="mr" lost every joined letter.
2. Its anusvara hangs behind the stem, where the vowel sign of the next letter covers it: Nanded lost its dot.
"""
import sys
from pathlib import Path

from fontTools.ttLib import TTFont

LEFT = -185
font = TTFont(sys.argv[1])
for script in font["GSUB"].table.ScriptList.ScriptRecord:
    usual = script.Script.DefaultLangSys.FeatureIndex
    for language in script.Script.LangSysRecord:
        both = sorted({*usual, *language.LangSys.FeatureIndex})
        language.LangSys.FeatureIndex, language.LangSys.FeatureCount = both, len(both)

dot = "uni0902"
glyph = font["glyf"][dot]
if glyph.isComposite():
    for part in glyph.components:
        part.x += LEFT
else:
    glyph.coordinates.translate((LEFT, 0))
glyph.recalcBounds(font["glyf"])
font["hmtx"][dot] = (0, glyph.xMin)
for lookup in font["GPOS"].table.LookupList.Lookup:
    for table in lookup.SubTable:
        table = getattr(table, "ExtSubTable", table)
        if dot in table.MarkCoverage.glyphs:  # Where the font placed the dot by hand, it stays.
            table.MarkArray.MarkRecord[table.MarkCoverage.glyphs.index(dot)].MarkAnchor.XCoordinate += LEFT

font.flavor = "woff2"
font.save(Path(__file__).parents[2] / "public" / "fonts" / "yatra-devanagari.woff2")
