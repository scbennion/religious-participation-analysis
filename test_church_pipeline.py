"""Small tests with hand-made data. Run: .venv/bin/python -m pytest -q"""
import numpy as np
import pandas as pd

import church_pipeline as cp


def test_spread_factor():
    assert cp.spread_factor(80, 20) == 1.25


def test_small_family_merge_only_merges_protestant_families():
    category = pd.Series(["Reformed"] * 10 + ["Baptist"] * 40 + ["Mormon"] * 5)
    assert cp.small_family_merges(category) == {"Reformed": cp.PROTESTANT}


def test_ces_categories():
    ces = pd.DataFrame({
        "religpew": ["Protestant", "Protestant", "Something else", "Something else",
                     "Nothing in particular", "Atheist", "Mormon"],
        "religpew_protestant": ["Baptist", "Something else", None, None, None, None, None],
        "religpew_protestant_t": [None, "Nazarene", None, None, None, None, None],
        "religpew_t": [None, None, " Christian ", "pagan", None, None, None],
    })
    writeins = pd.DataFrame({
        "ces_field": ["religpew_t", "religpew_protestant_t"],
        "text_lower": ["christian", "nazarene"],
        "category": ["Nondenominational or Independent Church", "Holiness"],
    })
    assert cp.ces_categories(ces, writeins).tolist() == [
        "Baptist", "Holiness", "Nondenominational or Independent Church",
        cp.SPREAD, cp.SPREAD, cp.SPREAD, "Mormon"]  # atheists who attend are spread, not dropped


def test_attendance_table_spreads_and_scales():
    ces = pd.DataFrame({"commonweight": [1.0, 1.0, 1.0, 1.0],
                        "monthly": [True, False, True, True]})
    category = pd.Series(["Baptist", "Baptist", "Mormon", cp.SPREAD])
    table, k, share = cp.attendance_table(ces, category)
    assert k == 1.5                      # (1 + 1 + 1 spread) / (1 + 1)
    assert share == 0.75
    baptist = table.set_index("category").loc["Baptist"]
    assert baptist.monthly_rate == 0.5
    assert np.isclose(baptist.attenders_national, 1.5 * 1 / 4 * cp.US_POPULATION_2020)


def test_clean_usrc_drops_footer_and_parses_numbers():
    usrc = pd.DataFrame({"FIPS": ["49035", None, "Total"],
                         "Congregations": ["1,375", None, "355,998"],
                         "Adherents": ["609,125", None, "161,009,516"]})
    cleaned = cp.clean_usrc(usrc)
    assert len(cleaned) == 1
    assert cleaned.Adherents.iloc[0] == 609125


def test_spread_congregations():
    assert cp.spread_congregations(10, 3) == [4, 3, 3]
    assert sum(cp.spread_congregations(1375, 497)) == 1375
    assert cp.spread_congregations(2, 5) == [1] * 5     # fewer congregations than sites
    assert cp.spread_congregations(0, 2) == [1, 1]


def test_split_evenly_keeps_whole_numbers():
    assert cp.split_evenly(10, 3) == [4, 3, 3]
    assert sum(cp.split_evenly(260_000, 1375)) == 260_000


def test_largest_remainder():
    assert cp.largest_remainder(5, [3, 1, 1]).tolist() == [3, 1, 1]
    assert cp.largest_remainder(2, [1, 1, 1]).sum() == 2


def test_allocate_conserves_attenders():
    bodies = pd.DataFrame({"group_code": ["A", "B"], "group_name": ["Body A", "Body B"],
                           "congregations": [5, 1], "attenders": [101, 40]})
    sites = pd.DataFrame({"site_id": ["s1", "s2"], "match_status": ["matched", "matched"],
                          "group_code": ["A", "A"]})
    congregations, unplaced = cp.allocate(sites, bodies)
    assert len(congregations) == 5
    assert congregations.attenders.tolist() == [21, 20, 20, 20, 20]   # whole people
    assert unplaced.attenders.tolist() == [40]          # Body B has no site


def test_unnamed_site_not_caught_by_name_any():
    rules = pd.DataFrame({"osm_key": ["name_any"], "osm_value": [""], "usrc_group_code": [""],
                          "category": ["Nondenominational or Independent Church"]})
    site = pd.Series({"name": "", "denomination": None, "religion": "christian", "building": "yes"})
    assert cp.match_site(site, rules)[0] == "unmatched"
    site["name"] = "The Well"
    assert cp.match_site(site, rules)[0] == "matched"


def test_sites_without_some_tags_still_load(tmp_path):
    import geopandas as gpd
    from shapely.geometry import Point
    path = tmp_path / "sites.geojson"
    gpd.GeoDataFrame({"id": ["node/1"], "name": ["A"]}, geometry=[Point(-111.9, 40.6)],
                     crs="EPSG:4326").to_file(path, driver="GeoJSON")
    sites = cp.load_sites(path)
    assert sites.denomination.isna().all() and sites.building.isna().all()
