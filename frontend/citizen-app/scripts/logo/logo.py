"""The logo: the letter त, the first of तक्रारसाथी, under the painted cap of a kilometre stone.

The headline of the letter is the edge of the cap, and the cap is yellow: the lamp that comes on.

    python logo.py <folder>     writes mark and tile as SVG
    node logo.mjs <folder>      paints every PNG that the two apps use from them
"""

from pathlib import Path
import sys

INK, PAINT, LIGHT, FACE, YELLOW = "#111F19", "#0F5C43", "#FFFFFF", "#FFFFFF", "#F0B429"


def mark(ink: str, cap: str = YELLOW, face: str | None = None) -> str:
    """In a box of 64 x 76: the stem stands at 48, the headline lies at 32."""
    body = f'<path d="M8 72V32h48v40z" fill="{face}"/>' if face else ""
    return (
        f'{body}<path d="M10 25a22 21 0 0 1 44 0z" fill="{cap}"/>'
        f'<g fill="none" stroke="{ink}" stroke-width="7.8"><path stroke-width="9.4" d="M48 32v40"/>'
        f'<path d="M4 32h56"/><path stroke-width="8.6" d="M48 48H28C12 48 11 61 26.5 68.5"/></g>'
    )


def svg(inner: str, box: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">{inner}</svg>\n'


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    # The front page paints it in the colour of its text, which changes from day to evening.
    (Path(__file__).resolve().parents[2] / "src/landing/logo.ts").write_text(
        "// Written by scripts/logo/logo.py. Change it there.\n"
        f"export const MARK = `{mark('currentColor')}`;\n", encoding="utf-8", newline="\n")
    for name, picture in {
        "mark-light": svg(mark(LIGHT), "0 0 64 76"),
        "mark-dark": svg(mark(INK, face=FACE), "0 0 64 76"),
        "mark-white": svg(mark("#FFFFFF", cap="#FFFFFF"), "0 0 64 76"),
        "tile": svg(f'<path fill="{PAINT}" d="M0 0h128v128H0z"/><g transform="translate(32.4 26.3) scale(.99)">{mark(LIGHT)}</g>', "0 0 128 128"),
        "tile-round": svg(f'<rect width="128" height="128" rx="28" fill="{PAINT}"/><g transform="translate(23.7 14.9) scale(1.26)">{mark(LIGHT)}</g>', "0 0 128 128"),
    }.items():
        (out / f"{name}.svg").write_text(picture, encoding="utf-8", newline="\n")
