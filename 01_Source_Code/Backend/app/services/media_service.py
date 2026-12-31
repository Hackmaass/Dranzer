"""Image upload validation, bounded streaming, EXIF GPS extraction, and mandatory sanitization."""

from __future__ import annotations

import base64
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from io import BytesIO
from pathlib import Path
import re
import uuid
import warnings

from fastapi import HTTPException, UploadFile, status
from PIL import ExifTags, Image, ImageOps

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
ALLOWED_PIL_FORMATS = {"JPEG", "PNG", "WEBP"}
_MIME_TO_PIL = {
    "image/jpeg": "JPEG",
    "image/jpg": "JPEG",
    "image/png": "PNG",
    "image/webp": "WEBP",
}
_PIL_TO_CANONICAL = {
    "JPEG": ("image/jpeg", "jpg"),
    "PNG": ("image/png", "png"),
    "WEBP": ("image/webp", "webp"),
}

ALLOWED_AUDIO_TYPES = {
    "audio/webm",
    "audio/mp4",
    "audio/mpeg",
    "audio/ogg",
    "audio/wav",
    "audio/aac",
    "audio/flac",
}
_AUDIO_MIME_ALIASES = {
    "audio/m4a": "audio/mp4",
    "audio/x-m4a": "audio/mp4",
    "audio/mp3": "audio/mpeg",
    "audio/x-wav": "audio/wav",
}


def normalize_audio_mime(audio_mime_type: str | None) -> str:
    """Strip codec parameters (e.g. ';codecs=opus') and normalize audio MIME types for Gemini."""
    base = (audio_mime_type or "").split(";", 1)[0].strip().lower()
    if not base:
        return "audio/mp4"
    mapped = _AUDIO_MIME_ALIASES.get(base, base)
    return mapped if mapped in ALLOWED_AUDIO_TYPES else "audio/mp4"


def decode_audio_payload(
    audio_base64: str | None,
    audio_mime_type: str | None,
) -> tuple[bytes, str] | None:
    """Decode base64 audio payload (with optional data URI prefix) and normalize its MIME."""
    if not audio_base64 or not audio_base64.strip():
        return None
    try:
        raw_audio = base64.b64decode(audio_base64.split(",")[-1], validate=False)
    except Exception:
        return None
    if not raw_audio:
        return None
    return raw_audio, normalize_audio_mime(audio_mime_type)


MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB
UPLOAD_CHUNK_BYTES = 64 * 1024  # 64 KiB
MAX_IMAGE_WIDTH = 8192
MAX_IMAGE_HEIGHT = 8192
MAX_IMAGE_PIXELS = 25_000_000

_OBJECT_KEY_RE = re.compile(r"^[0-9a-f]{32}\.(jpg|png|webp)$")
_LEGACY_OBJECT_KEY_RE = re.compile(r"^(?:[0-9a-f]{32}_[A-Za-z0-9._-]{1,128}|[0-9a-f]{32}\.(?:jpg|jpeg|png|webp))$")
_GPS_TAG_ID = next((k for k, v in ExifTags.TAGS.items() if v == "GPSInfo"), 34853)
_HTTP_413 = getattr(status, "HTTP_413_CONTENT_TOO_LARGE", 413)


@dataclass(frozen=True)
class ProcessedImage:
    """Validated and re-encoded attachment image with metadata stripped."""

    data: bytes
    content_type: str
    extension: str
    exif_stripped: bool
    # From a photo of a repair only: when and where it was taken. Private, see ``extensions.join``. Never in an answer or a log.
    taken_at: datetime | None = field(default=None, repr=False)
    place: tuple[float, float] | None = field(default=None, repr=False)


_SIDE = 24  # The fingerprint is the photo in grey, this many points wide and high.
_TONE = 8  # A point counts as different from this many of 255 steps on.
_MOST_DIFFERENT = 0.01  # A copy changes almost no point much. A repair changes a whole patch, even from the same spot.


