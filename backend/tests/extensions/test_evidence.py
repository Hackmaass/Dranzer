from io import BytesIO

from PIL import Image, ImageDraw, ImageFilter, ImageOps
import pytest

from app.extensions import evidence, store

CASE = dict(grievance_id="G-1", created_at="2026-02-01T00:00:00Z",
            geo_lat=19.15, geo_lng=77.3, location_precision="EXACT_CIVIC")
META = dict(taken_at="2026-02-02T00:00:00Z", place=(19.15, 77.3))


def road(seed=0):
    image = Image.new("L", (400, 300), 190)
    pen = ImageDraw.Draw(image)
    pen.polygon([(160, 65), (240, 65), (400, 300), (0, 300)], 103)
    for i in range(12):
        x, y = (i * 73 + seed * 43) % 380, (i * 37 + seed * 17) % 270
        pen.rectangle((x, y, x+18, y+26), 48+i*12)
    pen.ellipse((90+seed*9, 185, 150+seed*9, 228), 32)
    return image


def encode(image):
    buf = BytesIO()
    image.save(buf, "JPEG", quality=92)
    return buf.getvalue()


def check(repo, image, **meta):
    return evidence.review(repo, CASE, encode(road()), encode(image), **meta)


def test_copies_and_similar_roads(repo):
    original = road()
    copies = [original, original.resize((200, 150)), ImageOps.mirror(original)]
    for size in (.6, .75, .9):
        for x, y in [(0, 0), (.5, .5), (.31, .79), (1, 1)]:
            a, b = round(400*(1-size)*x), round(300*(1-size)*y)
            copies.append(original.crop((a, b, a+round(400*size), b+round(300*size))))
    for i, image in enumerate(copies):
        assert check(repo, image, **META)["verdict"] == "needs_review", i
    for i in range(1, 13):
        assert check(repo, road(i), **META)["verdict"] == "plausible", i


@pytest.mark.parametrize("image", [road(1).filter(ImageFilter.GaussianBlur(9)), Image.new("L", (300, 300), 8)])
def test_unclear(repo, image):
    assert check(repo, image, **META)["verdict"] == "more_evidence"


def test_private_hints_and_retries(repo):
    assert check(repo, road(1))["verdict"] == "more_evidence"
    for field, value in [("place", (20, 78)), ("taken_at", "2026-01-01T00:00:00Z")]:
        result = check(repo, road(2 if field == "place" else 3), **(META | {field: value}))
        assert result["verdict"] == "needs_review" and result["suspicious"]
    assert check(repo, road(1))["uncertain"]
    rows = store.find(repo, "evidence")
    assert len(rows) == 3 and "19.15" not in str(rows)


def test_officer_decision_survives_retries(repo):
    pair = check(repo, road(1), **META)["pair"]
    first = evidence.decide(repo, "G-1", pair, "staff-1", "accept", "Checked on site")
    again = evidence.decide(repo, "G-1", pair, "staff-2", "reject", "Second click")
    assert again == first == check(repo, road(1), **META)
    assert first["decision"]["reason"] == "Checked on site"

def test_foundation_attachment_inputs(repo, monkeypatch):
    monkeypatch.setattr(repo, "read_attachment_bytes", lambda backend, key: encode(road(int(key))))
    after = dict(storage_backend="memory", object_key="1")
    result = evidence.review(repo, CASE, None, after)
    assert result["verdict"] == "more_evidence"
    assert evidence.review(repo, CASE, after, after)["verdict"] == "needs_review"

