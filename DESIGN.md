# DESIGN.md — church attendance pipeline (agent guide)

Method, formulas and rationale: see `METHODOLOGY.md`. This file covers coding decisions only.

## Code style (most important)
- Simple, human-readable Python: plain functions, pandas/geopandas, no classes or frameworks.
- Short functions with a one-line docstring; constants at the top of each module.
- Validation = plain checks that print a readable report. No elaborate frameworks.
- Hand-maintained mappings live in CSVs, not in code.
- Don't add features beyond this doc; ask first.
- **Never edit the existing notebooks** in `brainstorm_and_understand_data/` (`congregation_integration.ipynb`, `religious_participation.ipynb`, `religious_adherence_analysis.ipynb`, `geojson_analysis.ipynb`). They are the user's exploration record.
- Edit `church_pipeline.ipynb` only when the user asks for a specific change in it; otherwise put changes in `church_pipeline.py` so the notebook picks them up.

## Layout
```
church_pipeline.py        # all pipeline functions, one section per step (~250 lines)
church_pipeline.ipynb     # NEW notebook: calls the functions, shows tables/maps
test_church_pipeline.py   # pytest, small hand-made fixtures
mappings/
  usrc_bodies.csv         # group_code, group_name, category, confidence, has_adherents, in_salt_lake, note (all 372 bodies)
  osm_tags.csv            # osm_key (denomination|religion|name_contains|name_exclude|name_any), osm_value, usrc_group_code OR category, confidence, note
  ces_writeins.csv        # ces_field (religpew_t|religpew_protestant_t), text_lower, category, confidence, note
  unmatched_sites.ipynb   # lists OSM sites no rule matches
datasets/                 # input data (CES, USRC, OSM); not edited
brainstorm_and_understand_data/  # user's exploration notebooks; never edit
outputs/                  # generated; git-ignored
```
- Category labels are CES answer labels, plus `Other Protestant` (CES `religpew_protestant == "Something else"`) and `No CES category` (uses overall ratio R).
- Read `group_code` as a string (codes like `081`, `A47`).
- An `osm_tags.csv` row with neither a code nor a category means "unmatched on purpose".
- `osm_tags.csv` matching order per site: (1) any `name_exclude` keyword in the name → excluded; (2) `denomination` exact match; (3) `religion` exact match, only if denomination is missing; (4) `name_contains` keywords, in file order, first match wins; (5) `name_any`: any site with a non-empty name → its category (catch-all). Name matching = lowercase substring. A missing name must become "" (not the string "nan"), or the catch-all would match unnamed sites. Keep specific keywords above generic ones when adding rows.
- Write-in matching = lowercase + strip, then exact match.
Pipeline steps below are sections of `church_pipeline.py`, each a few short functions. A `run(county)` function chains them.

## Setup
`python -m venv .venv && .venv/bin/pip install -r requirements.txt`. When adding a library, add it (pinned) to `requirements.txt`.

## Data facts
- **CES** (`datasets/CES25_Common.dta`): weight `commonweight`. Religion: `religpew`, Protestant family `religpew_protestant`, write-in `religpew_t`. Attendance: `pew_churatd`. Monthly+ = {"More than once a week", "Once a week", "Once or twice a month"}; drop "Don't know" and missing.
- **USRC** (`datasets/USRC_counties.csv`): the last two rows are a blank row and a `FIPS == "Total"` row. Drop both by value, not index. `Congregations` and `Adherents` contain commas; read with `low_memory=False`. Key = `Group Code`. A missing adherent count stays NaN, never 0.
- **OSM** (`datasets/utah_places_of_worship.geojson`): Salt Lake County only, 719 points. Denomination variants: `mormon`, `latter_day_saints` and `latter-day_saints` are all LDS. 97 have no `denomination`; use `religion` if it's non-Christian. Temples: `building == "temple"`.
- **Population constant:** 331,449,281 (2020 Census).

## Pipeline steps
1. **ces_rates**
   - Map respondents to categories: Protestants by family, Jehovah's Witnesses separate, write-ins via `ces_writeins.csv`.
   - Compute weighted M_c and W, and n per category.
   - Merge Protestant families with n < 30 into "Protestant".
   - Apply the spread factor k for "Something else", "Nothing in particular", Atheist, Agnostic and missing religion.
   - Output a table: category, n, share, monthly_rate, attenders.
2. **usrc**
   - Clean the file and join `usrc_bodies.csv`.
   - National adherents per category, summed over counties, using bodies with adherents only.
3. **ratios**
   - r_c per category. Bodies whose category has no CES match get the overall R.
   - County attenders per body = r_c × adherents.
4. **sites**
   - Exclude temples (`building == "temple"`) and sites matching `name_exclude` rows (transient chapels, Institute buildings, non-worship points).
   - Flag prison/jail/correctional sites, but keep them.
   - Match via `osm_tags.csv`. Generic tags get a family; assign those sites to the family's bodies in proportion to congregations not already covered by specifically tagged sites (fall back to all congregations if none are left), using largest remainder.
   - Every site gets a `match_status`.
5. **allocate**
   - For each body, spread K_g congregations over S_g sites as evenly as possible. Sort sites by OSM id so the result is reproducible.
   - If K_g < S_g, give one per site and flag it.
   - If S_g = 0, the body's attenders are unplaced.
   - Body attenders are rounded to whole people once (in `county_bodies`); `split_evenly` then splits them into whole numbers per congregation, so conservation is exact.
   - Congregation id = `{site_id}-{n}`.

## Outputs (`outputs/{county_slug}/`)
- `sites.geojson`: site_id, name, category, usrc_group_code, n_congregations, attenders (building total), attenders_per_congregation (average), match_status, match_rule, issues
- `congregations.csv`: congregation_id, site_id, usrc_group_code, attenders
- `unplaced.csv`: usrc_group_code, group_name, attenders, reason
- `category_ratios.csv`: category, n, monthly_rate, attenders_national, adherents_national, ratio
- `validation_report.txt`

## Validation (a `validate` section in `church_pipeline.py`; keep it simple)
- assert: placed + unplaced = county attenders per body (exact; whole numbers)
- assert: every category used has n ≥ 30
- list: unmatched OSM tags; USRC bodies without a category
- print: national attenders / adult population vs 1/3 (Pew)
- print: county attenders / county population vs CES (Salt Lake County 36.8%, Utah 41.6%). County population = adherents / "Adherents as % of Total Population" from USRC.
- print: attenders per congregation (min/median/max) per body
- print: prison sites with attenders and the reason

## Tests (pytest)
Use tiny hand-made DataFrames. Run `.venv/bin/python -m pytest -q`. Test:
- the spread factor k
- the n < 30 merge
- even congregation spreading, including K < S
- conservation of attenders
- USRC footer removal

## Out of scope for v1
Confidence intervals, sensitivity runs, pooled CES, RELTRAD, imputing bodies without adherent counts, web-verifying individual sites, counties other than Salt Lake, contact-edge generation.
