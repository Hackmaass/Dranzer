"""Builds the 3D world of the front page from open satellite data: public/vishnupuri/world.json and ground.webp.

    uv run --no-project --with rasterio --with numpy --with pillow --with scipy --with shapely --with overturemaps python scripts/landing/vishnupuri.py <cache folder>

Everything stands in metres around the main building of SGGSIE&T: x to the east, z to the south. Nothing is placed by hand.
Footprints: Google Open Buildings, Microsoft and OpenStreetMap, joined by Overture Maps (ODbL).
Heights and the first year of a building: Google Open Buildings 2.5D Temporal, 2016 to 2023 (CC BY 4.0).
Trees: canopy height map by Meta and the World Resources Institute (CC BY 4.0).
Colour of the ground: Copernicus Sentinel-2. Roads, water and power lines: OpenStreetMap (ODbL).
Answers are kept in the cache folder, so a second run asks nobody.
"""
import heapq, json, math, subprocess, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import rasterio
from PIL import Image
from rasterio.features import rasterize
from rasterio.transform import from_bounds as grid
from rasterio.warp import Resampling, reproject, transform_bounds
from rasterio.windows import Window, from_bounds
from scipy.ndimage import gaussian_filter, labeled_comprehension, maximum_filter
from shapely import transform
from shapely.geometry import Point, shape

OUT = Path(__file__).resolve().parents[2] / "public" / "vishnupuri"
CACHE = Path(sys.argv[1])
CACHE.mkdir(parents=True, exist_ok=True)
LAT, LNG = 19.11145, 77.2933  # the main building of the college
KX, KZ = 111320 * math.cos(math.radians(LAT)), 110650
REACH = 900  # metres from the middle to the edge of the world
SIDE = 960  # half the picture of the ground
BOX = (LNG - SIDE / KX, LAT - SIDE / KZ, LNG + SIDE / KX, LAT + SIDE / KZ)
YEARS = range(2016, 2024)
WIDTHS = {"trunk": 11, "primary": 8, "tertiary": 7, "residential": 4.5, "unclassified": 5, "service": 4, "unknown": 3}


def ask(url, body=None):
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(request, timeout=60).read())


def cut(name, urls, metres, how=Resampling.bilinear):
    """The part of a satellite picture that lies in our box, one value for every `metres`. The box may cross the edge of a tile."""
    file = CACHE / f"{name}.npy"
    if not file.exists():
        size = round(2 * SIDE / metres)
        parts = []
        for url in urls:
            with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), rasterio.open("/vsicurl/" + url) as src:
                window = from_bounds(*transform_bounds("EPSG:4326", src.crs, *BOX), src.transform).round_offsets().round_lengths()
                window = window.intersection(Window(0, 0, src.width, src.height))
                part = np.zeros((src.count, size, size), "float32")
                reproject(src.read(window=window).astype("float32"), part, src_transform=src.window_transform(window), src_crs=src.crs, dst_transform=grid(*BOX, size, size), dst_crs="EPSG:4326", resampling=how)
                parts.append(part)
        np.save(file, np.max(parts, axis=0))
    return np.load(file)


def overture(kind):
    file = CACHE / f"{kind}.geojson"
    if not file.exists():
        subprocess.run([sys.executable, "-m", "overturemaps", "download", "--bbox=" + ",".join(map(str, BOX)), "-f", "geojson", f"--type={kind}", "-o", str(file)], check=True)
    return [(f["properties"], transform(shape(f["geometry"]), lambda at: (at - (LNG, LAT)) * (KX, -KZ))) for f in json.loads(file.read_text("utf8"))["features"]]


def newest_clear_picture():
    file = CACHE / "scene.txt"
    if not file.exists():
        body = {"collections": ["sentinel-2-l2a"], "intersects": {"type": "Point", "coordinates": [LNG, LAT]}, "query": {"eo:cloud_cover": {"lt": 3}}, "limit": 1}
        file.write_text(ask("https://earth-search.aws.element84.com/v1/search", json.dumps(body).encode())["features"][0]["assets"]["visual"]["href"])
    return file.read_text()