def fingerprint_of(photo: bytes) -> str:
    """A tiny grey copy, to recognise the same photo again. Empty when it cannot be read."""
    try:
        with Image.open(BytesIO(photo)) as image:
            return base64.b64encode(image.convert("L").resize((_SIDE, _SIDE), Image.Resampling.BOX).tobytes()).decode()
    except Exception:
        return ""


def same_picture(first: str, second: str) -> bool:
    """Is it a copy, also when it was saved again, made smaller, darker, mirrored or turned? An almost empty picture never is."""
    try:
        a, b = base64.b64decode(first or ""), base64.b64decode(second or "")
    except ValueError:
        return False
    size = _SIDE * _SIDE
    if len(a) != size or len(b) != size:
        return False
    for _ in range(4):
        if _alike(a, b) or _alike(a, b"".join(b[row : row + _SIDE][::-1] for row in range(0, size, _SIDE))):
            return True
        b = b"".join(b[column::_SIDE][::-1] for column in range(_SIDE))  # A quarter turn.
    return False


def _alike(a: bytes, b: bytes) -> bool:
    size = len(a)
    mean_a, mean_b = sum(a) / size, sum(b) / size
    spread_a, spread_b = sum((x - mean_a) ** 2 for x in a), sum((y - mean_b) ** 2 for y in b)
    if min(spread_a, spread_b) < 100 * size:
        return False  # A plain wall or a dark photo looks like any other.
    light = sum((x - mean_a) * (y - mean_b) for x, y in zip(a, b)) / spread_b
    if not 0.5 < light < 2:
        return False
    different = sum(abs(x - mean_a - light * (y - mean_b)) > _TONE for x, y in zip(a, b))
    return different < _MOST_DIFFERENT * size


def generate_object_key(extension: str) -> str:
    """Generate a flat server-controlled storage key with an allowlisted extension."""
    ext = extension.lower().lstrip(".")
    if ext not in {"jpg", "png", "webp"}:
        raise ValueError(f"Unsupported canonical extension: {extension}")
    return f"{uuid.uuid4().hex}.{ext}"


def validate_object_key(object_key: str) -> str:
    """Strictly validate flat UUID.ext storage keys to eliminate traversal risks."""
    key = (object_key or "").strip()
    if not _OBJECT_KEY_RE.fullmatch(key):
        raise ValueError("Invalid media object key.")
    return key


def validate_legacy_object_key(legacy_key: str) -> str:
    """Strictly validate pre-WP-01C flat filenames (<uuid>_<name>) without traversal."""
    key = (legacy_key or "").strip()
    if not _LEGACY_OBJECT_KEY_RE.fullmatch(key) or ".." in key or "/" in key or "\\" in key:
        raise ValueError("Invalid legacy media object key.")
    return key


def parse_legacy_media_reference(
    raw_ref: str | None, *, expected_bucket: str
) -> tuple[str, str]:
    """Parse and strictly validate legacy /uploads/ or supabase:// references."""
    ref = (raw_ref or "").strip()
    if not ref or "\x00" in ref or "\\" in ref or ".." in ref:
        raise ValueError("Malformed legacy media reference.")
    if ref.startswith("/uploads/"):
        key = validate_legacy_object_key(ref.removeprefix("/uploads/"))
        return "local", key
    if ref.startswith("supabase://"):
        remainder = ref.removeprefix("supabase://")
        if remainder.count("/") != 1:
            raise ValueError("Malformed supabase legacy reference.")
        bucket, key = remainder.split("/", 1)
        if not expected_bucket or bucket != expected_bucket:
            raise ValueError("Unexpected storage bucket in legacy reference.")
        return "supabase", validate_legacy_object_key(key)
    raise ValueError("Unsupported legacy media reference scheme.")


def safe_local_attachment_path(
    object_key: str, *, root_dir: Path | None = None, allow_legacy: bool = False
) -> Path:
    """Resolve a validated object key strictly beneath the private uploads directory."""
    key = validate_legacy_object_key(object_key) if allow_legacy else validate_object_key(object_key)
    base = (root_dir or Path("uploads")).resolve()
    candidate = (base / key).resolve()
    candidate.relative_to(base)
    return candidate


