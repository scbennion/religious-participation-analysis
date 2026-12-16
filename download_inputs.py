"""Download the pipeline's three inputs into datasets/ (or another folder).

  1. CES 2025 Common Content (.dta)        Harvard Dataverse API
  2. USRC 2020 county-by-group table (.csv) usreligioncensus.org Excel file
  3. OSM places of worship (.geojson)       Overpass API, map as of a fixed date

Every download is recorded in inputs_manifest.json (source, date, SHA-256), so a
result can be traced to the exact files it used. Run:

  .venv/bin/python download_inputs.py                       # Salt Lake County, OSM_DATE
  .venv/bin/python download_inputs.py --county-fips 49035 --osm-date 2026-01-01T00:00:00Z \
      --output-dir some/folder

The USRC file is copyrighted (ASARB): download it for your own use; don't commit or share it.
"""
import argparse
import hashlib
import json
import time
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).parent
DATA = ROOT / "datasets"

# CES 2025 Common Content, version 1 (CC0). format=original returns the .dta file.
CES_DOI = "doi:10.7910/DVN/DFUGJR"
CES_FILE_ID = 13600926
CES_URL = f"https://dataverse.harvard.edu/api/access/datafile/{CES_FILE_ID}?format=original"
CES_FILENAME = "CES25_Common.dta"

# USRC 2020 group detail; the county sheet has the columns of USRC_counties.csv.
USRC_URL = "https://www.usreligioncensus.org/sites/default/files/2023-06/2020_USRC_Group_Detail.xlsx"
USRC_SHEET = "2020 Group by County"
USRC_FILENAME = "USRC_counties.csv"
USRC_COUNT_COLUMNS = ["Congregations", "Adherents"]
USRC_PERCENT_COLUMNS = ["Adherents as % of Total Adherents", "Adherents as % of Total Population"]

# OSM: the map as it was at this moment (Overpass "date" setting). This is the
# timestamp of the 2026-11-09 Salt Lake County export the current outputs use.
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
OSM_DATE = "2026-11-09T21:19:10Z"
DEFAULT_COUNTY_FIPS = "49035"
OVERPASS_TRIES = 6           # waits 30, 60, 120, ... seconds between tries when busy
USER_AGENT = "church-attendance-research/0.1"


# ---------------------------------------------------------------- helpers

