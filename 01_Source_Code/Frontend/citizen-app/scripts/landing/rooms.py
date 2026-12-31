"""Draws the hills for the inside pages, from the same open data as the front page's map:

    land.webp      the hills between Kinwat and Mahur in the green of the headers, both apps
    district.webp  the district from straight above, under the counts of the officers' overview

    python -m uv run --no-project --with numpy --with pillow --with scipy python scripts/landing/rooms.py <the cache folder of map.py>
"""
import json, math, sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import gaussian_filter, map_coordinates

APP = Path(__file__).resolve().parents[2]
ADMIN = APP.parent / "admin-web" / "public"
LANDING = APP / "public" / "landing"
TILES = Path(sys.argv[1]) / "tiles"


def light(height, up, sun=(-0.62, -0.62, 0.48)):
    """How bright the ground is with the light from the top left, 0 to 1."""
    dy, dx = np.gradient(height * up)
    long = np.sqrt(dx**2 + dy**2 + 1)
    return np.clip((-dx * sun[0] - dy * sun[1] + sun[2]) / long, 0, 1)


def contours(height, step, wide):
    """Lines of the same height, equally thick on steep and on flat ground."""
    dy, dx = np.gradient(height / step)
    far = np.abs((height / step + 0.5) % 1 - 0.5) / np.maximum(np.hypot(dx, dy), 0.012)
    return np.clip(wide - far + 0.5, 0, 1)


def blend(a, b, t):
    return a + (b - a) * t[..., None]


rgb = lambda text: np.array([int(text[i : i + 2], 16) for i in (1, 3, 5)], float)

# The band: 1800 x 560 points of the saved terrain tiles, round the hills of Mahur and Kinwat
zoom, names = 10, sorted(TILES.glob("*.png"))
x0, y0 = (min(int(n.stem.split("-")[i]) for n in names) for i in (0, 1))
x1, y1 = (max(int(n.stem.split("-")[i]) for n in names) + 1 for i in (0, 1))
quilt = np.zeros(((y1 - y0) * 256, (x1 - x0) * 256))
for n in names:
    x, y = (int(v) for v in n.stem.split("-"))
    tile = np.asarray(Image.open(n).convert("RGB")).astype(float)
    quilt[(y - y0) * 256 : (y - y0 + 1) * 256, (x - x0) * 256 : (x - x0 + 1) * 256] = tile @ [256, 1, 1 / 256] - 32768
W, H, SEE = 1800, 560, 0.3  # SEE: tile points for one point of the picture
px = (77.98 + 180) / 360 * 2**zoom * 256 - x0 * 256
py = (1 - math.asinh(math.tan(math.radians(19.73))) / math.pi) / 2 * 2**zoom * 256 - y0 * 256
rows, cols = np.mgrid[0:H, 0:W]
band = gaussian_filter(map_coordinates(quilt, [py + (rows - H / 2) * SEE, px + (cols - W / 2) * SEE], order=3, mode="nearest"), 3)
lit = light(band, 0.36)
green = blend(rgb("#06291D"), rgb("#17694D"), np.clip((lit - 0.12) / 0.72, 0, 1))
green = blend(green, rgb("#A3D3BC"), contours(band, 20, 0.55) * 0.2 + contours(band, 100, 0.8) * 0.28)
for out in (APP / "assets" / "land.webp", ADMIN / "land.webp"):
    Image.fromarray(green.clip(0, 255).astype(np.uint8)).save(out, quality=80, method=6)

# The district from above, in the colours of the front page
raw = np.asarray(Image.open(LANDING / "relief.webp").convert("RGB")).astype(int)
data = json.loads((LANDING / "map.json").read_text(encoding="utf-8"))
BIG = 2
size = (raw.shape[1] * BIG, raw.shape[0] * BIG)
grow = lambda a: np.asarray(Image.fromarray(a.astype(np.float32)).resize(size, Image.BICUBIC))
level, away = grow((raw[..., 0] * 16 + raw[..., 1] // 17) / 4095), grow((raw[..., 2] - 128) / 127)
level = gaussian_filter(level, 1.2)
metres = data["metres"][0] + level * (data["metres"][1] - data["metres"][0])
ground = np.zeros((*level.shape, 3)) + rgb("#CFE8DC")
for low, high, tone in ((0.08, 0.38, "#EFF0DF"), (0.38, 0.7, "#F9DFBF"), (0.7, 1.0, "#F2BFA2")):
    ground = blend(ground, rgb(tone), np.clip((level - low) / (high - low), 0, 1))
lit = light(level, 95)
ground = blend(ground * np.array([0.52, 0.66, 0.62]), ground, np.clip(lit / 0.52, 0, 1))
ground = blend(ground, rgb("#4F6F5E"), contours(metres, 100, 0.6) * 0.16)
alpha = np.clip(away * 60 + 0.5, 0, 1) * 255
picture = Image.fromarray(np.dstack([ground, alpha]).clip(0, 255).astype(np.uint8), "RGBA")

half = data["half"]


def points(flat):
    """map.json keeps a line as one flat list of thousandths of a unit."""
    at = np.array(flat).reshape(-1, 2) / 1000
    return [((x / half[0] + 1) / 2 * size[0], (z / half[1] + 1) / 2 * size[1]) for x, z in at]


over = Image.new("RGBA", size)
pen = ImageDraw.Draw(over)
for line in data["talukas"]:
    pen.line(points(line), fill=(255, 255, 255, 190), width=3, joint="curve")
for wide, river in data["rivers"]:
    pen.line(points(river), fill=(46, 125, 232, 255), width=1 + 2 * wide, joint="curve")
clip = Image.fromarray(alpha.astype(np.uint8))
picture.paste(Image.alpha_composite(picture, over), (0, 0), clip)
picture = picture.resize((raw.shape[1] * 5 // 4, raw.shape[0] * 5 // 4), Image.LANCZOS)
picture.save(ADMIN / "district.webp", quality=84, method=6)
print({p.name: (Image.open(p).size, p.stat().st_size) for p in (ADMIN / "land.webp", ADMIN / "district.webp")})
