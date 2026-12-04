# Church Attendance per Congregation (Salt Lake County, Utah)

Estimates how many people attend each place of worship at least monthly, split into congregations (e.g., LDS wards). The result is a congregation layer for a synthetic social network of Utah, used in agent-based models of poverty and inequality.

In short: national attendance rates from the Cooperative Election Study (CES) are calibrated against U.S. Religion Census (USRC) adherent counts, applied to the county, and placed on OpenStreetMap (OSM) places of worship.

## Repository layout

| Path | What it is |
|---|---|
| `METHODOLOGY.md` | The research write-up: data sources, formulas, assumptions, validation, known weaknesses, and future work. Start here to understand *why* the pipeline does what it does. |
| `church_pipeline.py` | The whole pipeline in one file of plain functions: CES attendance rates → USRC ratios → county attenders per religious body → OSM site matching → congregations per site → validation report. `run(county, state)` runs every step. |
| `church_pipeline.ipynb` | Runs the pipeline and shows the results: validation report, national ratios, county bodies, an interactive map (attenders per congregation), problem sites, and unplaced attenders. |
| `mappings/` | Hand-maintained lookup tables that connect the datasets: USRC bodies → CES categories (`usrc_bodies.csv`), OSM tags and names → USRC bodies (`osm_tags.csv`), and CES write-in answers → categories (`ces_writeins.csv`). `unmatched_sites.ipynb` lists OSM sites no rule matches. |
| `datasets/` | Input data (not in the repo; see below). |
| `brainstorm_and_understand_data/` | Earlier exploration notebooks, kept as a record. |
| `outputs/` | Generated results per county (not in the repo). |
| `test_church_pipeline.py` | Small tests for the pipeline's core calculations. |
| `DESIGN.md` | Coding decisions and conventions for contributors. |

## Getting the data

Place these files in `datasets/`:

- `CES25_Common.dta`: CES 2025 Common Content, from the [Cooperative Election Study](https://cces.gov.harvard.edu/) (Harvard Dataverse).
- `USRC_counties.csv`: 2020 U.S. Religion Census county file, from [usreligioncensus.org](https://www.usreligioncensus.org/).
- `utah_places_of_worship.geojson`: OSM places of worship for Salt Lake County, exported as GeoJSON from [Overpass Turbo](https://overpass-turbo.eu/) with:

  ```
  [out:json];
  area["name"="Salt Lake County"]["border_type"="county"]->.a;
  nwr["amenity"="place_of_worship"](area.a);
  out center;
  ```

## Running it

```
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python church_pipeline.py        # writes outputs/salt_lake_county_utah/
.venv/bin/python -m pytest -q              # tests
```

Or open `church_pipeline.ipynb` and run all cells.

## Data credits

OSM data © OpenStreetMap contributors (ODbL). See `METHODOLOGY.md` for full references.
