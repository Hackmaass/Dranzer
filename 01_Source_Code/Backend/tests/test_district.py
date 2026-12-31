"""One settings file holds the district's names, talukas and coordinates."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import re

import pytest

from app.services import district
from app.services.geo_service import find_taluka

ROOT = Path(__file__).resolve().parents[2]


def test_the_app_and_dashboard_can_read_the_district(client):
    body = client.get("/api/district").json()
    assert body["name"] == {"en": "Nanded", "mr": "नांदेड जिल्हा", "hi": "नांदेड़ ज़िला"}
    assert len(body["talukas"]) == 16
    assert body["talukas"][0] == {"name": "Nanded", "local_name": "नांदेड", "lat": 19.1383, "lng": 77.321}


def test_every_place_in_the_official_data_is_in_the_settings():
    with open(ROOT / "Other_Files" / "data" / "mock_grievance_history.csv", encoding="utf-8-sig") as f:
        used = {row["broad_location_taluka"] for row in csv.DictReader(f)}
    assert used <= set(district.DISTRICT.centroids)


def test_a_different_file_gives_a_different_district(tmp_path):
    raw = json.loads((ROOT / "Other_Files" / "data" / "district.json").read_text(encoding="utf-8"))
    raw["name"]["en"] = "Testpur"
    raw["talukas"] = [{"name": "Alpha", "local_name": "अल्फा", "lat": 10.0, "lng": 70.0}]
    path = tmp_path / "district.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    other = district.load_district(path)
    assert other.english_name == "Testpur" and other.centroids == {"Alpha": (10.0, 70.0)}


@pytest.mark.parametrize("change", [{"talukas": []}, {"name": {}}, {"talukas": [{"name": "A", "local_name": "A", "lat": 999, "lng": 1}]}])
def test_a_broken_file_stops_the_start(tmp_path, change):
    raw = json.loads((ROOT / "Other_Files" / "data" / "district.json").read_text(encoding="utf-8")) | change
    path = tmp_path / "district.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    with pytest.raises(ValueError):
        district.load_district(path)


def test_places_still_resolve():
    assert find_taluka("bhokar", None, None) == "Bhokar"
    assert find_taluka(None, 19.14, 77.32) == "Nanded"
    assert find_taluka(None, 18.52, 73.85) is None, "Pune is outside the district"


def test_no_taluka_list_or_centre_is_repeated_in_the_code():
    rare = re.compile(r"Himayatnagar|Dharmabad|हिमायतनगर|19\.1383")
    folders = [ROOT / "Backend" / "app", ROOT / "Frontend" / "admin-web" / "src", ROOT / "Frontend" / "citizen-app" / "src"]
    files = [p for f in folders for p in f.rglob("*") if p.suffix in {".py", ".ts", ".tsx"}]
    assert len(files) > 60
    assert [p.name for p in files if rare.search(p.read_text(encoding="utf-8"))] == []
