"""Image upload validation, EXIF GPS extraction, and privacy EXIF stripping."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO

from fastapi import HTTPException, status
from PIL import ExifTags, Image, ImageOps

ALLOWED_IMAGE_TYPES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}
MAX_IMAGE_BYTES = 10 * 1024 * 1024  # 10 MB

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
    import base64

    try:
        raw_audio = base64.b64decode(audio_base64.split(",")[-1], validate=True)
    except Exception:
        return None
    mime = (audio_mime_type or "audio/mp4").split(";")[0].strip().lower()
    if not raw_audio or _AUDIO_MIME_ALIASES.get(mime, mime) not in ALLOWED_AUDIO_TYPES:
        return None
    return raw_audio, normalize_audio_mime(audio_mime_type)

_GPS_TAG_ID = next((k for k, v in ExifTags.TAGS.items() if v == "GPSInfo"), 34853)


@dataclass(frozen=True)
class ProcessedImage:
    """Result of validating and optionally sanitizing an uploaded complaint photo."""

    data: bytes
    content_type: str
    extension: str
    exif_lat: float | None
    exif_lng: float | None
    exif_stripped: bool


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


def process_uploaded_image(
    raw_bytes: bytes,
    content_type: str | None,
    *,
    strip_exif: bool = False,
    webp_copy: bool = False,
) -> ProcessedImage:
    """Validate image bytes, optionally extract GPS EXIF, and strip EXIF when privacy requires."""
    ctype = (content_type or "").lower().strip()
    if ctype not in ALLOWED_IMAGE_TYPES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported image format. Allowed: JPEG, PNG, WebP.",
        )
    if len(raw_bytes) == 0 or len(raw_bytes) > MAX_IMAGE_BYTES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Image must be between 1 byte and 10 MB.",
        )

    try:
        img = Image.open(BytesIO(raw_bytes))
        if img.width * img.height > 20_000_000 or img.format not in {"JPEG", "PNG", "WEBP"}:
            raise ValueError("Unsupported format or dimensions")
        img.verify()
        img = Image.open(BytesIO(raw_bytes))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or corrupted image file.",
        ) from exc

    exif_lat, exif_lng = extract_exif_gps(img)

    if webp_copy:
        try:
            clean = ImageOps.exif_transpose(img)
            clean.thumbnail((2048, 2048), Image.Resampling.LANCZOS)
            clean = clean.convert("RGBA" if "A" in clean.getbands() else "RGB")
            clean.info.clear()
            output = BytesIO()
            clean.save(output, format="WEBP", quality=85, method=4)
            return ProcessedImage(data=output.getvalue(), content_type="image/webp", extension="webp",
                                  exif_lat=None, exif_lng=None, exif_stripped=True)
        except (OSError, ValueError):
            raise HTTPException(400, "Cannot process image") from None

    if strip_exif:
        # Re-encode pixel buffer cleanly with zero EXIF metadata retained
        clean = Image.new(img.mode if img.mode in ("RGB", "RGBA") else "RGB", img.size)
        clean.paste(img.convert(clean.mode))
        buf = BytesIO()
        fmt = "PNG" if ctype == "image/png" else ("WEBP" if ctype == "image/webp" else "JPEG")
        save_kwargs = {"format": fmt}
        if fmt == "JPEG":
            save_kwargs["quality"] = 90
        clean.save(buf, **save_kwargs)
        ext = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}[fmt]
        return ProcessedImage(
            data=buf.getvalue(),
            content_type=ctype,
            extension=ext,
            exif_lat=None,
            exif_lng=None,
            exif_stripped=True,
        )

    ext = "png" if ctype == "image/png" else ("webp" if ctype == "image/webp" else "jpg")
    return ProcessedImage(
        data=raw_bytes,
        content_type=ctype,
        extension=ext,
        exif_lat=exif_lat,
        exif_lng=exif_lng,
        exif_stripped=False,
    )