TILES = [f"https://storage.googleapis.com/open-buildings-temporal-data/v1/geotiffs/3bce4_{{}}_06_30/tile_{tile}.tif" for tile in ("3aOepvf6dsg", "wILYZNQfwI8")]
with ThreadPoolExecutor(12) as pool:
    history = [pool.submit(cut, f"year{y}", [tile.format(y) for tile in TILES], 1) for y in YEARS]
    canopy = pool.submit(cut, "canopy", ["https://dataforgood-fb-data.s3.amazonaws.com/forests/v1/alsgedi_global_v6_float/chm/123301301.tif"], 1)
    ground = pool.submit(cut, "ground", [newest_clear_picture()], 5, Resampling.cubic)
    kinds = {kind: pool.submit(overture, kind) for kind in ("building", "segment", "water", "land_use", "infrastructure")}
history = np.stack([h.result() for h in history])  # year, (count, height, presence), z, x
canopy, ground = canopy.result()[0], ground.result()
kinds = {name: answer.result() for name, answer in kinds.items()}

line = lambda points: [round(v * 10) for x, z in points for v in (x, z)]  # tenths of a metre
EDGE = Point(0, 0).buffer(REACH + 50)
near = lambda g: g.intersects(EDGE)
inside = lambda g: [part for part in getattr(g.intersection(EDGE), "geoms", [g.intersection(EDGE)]) if not part.is_empty]

# Buildings: the outline, the height today and the first year from which it is always there.
homes = [(p, g.simplify(0.5)) for p, whole in kinds["building"] for g in getattr(whole, "geoms", [whole]) if Point(0, 0).distance(g.centroid) < REACH and g.area > 12]
size = 2 * SIDE
marks = rasterize([(g, i + 1) for i, (_, g) in enumerate(homes)], (size, size), transform=grid(-SIDE, SIDE, SIDE, -SIDE, size, size), dtype="int32")
ids = np.arange(1, len(homes) + 1)
over = lambda picture, how: labeled_comprehension(picture, marks, ids, how, float, 0)
tall = over(history[-1, 1], lambda v: np.percentile(v, 70))
there = np.stack([over(year[2], lambda v: np.percentile(v, 80)) for year in history])
buildings = []
for i, (p, g) in enumerate(homes):
    best = there[:, i].max()
    # Never seen clearly: nothing is claimed, so it stands from the start.
    seen = there[:, i] > best / 2  # Small houses are blurred, so each one is measured against itself.
    first = 0 if seen[0] or best < 0.25 else next(k for k in range(8) if seen[k:].all() or k == 7)
    buildings.append([round(max(3.2, tall[i]) * 10), first, line(g.exterior.coords[:-1])])

# Trees: the top of every crown. A roof is not a tree.
soft = gaussian_filter(canopy, 1)
tops = (soft == maximum_filter(soft, 9)) & (soft > 2.6) & (maximum_filter(marks, 3) == 0)
trees = [(x - SIDE, z - SIDE, float(canopy[z, x])) for z, x in zip(*np.nonzero(tops)) if math.hypot(x - SIDE, z - SIDE) < REACH]

roads = [[WIDTHS.get(p.get("class"), 3), line(part.coords)] for p, g in kinds["segment"] if g.geom_type == "LineString" for part in inside(g)]
water = [line(part.exterior.coords) for p, g in kinds["water"] if "Polygon" in g.geom_type for part in inside(g)]
canals = [line(part.coords) for p, g in kinds["water"] if g.geom_type == "LineString" for part in inside(g)]
track = [line(g.exterior.coords) for p, g in kinds["land_use"] if p.get("class") == "track"]
towers = [line([(g.x, g.y)]) for p, g in kinds["infrastructure"] if p.get("class") == "power_tower" and near(g)]
wires = [line(part.coords) for p, g in kinds["infrastructure"] if p.get("class") == "power_line" for part in inside(g)]

