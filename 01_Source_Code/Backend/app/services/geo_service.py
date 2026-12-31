"""Taluka resolver and privacy-tiered coordinate coarsener."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import math
import re
import unicodedata

import httpx

from app.config import Settings
from app.services.ai_client import guarded
from app.services.district import DISTRICT

# Written instead of a guess when the person could not name the place. An officer has to ask.
PLACE_NOT_TOLD = "Only the taluka is known"
PLACE_ON_MAP = "The exact place is on the map"
NO_PLACE_NEEDED = "Only a question"
logger = logging.getLogger(__name__)
TALUKA_CENTROIDS = DISTRICT.centroids
NANDED_TALUKA_CENTROIDS = TALUKA_CENTROIDS  # Older name, still used by scripts and tests.
MAX_KM_FROM_TALUKA = DISTRICT.max_km_from_taluka

_CANONICAL_BY_LOWER = {
    unicodedata.normalize("NFC", spelling.casefold()): t.name
    for t in DISTRICT.talukas for spelling in (t.name, t.local_name, *t.also)
}


@dataclass(frozen=True)
class ResolvedGeo:
    """Resolved location metadata respecting identity_hiding precision rules."""

    taluka: str
    locality: str
    geo_lat: float | None
    geo_lng: float | None
    location_precision: str  # "EXACT_CIVIC", "TALUKA_CENTROID" or "UNKNOWN"


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Compute great-circle distance in kilometers between two GPS points."""
    r = 6371.0
    p1 = math.radians(lat1)
    p2 = math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def normalize_taluka(taluka: str | None) -> str | None:
    """Match a taluka name case-insensitively against the district's talukas."""
    if not taluka:
        return None
    cleaned = unicodedata.normalize("NFC", taluka.strip().casefold())
    if cleaned in _CANONICAL_BY_LOWER:
        return _CANONICAL_BY_LOWER[cleaned]
    places = {_CANONICAL_BY_LOWER.get(token) for token in re.split(r"[\s,./()–-]+", cleaned)} - {None}
    if len(places) > 1:
        places.discard(DISTRICT.english_name)
    return next(iter(places)) if len(places) == 1 else None


def find_taluka(taluka: str | None, lat: float | None, lng: float | None) -> str | None:
    """The named taluka, or the nearest one when only GPS is given. None means: ask the citizen."""
    if taluka and taluka.strip():
        return normalize_taluka(taluka)
    if lat is None or lng is None:
        return None
    nearest = nearest_taluka(lat, lng)
    inside = haversine_km(lat, lng, *TALUKA_CENTROIDS[nearest]) <= MAX_KM_FROM_TALUKA
    return nearest if inside else None


def local_coordinates(lat: float | None, lng: float | None) -> tuple[float | None, float | None]:
    """A phone that reports a place far from the district is wrong or pretending. The named place is used instead."""
    return (lat, lng) if find_taluka(None, lat, lng) else (None, None)


def area_name(settings: Settings, lat: float, lng: float, language: str) -> str | None:
    """The name Google Maps has for this spot, or None. Never call it for an anonymous or private case."""
    if not settings.has_google_maps:
        return None
    try:
        reply = guarded("google-maps", lambda: httpx.get(
            "https://maps.googleapis.com/maps/api/geocode/json",
            params={"latlng": f"{lat:.6f},{lng:.6f}", "language": language, "key": settings.google_maps_api_key.strip()},
            timeout=2.0,
        ).raise_for_status().json())
        parts = [part for result in reply.get("results", []) for part in result.get("address_components", [])]
        for kind in ("neighborhood", "sublocality_level_2", "sublocality_level_1", "sublocality", "locality"):
            name = next((str(part["long_name"]) for part in parts if kind in part.get("types", [])), "")
            if name:
                return name[:80]
    except Exception as exc:  # The message holds the address with the key, so only the type is logged.
        logger.warning("Google Maps did not name the place (%s)", type(exc).__name__)
    return None


def nearest_taluka(lat: float, lng: float) -> str:
    """Return the closest taluka centroid for a GPS coordinate pair."""
    best_name = ""
    best_dist = float("inf")
    for name, (clat, clng) in TALUKA_CENTROIDS.items():
        d = haversine_km(lat, lng, clat, clng)
        if d < best_dist:
            best_dist = d
            best_name = name
    return best_name


def resolve_location_with_privacy(
    *,
    taluka: str | None,
    locality: str | None,
    geo_lat: float | None,
    geo_lng: float | None,
    hide_identity: bool,
) -> ResolvedGeo:
    """Resolve taluka/locality and coarsen exact GPS when identity_hiding is enabled."""
    canonical_taluka = find_taluka(taluka, geo_lat, geo_lng)
    if not canonical_taluka:
        # Never guess a place. The citizen is asked for it before the complaint can be sent.
        return ResolvedGeo("", (locality or "").strip(), None, None, "UNKNOWN")

    clean_locality = (locality or "").strip() or f"{canonical_taluka} Town"
    centroid_lat, centroid_lng = TALUKA_CENTROIDS[canonical_taluka]

    if hide_identity:
        # Privacy invariant: never publish precise complainant GPS for sensitive/anonymous reports
        return ResolvedGeo(
            taluka=canonical_taluka,
            locality=clean_locality,
            geo_lat=centroid_lat,
            geo_lng=centroid_lng,
            location_precision="TALUKA_CENTROID",
        )

    if geo_lat is not None and geo_lng is not None:
        return ResolvedGeo(
            taluka=canonical_taluka,
            locality=clean_locality,
            geo_lat=round(float(geo_lat), 6),
            geo_lng=round(float(geo_lng), 6),
            location_precision="EXACT_CIVIC",
        )

    return ResolvedGeo(
        taluka=canonical_taluka,
        locality=clean_locality,
        geo_lat=centroid_lat,
        geo_lng=centroid_lng,
        location_precision="TALUKA_CENTROID",
    )
