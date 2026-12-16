"""Offline tests for download_inputs.py (no network). Run: .venv/bin/python -m pytest -q"""
import json

import pandas as pd

import download_inputs as di


def test_format_count_keeps_missing_empty():
    assert di.format_count(1234567) == "1,234,567"
    assert di.format_count(3) == "3"
    assert di.format_count(float("nan")) == ""


def test_format_percent_rounds_halves_up_like_excel():
    assert di.format_percent(0.012496) == "1.25%"
    assert di.format_percent(0.33125) == "33.13%"
    assert di.format_percent(1) == "100.00%"
    assert di.format_percent(float("nan")) == ""


def test_usrc_county_table_formats_only_number_columns():
    sheet = pd.DataFrame({"FIPS": ["01001"], "Group Code": ["003"], "Congregations": [1375],
                          "Adherents": [None], "Adherents as % of Total Adherents": [0.0125],
                          "Adherents as % of Total Population": [None]})
    row = di.usrc_county_table(sheet).iloc[0]
    assert (row.FIPS, row["Group Code"]) == ("01001", "003")
    assert (row.Congregations, row.Adherents) == ("1,375", "")
    assert row["Adherents as % of Total Adherents"] == "1.25%"


def test_overpass_query_uses_fips_and_date():
    query = di.overpass_query("49035", "2026-11-09T21:19:10Z")
    assert '[date:"2026-11-09T21:19:10Z"]' in query
    assert '["nist:fips_code"="49035"]' in query
    assert "out center tags;" in query


def test_overpass_to_geojson_uses_centers_and_typed_ids():
    response = {"osm3s": {"copyright": "ODbL"}, "elements": [
        {"type": "way", "id": 5, "center": {"lat": 40.5, "lon": -111.9}, "tags": {"name": "B"}},
        {"type": "node", "id": 7, "lat": 40.6, "lon": -111.8, "tags": {"name": "A"}},
    ]}
    features = di.overpass_to_geojson(response)["features"]
    assert [f["id"] for f in features] == ["node/7", "way/5"]
    assert features[1]["geometry"]["coordinates"] == [-111.9, 40.5]
    assert features[0]["properties"] == {"@id": "node/7", "name": "A"}


def test_sha256_and_manifest_keep_skipped_entries(tmp_path, monkeypatch):
    path = tmp_path / "a.txt"
    path.write_text("abc")
    assert di.sha256(path) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

    (tmp_path / "inputs_manifest.json").write_text(json.dumps([{"file": "CES25_Common.dta"}]))
    monkeypatch.setattr(di, "download_osm", lambda out_dir, fips, date: {"file": "osm.geojson"})
    di.run(tmp_path, skip=("ces", "usrc"))
    files = [e["file"] for e in json.loads((tmp_path / "inputs_manifest.json").read_text())]
    assert files == ["CES25_Common.dta", "osm.geojson"]