# The sample complaints stand beside the nearest real road. The one with the street light also travels: from the college gate
# along the roads to the highway to Nanded, the shortest way.
SPOTS = {"light": (-95, -110), "road": (150, -300), "garbage": (-420, -170), "drain": (300, -20), "water": (-600, -40), "power": (60, 150)}
lines = [g for p, g in kinds["segment"] if g.geom_type == "LineString" and near(g) and p.get("class") not in ("unknown", "steps")]
spots = {}
for name, at in SPOTS.items():
    road = min(lines, key=lambda g: g.distance(Point(at)))
    on = road.interpolate(road.project(Point(at)))
    spots[name] = line([(on.x, on.y)])

ways = {}
key = lambda at: (round(at[0]), round(at[1]))
for g in lines:
    for a, b in zip(g.coords, g.coords[1:]):
        for one, two in ((key(a), key(b)), (key(b), key(a))):
            ways.setdefault(one, []).append((math.dist(one, two), two))
light = (spots["light"][0] / 10, spots["light"][1] / 10)
start = min(ways, key=lambda k: math.dist(k, light))
best, came, queue = {start: 0}, {}, [(0, start)]
while queue:
    far, at = heapq.heappop(queue)
    for step, to in ways[at]:
        if far + step < best.get(to, math.inf):
            best[to], came[to] = far + step, at
            heapq.heappush(queue, (far + step, to))
at = max((k for k in best if math.hypot(*k) < REACH), key=lambda k: k[0] - k[1])  # Nanded lies to the north-east.
route = [at]
while at in came:
    at = came[at]
    route.append(at)
route = line([light, *route[::-1]])

OUT.mkdir(parents=True, exist_ok=True)
world = dict(reach=REACH, side=SIDE, buildings=buildings, trees=[round(v * 10) for tree in trees for v in tree], roads=roads, water=water, canals=canals, track=track, towers=towers, wires=wires, spots=spots, route=route)
(OUT / "world.json").write_text(json.dumps(world, separators=(",", ":")))
# Bright roofs and roads run into the ground of a picture with 10 m pixels. There the ground takes the colour of the open land beside it.
built = rasterize([g.buffer(9) for _, g in homes] + [g.buffer(p) for p, g in ((WIDTHS.get(p.get("class"), 3) + 4, g) for p, g in kinds["segment"])], ground.shape[1:], transform=grid(-SIDE, SIDE, SIDE, -SIDE, *ground.shape[1:]))
free = (built == 0) & (ground.sum(0) < 400)
land = np.zeros_like(ground)
for spread in (40, 14, 5):  # The nearest open land that there is enough of wins.
    much = gaussian_filter(free.astype("float32"), spread)
    near_by = np.stack([gaussian_filter(band * free, spread) for band in ground]) / np.maximum(much, 1e-4)
    land = np.where(much > 0.08, near_by, land)
ground = np.where(free, ground, land)
Image.fromarray(np.clip(ground.transpose(1, 2, 0), 0, 255).astype("uint8")).save(OUT / "ground.webp", quality=88)

assert there[-1].mean() > 5 * history[-1, 2][marks == 0].mean(), "The history does not lie on the footprints"
assert len(buildings) > 1000 and len(trees) > 500 and len(roads) > 50, "The data has changed: look at the cache folder"
print(len(buildings), "buildings,", len(trees), "trees,", len(roads), "roads,", len(towers), "towers,", len(wires), "wires,", len(water), "water,", len(canals), "canals,", len(track), "track,", len(route) // 2, "points on the way,", spots)
print("built by", {y: sum(b[1] <= i for b in buildings) for i, y in enumerate(YEARS)}, "heights", np.percentile([b[0] / 10 for b in buildings], [5, 50, 95, 100]))
print("presence", there.mean(1).round(2), (OUT / "world.json").stat().st_size // 1024, "kB")