def sha256(path):
    """SHA-256 of a file, read in chunks."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url, path):
    """Stream url to path; write to .part first so a failed download leaves nothing."""
    part = Path(f"{path}.part")
    with requests.get(url, stream=True, timeout=120, headers={"User-Agent": USER_AGENT}) as r:
        r.raise_for_status()
        with open(part, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    part.replace(path)


def record(path, source, **details):
    """Manifest entry for one downloaded file."""
    return {"file": Path(path).name, "source": source, "sha256": sha256(path),
            "bytes": Path(path).stat().st_size,
            "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **details}


# ---------------------------------------------------------------- 1. CES

def download_ces(out_dir):
    """CES 2025 Common Content as the original Stata file."""
    path = out_dir / CES_FILENAME
    download(CES_URL, path)
    return record(path, CES_URL, doi=CES_DOI, version="1", license="CC0 1.0")


# ---------------------------------------------------------------- 2. USRC

def format_count(value):
    """1234 -> "1,234"; missing stays empty (never 0)."""
    return "" if pd.isna(value) else f"{int(value):,}"


def format_percent(value):
    """0.012496 -> "1.25%"; halves round up, as Excel does (0.33125 -> "33.13%"); missing stays empty."""
    if pd.isna(value):
        return ""
    percent = Decimal(str(value)) * 100
    return f"{percent.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)}%"


def usrc_county_table(sheet):
    """Write the Excel county sheet as text, the way USRC_counties.csv stores it."""
    table = sheet.copy()
    for col in USRC_COUNT_COLUMNS:
        table[col] = pd.to_numeric(table[col], errors="coerce").map(format_count)
    for col in USRC_PERCENT_COLUMNS:
        table[col] = pd.to_numeric(table[col], errors="coerce").map(format_percent)
    return table


def download_usrc(out_dir):
    """USRC Excel file -> county CSV (the Excel file is kept beside it)."""
    xlsx = out_dir / Path(USRC_URL).name
    download(USRC_URL, xlsx)
    sheet = pd.read_excel(xlsx, sheet_name=USRC_SHEET, dtype={"FIPS": str, "Group Code": str})
    path = out_dir / USRC_FILENAME
    # Excel's CSV layout (Windows line endings, no final newline), so the result can be
    # checked byte for byte against a CSV saved from Excel.
    text = usrc_county_table(sheet).to_csv(index=False, lineterminator="\r\n")
    path.write_bytes(text.removesuffix("\r\n").encode("utf-8"))
    return [record(xlsx, USRC_URL, license="Copyright ASARB; do not redistribute"),
            record(path, f"{xlsx.name}, sheet '{USRC_SHEET}'")]


# ---------------------------------------------------------------- 3. OSM

def overpass_query(county_fips, osm_date):
    """Places of worship inside a county (found by its FIPS code), as of osm_date."""
    return (f'[out:json][timeout:180][date:"{osm_date}"];'
            f'relation["boundary"="administrative"]["admin_level"="6"]["nist:fips_code"="{county_fips}"];'
            f'map_to_area->.county;'
            f'nwr["amenity"="place_of_worship"](area.county);'
            f'out center tags;')


def run_overpass(query):
    """POST a query; on "busy" answers wait and retry, doubling the wait."""
    wait = 30
    for attempt in range(1, OVERPASS_TRIES + 1):
        r = requests.post(OVERPASS_URL, data={"data": query}, timeout=300,
                          headers={"User-Agent": USER_AGENT})
        if r.status_code == 200 and r.text.lstrip().startswith("{"):
            return r.json()
        if attempt == OVERPASS_TRIES:
            r.raise_for_status()
            raise RuntimeError(f"Overpass gave no data: {r.text[:200]}")
        print(f"Overpass busy (HTTP {r.status_code}); retrying in {wait} s")
        time.sleep(wait)
        wait *= 2


def overpass_to_geojson(response):
    """Overpass JSON -> GeoJSON points, laid out like an overpass-turbo export.

    Ways and relations use their center. Feature id is "node/1", "way/2", "relation/3".
    """
    features = []
    for element in response["elements"]:
        if element["type"] == "node":
            lon, lat = element["lon"], element["lat"]
        else:
            lon, lat = element["center"]["lon"], element["center"]["lat"]
        osm_id = f"{element['type']}/{element['id']}"
        features.append({"type": "Feature", "id": osm_id,
                         "properties": {"@id": osm_id, **element.get("tags", {})},
                         "geometry": {"type": "Point", "coordinates": [lon, lat]}})
    features.sort(key=lambda f: f["id"])
    return {"type": "FeatureCollection", "generator": response.get("generator", "Overpass API"),
            "copyright": response["osm3s"]["copyright"], "osm_date": None, "features": features}


def download_osm(out_dir, county_fips, osm_date):
    """One county's places of worship as of osm_date."""
    response = run_overpass(overpass_query(county_fips, osm_date))
    geojson = overpass_to_geojson(response)
    geojson["osm_date"] = osm_date
    path = out_dir / f"osm_places_of_worship_{county_fips}_{osm_date[:10]}.geojson"
    path.write_text(json.dumps(geojson, indent=1, ensure_ascii=False))
    return record(path, OVERPASS_URL, county_fips=county_fips, osm_date=osm_date,
                  features=len(geojson["features"]), license="ODbL, © OpenStreetMap contributors")


# ---------------------------------------------------------------- run

def run(out_dir=DATA, county_fips=DEFAULT_COUNTY_FIPS, osm_date=OSM_DATE, skip=()):
    """Download the inputs and write inputs_manifest.json beside them."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    if "ces" not in skip:
        manifest.append(download_ces(out_dir))
    if "usrc" not in skip:
        manifest.extend(download_usrc(out_dir))
    if "osm" not in skip:
        manifest.append(download_osm(out_dir, county_fips, osm_date))
    # Keep entries for files this run skipped; replace the ones it downloaded again.
    manifest_path = out_dir / "inputs_manifest.json"
    earlier = json.loads(manifest_path.read_text()) if manifest_path.exists() else []
    updated = {entry["file"] for entry in manifest}
    kept = [entry for entry in earlier if entry["file"] not in updated]
    manifest_path.write_text(json.dumps(kept + manifest, indent=1) + "\n")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--output-dir", default=DATA, help="folder to write to (default: datasets/)")
    parser.add_argument("--county-fips", default=DEFAULT_COUNTY_FIPS, help="5-digit county FIPS code")
    parser.add_argument("--osm-date", default=OSM_DATE, help="OSM map date, e.g. 2026-01-01T00:00:00Z")
    parser.add_argument("--skip", nargs="*", default=[], choices=["ces", "usrc", "osm"])
    args = parser.parse_args()
    for entry in run(args.output_dir, args.county_fips, args.osm_date, args.skip):
        print(f"{entry['file']}: {entry['bytes']:,} bytes, sha256 {entry['sha256'][:12]}…")
