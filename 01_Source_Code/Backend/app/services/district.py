"""The district this system serves. Everything comes from ``data/district.json``."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field

DISTRICT_FILE = Path(__file__).resolve().parents[3] / "Other_Files" / "data" / "district.json"
# The letters of Marathi and Hindi, for the inside of [...]. "।" ends a sentence and belongs to no word.
DEVANAGARI = "\u0900-\u0963\u0966-\u097f"


class DistrictName(BaseModel):
    en: str = Field(min_length=1)
    mr: str = Field(min_length=1)
    hi: str = Field(min_length=1)


class Taluka(BaseModel):
    name: str = Field(min_length=1)
    local_name: str = Field(min_length=1)
    also: list[str] = Field(default_factory=list, exclude=True)  # Other ways people write it.
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class District(BaseModel):
    name: DistrictName
    state: str = Field(min_length=1)
    map_center: tuple[float, float]
    max_km_from_taluka: float = Field(gt=0)  # A GPS point further from every taluka centre is outside.
    talukas: list[Taluka] = Field(min_length=1)

    @property
    def english_name(self) -> str:
        return self.name.en

    @property
    def centroids(self) -> dict[str, tuple[float, float]]:
        return {t.name: (t.lat, t.lng) for t in self.talukas}


def load_district(path: Path = DISTRICT_FILE) -> District:
    """A missing or broken file stops the start, so no complaint is ever sent to the wrong place."""
    return District.model_validate_json(path.read_text(encoding="utf-8"))


DISTRICT = load_district()
