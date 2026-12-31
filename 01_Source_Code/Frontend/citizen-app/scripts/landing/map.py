"""Draws the map of the front page from open data: public/landing/map.json (lines, towns, sample complaints) and relief.webp (the hills).

    python -m uv run --no-project --with numpy --with pillow --with scipy --with shapely --with networkx python scripts/landing/map.py <cache folder>

Borders, rivers and roads: OpenStreetMap contributors, ODbL. Hills: NASA SRTM, from the open Terrain Tiles on AWS.
The complaints are the made-up ones of data/mock_grievance_history.csv. Answers are kept in the cache folder, so a second run asks nobody.
"""
import csv, io, json, math, random, sys, urllib.parse, urllib.request
from collections import Counter, defaultdict
from pathlib import Path

import networkx as nx
import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates
from shapely import contains_xy
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import linemerge, polygonize, unary_union

HERE = Path(__file__).resolve()
APP, DATA = HERE.parents[2], HERE.parents[4] / "Other_Files" / "data"
CACHE = Path(sys.argv[1])
AREA = "area(3601991143)->.a;"  # Nanded district
ASK = {
    "talukas": 'rel(1991143)->.d;(.d;rel(area.a)["boundary"="administrative"]["admin_level"="6"];);out geom;',
    "water": '(way(area.a)["waterway"="river"];rel(area.a)["natural"="water"];way(area.a)["natural"="water"]["name"];);out geom;',
    "roads": 'way(area.a)["highway"~"^(motorway|trunk|primary|secondary)$"];out geom;',
}
LAT, LNG = 19.095, 77.65  # the middle of the map
UNIT = 10 / 1.67  # ten units from south to north
COS = math.cos(math.radians(LAT))
HALF = (4.65, 5.6)  # half the picture, in units
GRID = (800, round(800 * HALF[1] / HALF[0]))
REACH = 0.6  # how far the distance to the border is known, in units


def get(name, url, body=None):
    file = CACHE / name
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        with urllib.request.urlopen(urllib.request.Request(url, body, {"User-Agent": "map-bake/1.0"}), timeout=120) as answer:
            file.write_bytes(answer.read())
    return file.read_bytes()


def osm(name):
    query = f"[out:json][timeout:90];{AREA}{ASK[name]}"
    return json.loads(get(f"{name}.json", "https://overpass-api.de/api/interpreter", urllib.parse.urlencode({"data": query}).encode()))["elements"]


def flat(lat, lng):
    return ((lng - LNG) * COS * UNIT, -(lat - LAT) * UNIT)


def line(points):
    return LineString([flat(p["lat"], p["lon"]) for p in points])


def shape(item):
    """The area of a relation or a closed way."""
    if item["type"] == "way":
        return Polygon(line(item["geometry"]).coords).buffer(0)
    ways = {role: [line(m["geometry"]) for m in item["members"] if m.get("geometry") and len(m["geometry"]) > 1 and (m.get("role") or "outer") == role] for role in ("outer", "inner")}
    area = unary_union(list(polygonize(unary_union(ways["outer"]))))
    return area.difference(unary_union(list(polygonize(unary_union(ways["inner"]))))) if ways["inner"] else area


def lines(thing):
    """Whatever shapely gives back, as single lines."""
    if thing.is_empty:
        return []
    thing = linemerge(thing) if thing.geom_type == "MultiLineString" else thing
    return [g for g in getattr(thing, "geoms", [thing]) if g.geom_type == "LineString"]


def pack(path, fine=0.006):
    """Thousandths of a unit, one flat list: x, z, x, z."""
    return [round(v * 1000) for p in path.simplify(fine).coords for v in p[:2]]


def largest(area):
    return max(getattr(area, "geoms", [area]), key=lambda g: g.area)


# Borders
parts = osm("talukas")
district = largest(shape(next(p for p in parts if p["id"] == 1991143)))
talukas = [shape(p) for p in parts if p["id"] != 1991143]
inner = unary_union([t.boundary for t in talukas]).difference(district.boundary.buffer(0.02))

# Water
rivers, lakes = [], []
keep = district.buffer(0.004)
named = defaultdict(list)
for item in osm("water"):
    tags = item["tags"]
    if tags.get("waterway") == "river":
        named[tags.get("name:en") or tags.get("name") or ""].append(line(item["geometry"]).intersection(keep))
    else:
        area = shape(item).intersection(district)
        lakes += [g for g in getattr(area, "geoms", [area]) if g.geom_type == "Polygon" and g.area > 0.0012]
WIDTH = {"Godavari": 5, "Penganga": 3, "Manjira": 3, "Manar": 2, "Lendi": 2, "Asana": 2}
for name, found in named.items():
    rivers += [[WIDTH.get(name, 1), pack(g)] for f in found for g in lines(f) if g.length > 0.12]

