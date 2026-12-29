"""The logo: the first letter of तक्रारसाथी is a kilometre stone.

The vowel sign of नि draws an arch over its letter. Here that arch is the stone, the headline is the edge of its painted
cap, and the cap is yellow: the lamp that comes on. The other letters are Anek Devanagari (SIL Open Font Licence).

    python logo.py <folder>     writes mark, word and tile as SVG (needs fonttools and brotli)
    node logo.mjs <folder>      paints every PNG that the two apps use from them
"""

from pathlib import Path
import sys

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.pens.transformPen import TransformPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

FONT = Path(__file__).resolve().parents[2] / "public/fonts/anek-devanagari.woff2"
INK, PAINT, LIME, FACE, YELLOW = "#0E1E40", "#1B4DA6", "#FFFFFF", "#FFFFFF", "#F0B429"


def mark(ink: str, cap: str = YELLOW, face: str | None = None) -> str:
    """In a box of 64 x 76: the stems stand at 12 and 52, the headline lies at 32."""
    body = f'<path d="M12 72V32h40v40z" fill="{face}"/>' if face else ""
    return (
        f'{body}<path d="M12 32v-6a20 20 0 0 1 40 0v6z" fill="{cap}"/>'
        f'<g fill="none" stroke="{ink}" stroke-width="7.8"><path stroke-width="9.4" d="M12 72V26a20 20 0 0 1 40 0v46"/>'
        f'<path d="M4 32h56M52 51H32"/></g><circle cx="30.5" cy="52.3" r="7.2" fill="{ink}"/>'
    )


def rest(ink: str) -> tuple[str, float]:
    """वारण, with the same thickness, on the same headline and ground. Returns its shape and where it ends."""
    axes = {axis.axisTag: axis.defaultValue for axis in TTFont(FONT)["fvar"].axes}
    font = instantiateVariableFont(TTFont(FONT), {**axes, "wght": 720})
    shapes, names, widths = font.getGlyphSet(), font.getBestCmap(), font["hmtx"]
    scale, x, paths = (72 - 28.1) / 1287, 62, []
    for letter in "वारण":
        pen = SVGPathPen(shapes, lambda value: f"{value:.2f}")
        shapes[names[ord(letter)]].draw(TransformPen(pen, (scale, 0, 0, -scale, x, 72)))
        paths.append(pen.getCommands())
        x += widths[names[ord(letter)]][0] * scale
    return f'<path d="M58 28.1h6v7.8h-6z" fill="{ink}"/><path d="{" ".join(paths)}" fill="{ink}"/>', x


def svg(inner: str, box: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">{inner}</svg>\n'


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    letters, end = rest(LIME)
    dark, _ = rest(INK)
    word = f"0 0 {end + 2:.1f} 76"
    # The front page paints it in the colour of its text, which changes from day to evening.
    (Path(__file__).resolve().parents[2] / "src/landing/logo.ts").write_text(
        "// Written by scripts/logo/logo.py. Change it there.\n"
        f"export const MARK = `{mark('currentColor')}`;\nexport const WORD = `{mark('currentColor')}{rest('currentColor')[0]}`;\n"
        f'export const WORD_BOX = "{word}";\n', encoding="utf-8", newline="\n")
    for name, picture in {
        "mark-light": svg(mark(LIME), "0 0 64 76"),
        "mark-dark": svg(mark(INK, face=FACE), "0 0 64 76"),
        "mark-white": svg(mark("#FFFFFF", cap="none"), "0 0 64 76"),
        "word-light": svg(mark(LIME) + letters, word),
        "word-dark": svg(mark(INK, face=FACE) + dark, word),
        "tile": svg(f'<path fill="{PAINT}" d="M0 0h128v128H0z"/><g transform="translate(32.4 26.3) scale(.99)">{mark(LIME)}</g>', "0 0 128 128"),
        "tile-round": svg(f'<rect width="128" height="128" rx="28" fill="{PAINT}"/><g transform="translate(23.7 14.9) scale(1.26)">{mark(LIME)}</g>', "0 0 128 128"),
    }.items():
        (out / f"{name}.svg").write_text(picture, encoding="utf-8", newline="\n")
