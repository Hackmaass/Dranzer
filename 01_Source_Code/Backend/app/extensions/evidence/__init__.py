"""Officer evidence checks. No image, coordinates or capture time goes into the review."""
from datetime import datetime, timedelta, timezone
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


def _without_frame(raw):
    """The picture without plain bars or a plain frame around it, as a phone adds them to a screenshot."""
    image = _grey(raw)
    if image is None:
        return b""
    plain = Image.new("L", image.size, image.getpixel((0, 0)))
    box = ImageChops.difference(image, plain).point(lambda tone: 255 * (tone > 24)).getbbox()
    if not box or box == (0, 0, *image.size) or min(box[2]-box[0], box[3]-box[1]) < 24:
        return b""
    file = BytesIO()
    image.crop(box).save(file, "PNG")
    return file.getvalue()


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


_CLOCK_DRIFT = timedelta(minutes=10)
_TIME_FITS, _PLACE_FITS = "The photo time fits the case timeline.", "The reported location is within 300 metres of the case."


def _context(case, taken_at, place, now, matched, suspicious, uncertain):
    filed, taken = _time(case.get("created_at")), _time(taken_at)
    if not filed or not taken:
        uncertain.append("The photo time cannot be checked.")
    elif taken > now + _CLOCK_DRIFT:
        suspicious.append("The photo time is in the future. The clock of the camera may be wrong.")
    elif taken < filed:
        suspicious.append("The photo predates the complaint.")
    else:
        matched.append(_TIME_FITS)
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
        matched.append(_PLACE_FITS)


def _read(repo, photo):
    if isinstance(photo, bytes):
        return photo
    if not photo:
        return b""
    return repo.read_attachment_bytes(photo["storage_backend"], photo["object_key"]) or b""


def pair_id(before, after):
    return sha256(sha256(before).digest() + sha256(after).digest()).hexdigest()


def review(repo, case, before, after, *, taken_at=None, place=None):
    """Pass the after photo's private capture time (with timezone) and (lat, lng), if known."""
    gid = case["grievance_id"]
    before, after = _read(repo, before), _read(repo, after)
    pair = pair_id(before, after)
    key = f"{gid}|{pair}"
    saved = store.get(repo, "evidence", key)
    if saved:
        return _again(repo, key, case, taken_at, place) if taken_at or place else saved["data"]
    seen = photo_proof.seen_before(repo, case, after) if after else None
    if seen == "It was sent for an earlier repair of this case.":
        current = repo.get_grievance_media_attachment(gid, "after")
        if current and _read(repo, current) == after:
            # Ignore only the current indexed copy, never a second match.
            fp = fingerprint_of(after)
            seen = sum(same_picture(fp, row["fingerprint"]) for row in repo.list_photo_fingerprints()) > 1
    result = assess(case, before, after, taken_at, place, seen, clock.now(repo))
    data = dict(result, pair=pair, decision=None, reviewed_at=clock.now(repo).isoformat())
    store.put_once(repo, "evidence", key, data, grievance_id=gid)
    return store.get(repo, "evidence", key)["data"]


def _again(repo, key, case, taken_at, place):
    """The same two photos, sent with another time or place. A contradiction counts, and a better story never takes one away."""
    matched, suspicious, uncertain = [], [], []
    _context(case, taken_at, place, clock.now(repo), matched, suspicious, uncertain)

    def edit(data):
        new = [line for line in suspicious if line not in data["suspicious"]]
        if not new:
            return data
        old = {name: value for name, value in data.items() if name not in ("earlier", "pair")}
        fits = [_TIME_FITS if "time" in line or "predates" in line else _PLACE_FITS for line in new]
        accepted = data["decision"] and data["decision"]["decision"] == "accept"
        return dict(
            data, verdict="needs_review", holds=True, suspicious=[*data["suspicious"], *new],
            matched=[line for line in data["matched"] if line not in fits], reviewed_at=clock.now(repo).isoformat(),
            decision=None if accepted else data["decision"],  # It was accepted without knowing this.
            earlier=[*data.get("earlier", []), old],
        )

    return store.change(repo, "evidence", key, edit)["data"]


def assess(case, before, after, taken_at, place, seen, now=None):
    matched, suspicious, uncertain = [], [], []
    old, new = _grey(before), _grey(after)
    _context(case, taken_at, place, now or datetime.now(timezone.utc), matched, suspicious, uncertain)
    if _unclear(old) or _unclear(new):
        uncertain.append("Please provide clear, well-lit before and after photos.")
    else:
        if same_picture(fingerprint_of(before), fingerprint_of(after)):
            suspicious.append("The before and after photos look identical.")
        elif _crop(old, new):
            suspicious.append("The after photo looks like a crop of the before photo.")
        elif _crop(new, old) or same_picture(fingerprint_of(before), fingerprint_of(_without_frame(after))):
            suspicious.append("The after photo shows the before photo again, inside a frame or a screenshot.")
        else:
            matched.append("The images differ. No matching copy was found.")
    if seen and not _unclear(new):
        suspicious.append("The photo resembles a previously submitted image.")
        if matched and matched[-1].startswith("The images differ"):
            matched.pop()
    verdict = "needs_review" if suspicious else "more_evidence" if uncertain else "plausible"
    uncertain.append("Only a person can confirm that the reported problem was fixed.")
    # A doubt holds the case until a supervisor looked. An unclear picture proves nothing, but an officer can check on the spot.
    return dict(verdict=verdict, matched=matched, suspicious=suspicious, uncertain=uncertain, holds=bool(suspicious), unclear=_unclear(new))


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