def sniff_image_content_type(raw_bytes: bytes) -> str:
    """Detect canonical MIME type strictly from decoded image header magic."""
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image must be between 1 byte and 10 MB.",
        )
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw_bytes)) as probe:
                detected_format = (probe.format or "").upper()
    except Image.DecompressionBombError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image exceeds decompression safety limits.",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or corrupted image file.",
        ) from exc
    if detected_format not in ALLOWED_PIL_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image file content. Allowed: JPEG, PNG, WebP.",
        )
    return _PIL_TO_CANONICAL[detected_format][0]


async def read_bounded_upload(
    file: UploadFile,
    *,
    max_bytes: int = MAX_IMAGE_BYTES,
    chunk_size: int = UPLOAD_CHUNK_BYTES,
) -> bytes:
    """Stream uploaded file in chunks and reject before unbounded RAM buffering."""
    buf = bytearray()
    try:
        while True:
            chunk = await file.read(chunk_size)
            if not chunk:
                break
            if len(buf) + len(chunk) > max_bytes:
                raise HTTPException(
                    status_code=_HTTP_413,
                    detail=f"Image exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
                )
            buf.extend(chunk)
    finally:
        await file.close()
    if not buf:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image must be between 1 byte and 10 MB.",
        )
    return bytes(buf)


def _rational_to_float(val: object) -> float:
    try:
        return float(val)  # Pillow IFDRational supports float()
    except (TypeError, ValueError, ZeroDivisionError):
        if isinstance(val, tuple) and len(val) == 2 and val[1]:
            return float(val[0]) / float(val[1])
        return 0.0


def _dms_to_decimal(dms: tuple, ref: str) -> float | None:
    if not dms or len(dms) != 3:
        return None
    deg = _rational_to_float(dms[0])
    minutes = _rational_to_float(dms[1])
    seconds = _rational_to_float(dms[2])
    decimal = deg + minutes / 60.0 + seconds / 3600.0
    if ref in ("S", "W"):
        decimal = -decimal
    return round(decimal, 6)


def extract_exif_gps(image: Image.Image) -> tuple[float | None, float | None]:
    """Extract decimal GPS coordinates from PIL Image EXIF if present."""
    try:
        exif = image.getexif()
        if not exif:
            return None, None
        gps_ifd = exif.get_ifd(_GPS_TAG_ID) if hasattr(exif, "get_ifd") else exif.get(_GPS_TAG_ID)
        if not isinstance(gps_ifd, dict) or not gps_ifd:
            return None, None

        gps_named = {ExifTags.GPSTAGS.get(k, k): v for k, v in gps_ifd.items()}
        lat = _dms_to_decimal(gps_named.get("GPSLatitude"), str(gps_named.get("GPSLatitudeRef", "N")))
        lng = _dms_to_decimal(gps_named.get("GPSLongitude"), str(gps_named.get("GPSLongitudeRef", "E")))
        if lat is not None and lng is not None and -90.0 <= lat <= 90.0 and -180.0 <= lng <= 180.0:
            return lat, lng
    except Exception:
        return None, None
    return None, None


_INDIA = timezone(timedelta(hours=5, minutes=30))


def capture_details(raw: bytes) -> tuple[datetime | None, tuple[float, float] | None]:
    """When and where a photo was taken, if it says so. Without a time zone it is Indian time. A guess is never made."""
    try:
        with Image.open(BytesIO(raw)) as image:
            details = image.getexif().get_ifd(0x8769)
            lat, lng = extract_exif_gps(image)
    except Exception:
        return None, None
    place = (lat, lng) if lat is not None and lng is not None and (lat, lng) != (0, 0) else None
    try:
        taken = datetime.strptime(str(details[36867]).strip("\0 "), "%Y:%m:%d %H:%M:%S")
        zone = str(details.get(36881) or "").strip("\0 ")
        taken = datetime.fromisoformat(f"{taken.isoformat()}{zone}") if zone else taken
        return (taken if taken.tzinfo else taken.replace(tzinfo=_INDIA)).astimezone(timezone.utc), place
    except (KeyError, ValueError, OverflowError):
        return None, place


