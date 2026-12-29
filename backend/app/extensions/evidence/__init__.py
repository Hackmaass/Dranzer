"""Officer evidence checks. No image, coordinates or capture time goes into the review."""
from datetime import datetime
from hashlib import sha256
from io import BytesIO
from math import cos, hypot, radians

from PIL import Image, ImageChops, ImageFilter, ImageStat

from app.extensions import clock, store
from app.services import photo_proof
from app.services.media_service import fingerprint_of, same_picture


def _grey(raw):
    try:
        with Image.open(BytesIO(raw)) as image:
            image.thumbnail((640, 640))
            return image.convert("L")
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


def _unclear(image):
    if image is None or min(image.size) < 24 or ImageStat.Stat(image).mean[0] < 35:
        return True
    edges = image.filter(ImageFilter.FIND_EDGES).crop((1, 1, image.width-1, image.height-1))
    return ImageStat.Stat(edges).rms[0] < 6


def _crop(old, new):
    # Compare a grid of overlapping windows. A small thumbnail tolerates JPEG noise.
    old = old.resize((80, 80))
    target = new.resize((20, 20))
    if ImageStat.Stat(target).stddev[0] < 12:
        return False
    for size in range(48, 79, 2):
        for x in range(0, 81-size, 2):
            for y in range(0, 81-size, 2):
                patch = old.crop((x, y, x+size, y+size)).resize(target.size)
                delta = ImageChops.difference(patch, target)
                if ImageStat.Stat(delta).rms[0] < 8:
                    return True
    return False


def _time(value):
    try:
        dt = value if isinstance(value, datetime) else datetime.fromisoformat(value)
        return dt if dt.tzinfo else None
    except (TypeError, ValueError):
        return None


def _point(value):
    try:
        lat, lng = map(float, value)
        if abs(lat) <= 90 and abs(lng) <= 180:
            return lat, lng
    except (TypeError, ValueError):
        pass
    return None


def _context(case, taken_at, place, matched, suspicious, uncertain):
    filed, taken = _time(case.get("created_at")), _time(taken_at)
    if not filed or not taken:
        uncertain.append("The photo time cannot be checked.")
    elif taken < filed:
        suspicious.append("The photo predates the complaint.")
    else:
        matched.append("The photo time fits the case timeline.")
    origin = _point((case.get("geo_lat"), case.get("geo_lng")))
    point = _point(place)
    if not origin or not point or case.get("location_precision") != "EXACT_CIVIC":
        uncertain.append("The photo location cannot be checked.")
        return
    lat, lng = origin
    distance = 111195 * hypot(point[0]-lat, (point[1]-lng)*cos(radians(lat)))
    if distance > 300:
        suspicious.append("The reported photo location is over 300 metres from the case.")
    else:
        matched.append("The reported location is within 300 metres of the case.")


def review(repo, case, before: bytes, after: bytes, *, taken_at=None, place=None):
    """Pass the after photo's private capture time (with timezone) and (lat, lng), if known."""
    gid = case["grievance_id"]
    pair = sha256(sha256(before).digest() + sha256(after).digest()).hexdigest()
    key = f"{gid}|{pair}"
    saved = store.get(repo, "evidence", key)
    if saved:
        return saved["data"]
    matched, suspicious, uncertain = [], [], []
    old, new = _grey(before), _grey(after)
    _context(case, taken_at, place, matched, suspicious, uncertain)
    if _unclear(old) or _unclear(new):
        uncertain.append("Please provide clear, well-lit before and after photos.")
    else:
        seen = photo_proof.seen_before(repo, case, after)
        # The current attachment may already be indexed. Do not flag it as its own copy.
        if same_picture(fingerprint_of(before), fingerprint_of(after)):
            suspicious.append("The before and after photos look identical.")
        elif _crop(old, new):
            suspicious.append("The after photo looks like a crop of the before photo.")
        elif seen and seen != "It was sent for an earlier repair of this case.":
            suspicious.append("The photo resembles a previously submitted image.")
        else:
            matched.append("The images differ. No matching copy was found.")
    verdict = "needs_review" if suspicious else "more_evidence" if uncertain else "plausible"
    uncertain.append("Only a person can confirm that the reported problem was fixed.")
    data = dict(pair=pair, verdict=verdict, matched=matched, suspicious=suspicious,
                uncertain=uncertain, decision=None, reviewed_at=clock.now(repo).isoformat())
    store.put_once(repo, "evidence", key, data, grievance_id=gid)
    return store.get(repo, "evidence", key)["data"]


def decide(repo, gid, pair, officer_id, decision, reason):
    """The first officer decision for a pair survives concurrent requests and retries."""
    if decision not in {"accept", "reject", "request_more"} or not reason.strip():
        raise ValueError("Choose a decision and give a reason.")
    at = clock.now(repo).isoformat()

    def edit(data):
        if not data["decision"]:
            data["decision"] = dict(officer_id=officer_id, decision=decision, reason=reason.strip(), at=at)
        return data

    return store.change(repo, "evidence", f"{gid}|{pair}", edit)["data"]