# Roads, and the way from the office in Nanded to Kinwat
net, roads = nx.Graph(), []
for way in osm("roads"):
    points = [flat(p["lat"], p["lon"]) for p in way["geometry"]]
    for a, b, p, q in zip(way["nodes"], way["nodes"][1:], points, points[1:]):
        net.add_node(a, at=p), net.add_node(b, at=q)
        net.add_edge(a, b, weight=math.dist(p, q) * (1 if way["tags"]["highway"] == "trunk" else 1.35))
    if way["tags"]["highway"] in ("trunk", "primary"):
        roads.append(LineString(points))
district_data = json.loads((DATA / "district.json").read_text(encoding="utf-8"))
places = district_data["talukas"]
at = {p["name"]: flat(p["lat"], p["lng"]) for p in places}
net = net.subgraph(max(nx.connected_components(net), key=len))
near = lambda town: min(net.nodes, key=lambda n: math.dist(net.nodes[n]["at"], at[town]))
route = LineString([net.nodes[n]["at"] for n in nx.shortest_path(net, near("Nanded"), near("Kinwat"), "weight")])
roads = [g for g in lines(unary_union(roads).simplify(0.01).intersection(district)) if g.length > 0.1]

# The hills: height in red and green, distance to the border in blue
W, H = GRID
xs, zs = np.linspace(-HALF[0], HALF[0], W), np.linspace(-HALF[1], HALF[1], H)
lng, lat = np.meshgrid(xs / COS / UNIT + LNG, -zs / UNIT + LAT)
zoom = 10
tx = (lng + 180) / 360 * 2**zoom
ty = (1 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) / 2 * 2**zoom
x0, y0, x1, y1 = int(tx.min()), int(ty.min()), int(tx.max()) + 1, int(ty.max()) + 1
quilt = np.zeros(((y1 - y0) * 256, (x1 - x0) * 256))
for x in range(x0, x1):
    for y in range(y0, y1):
        tile = np.asarray(Image.open(io.BytesIO(get(f"tiles/{x}-{y}.png", f"https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{zoom}/{x}/{y}.png"))).convert("RGB")).astype(float)
        quilt[(y - y0) * 256 : (y - y0 + 1) * 256, (x - x0) * 256 : (x - x0 + 1) * 256] = tile[..., 0] * 256 + tile[..., 1] + tile[..., 2] / 256 - 32768
height = gaussian_filter(map_coordinates(quilt, [(ty - y0) * 256 - 0.5, (tx - x0) * 256 - 0.5], order=1, mode="nearest"), 1.3)
gx, gz = np.meshgrid(xs, zs)
inside = contains_xy(district, gx, gz)
step = xs[1] - xs[0]
away = (distance_transform_edt(inside) - distance_transform_edt(~inside)) * step
low, high = np.percentile(height[inside], [0.05, 99.97])
level = np.clip((height - low) / (high - low), 0, 1)
level[away < -0.12] = 0
twelve = np.round(level * 4095).astype(int)
blue = np.round(np.clip(away / REACH, -1, 1) * 127 + 128).astype(int)
out = APP / "public" / "landing"
Image.fromarray(np.dstack([twelve >> 4, (twelve & 15) * 17, blue]).astype(np.uint8)).save(out / "relief.webp", lossless=True, quality=100, method=6)

# The sample complaints, near the town of their taluka
KIND = {"C004": "water", "C009": "light", "C001": "road", "C006": "garbage", "C008": "drain", "C010": "power"}
STATE = {"Submitted": 0, "In Progress": 1, "Resolved": 2, "Closed": 2}
home = {name: min(talukas, key=lambda t: t.distance(Point(p))) for name, p in at.items()}
dice, dots = random.Random(4), []
for row in csv.DictReader((DATA / "mock_grievance_history.csv").open(encoding="utf-8-sig")):
    town = row["broad_location_taluka"]
    area = home[town].intersection(district).buffer(-0.05)
    while True:
        spread = dice.choice((0.12, 0.3, 0.5))
        x, z = dice.gauss(at[town][0], spread), dice.gauss(at[town][1], spread)
        if area.contains(Point(x, z)):
            break
    dots.append([round(x * 1000), round(z * 1000), STATE[row["status"]], KIND.get(row["category_id"], "")])

result = {
    "half": HALF, "reach": REACH, "metres": [round(low), round(high)],
    "border": pack(LineString(district.exterior.coords), 0.004),
    "talukas": [pack(g) for g in lines(inner) if g.length > 0.03],
    "rivers": rivers, "lakes": [pack(LineString(g.exterior.coords)) for g in lakes],
    "roads": [pack(g, 0.01) for g in roads], "route": pack(route, 0.004),
    "labels": district_data["map_labels"],
    "towns": {p["name"]: {"en": p["name"], "mr": p["local_name"], "at": [round(v * 1000) for v in at[p["name"]]]} for p in places},
    "dots": dots,
}
(out / "map.json").write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print({k: len(v) for k, v in result.items() if hasattr(v, "__len__")}, "route", round(route.length * 111.2 / UNIT), "km", (low, high), Counter(d[2] for d in dots))
print({f.name: f.stat().st_size for f in (out / "relief.webp", out / "map.json")})