def with_capture_details(clean: ProcessedImage, raw: bytes) -> ProcessedImage:
    taken_at, place = capture_details(raw)
    return replace(clean, taken_at=taken_at, place=place)


def _check_dimensions(width: int, height: int) -> None:
    if width <= 0 or height <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid image dimensions.",
        )
    if width > MAX_IMAGE_WIDTH or height > MAX_IMAGE_HEIGHT or (width * height) > MAX_IMAGE_PIXELS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image dimensions exceed safety limits.",
        )


def process_uploaded_image(
    raw_bytes: bytes,
    content_type: str | None,
    *, webp_copy: bool = False,
) -> ProcessedImage:
    """Validate content, block bombs/spoofing, normalize orientation, and strip all metadata."""
    ctype = (content_type or "").split(";", 1)[0].lower().strip()
    if ctype not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image format. Allowed: JPEG, PNG, WebP.",
        )
    if len(raw_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image must be between 1 byte and 10 MB.",
        )
    if len(raw_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=_HTTP_413,
            detail="Image exceeds maximum allowed size of 10 MB.",
        )

    expected_format = _MIME_TO_PIL[ctype]

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw_bytes)) as probe:
                detected_format = (probe.format or "").upper()
                width, height = probe.size
                if detected_format not in ALLOWED_PIL_FORMATS:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Unsupported image file content. Allowed: JPEG, PNG, WebP.",
                    )
                if detected_format != expected_format:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="Image file bytes do not match declared content type.",
                    )
                _check_dimensions(width, height)
                probe.verify()

            with Image.open(BytesIO(raw_bytes)) as decoded:
                decoded.load()
                transposed = ImageOps.exif_transpose(decoded)
    except HTTPException:
        raise
    except Image.DecompressionBombError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image exceeds decompression safety limits.",
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or corrupted image file.",
        ) from exc

    _check_dimensions(*transposed.size)

    try:
        if webp_copy:
            transposed.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
            detected_format = "WEBP"
        canonical_mime, canonical_ext = _PIL_TO_CANONICAL[detected_format]
        has_alpha = transposed.mode in ("RGBA", "LA", "PA") or (
            transposed.mode == "P" and "transparency" in transposed.info
        )

        # Copy raw pixel buffers into fresh Images so EXIF/GPS/XMP/ICC/text chunks never carry over.
        if detected_format in {"PNG", "WEBP"} and has_alpha:
            rgba = transposed.convert("RGBA")
            clean = Image.frombytes("RGBA", rgba.size, rgba.tobytes())
        else:
            if has_alpha:
                rgba = transposed.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[3])
                clean = Image.frombytes("RGB", bg.size, bg.tobytes())
            else:
                rgb = transposed.convert("RGB")
                clean = Image.frombytes("RGB", rgb.size, rgb.tobytes())

        buf = BytesIO()
        if detected_format == "JPEG":
            clean.save(buf, format="JPEG", quality=90, optimize=True)
        elif detected_format == "PNG":
            clean.save(buf, format="PNG", optimize=True)
        else:
            clean.save(buf, format="WEBP", quality=90)

        sanitized_bytes = buf.getvalue()
        if len(sanitized_bytes) == 0 or len(sanitized_bytes) > MAX_IMAGE_BYTES:
            raise ValueError("Sanitized image size invalid.")

        # Defense in depth: confirm zero EXIF/GPS survives re-encoding; never return raw_bytes.
        with Image.open(BytesIO(sanitized_bytes)) as verified:
            verified.verify()
        with Image.open(BytesIO(sanitized_bytes)) as reopened:
            if dict(reopened.getexif()) or extract_exif_gps(reopened) != (None, None):
                raise ValueError("EXIF metadata survived sanitization.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Image privacy sanitization failed; original upload rejected.",
        ) from exc

    return ProcessedImage(
        data=sanitized_bytes,
        content_type=canonical_mime,
        extension=canonical_ext,
        exif_stripped=True,
    )
