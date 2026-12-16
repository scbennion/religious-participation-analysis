"""Estimate monthly church attenders per congregation for a county.

Method: METHODOLOGY.md.  Coding decisions: DESIGN.md.

Steps:
  1. CES       -> national monthly attenders per category
  2. USRC      -> national adherents per category; county bodies
  3. Ratios    -> attenders per adherent; county attenders per body
  4. Sites     -> match OSM places of worship to USRC bodies
  5. Allocate  -> congregations per site; attenders per congregation
  6. Validate  -> simple checks, written to a text report
"""
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
DATA = ROOT / "datasets"
MAPPINGS = ROOT / "mappings"
OUTPUTS = ROOT / "outputs"

US_POPULATION_2020 = 331_449_281
MIN_RESPONDENTS = 30
PEW_MONTHLY_SHARE = 1 / 3
MONTHLY_ANSWERS = ["More than once a week", "Once a week", "Once or twice a month"]
DIRECT_RELIGIONS = ["Roman Catholic", "Mormon", "Eastern or Greek Orthodox",
                    "Jewish", "Muslim", "Buddhist", "Hindu"]
JEHOVAHS_WITNESS = "Jehovah's Witness"
OTHER_PROTESTANT = "Other Protestant"
PROTESTANT = "Protestant"            # used only if a family is merged (n < 30)
NO_CES_CATEGORY = "No CES category"  # USRC bodies that use the overall ratio
SPREAD = "spread"                    # "Something else" / "Nothing in particular" / atheist / agnostic / missing
DROPPED = "dropped"                  # any other answer (none in CES 2025)
PRISON_WORDS = ["prison", "jail", "correctional", "detention"]


# ---------------------------------------------------------------- 1. CES

def load_ces(path=DATA / "CES25_Common.dta"):
    """Load the CES columns we need; drop missing / "Don't know" attendance."""
    columns = ["religpew", "religpew_t", "religpew_protestant",
               "religpew_protestant_t", "pew_churatd", "commonweight"]
    ces = pd.read_stata(path, columns=columns)
    for col in columns[:-1]:
        ces[col] = ces[col].astype(object).where(ces[col].notna(), None)
    ces = ces[ces.pew_churatd.notna() & (ces.pew_churatd != "Don't know")].copy()
    ces["monthly"] = ces.pew_churatd.isin(MONTHLY_ANSWERS)
    return ces


def lookup_writeins(writeins, field, text):
    """Map write-in text to a category using ces_writeins.csv (exact, lowercase)."""
    table = writeins[writeins.ces_field == field]
    mapping = dict(zip(table.text_lower, table.category))
    return text.fillna("").astype(str).str.strip().str.lower().map(mapping)


def ces_categories(ces, writeins):
    """Give each respondent a category, SPREAD, or DROPPED."""
    religion, family = ces.religpew, ces.religpew_protestant
    category = pd.Series(DROPPED, index=ces.index, dtype=object)

    direct = religion.isin(DIRECT_RELIGIONS)
    category[direct] = religion[direct]

    # Protestants: use the family; unknown family -> Other Protestant
    protestant = religion == "Protestant"
    category[protestant] = family[protestant].replace({"Something else": OTHER_PROTESTANT})
    category[protestant & family.isna()] = OTHER_PROTESTANT
    family_writein = lookup_writeins(writeins, "religpew_protestant_t", ces.religpew_protestant_t)
    recode = protestant & (family == "Something else") & family_writein.notna()
    category[recode] = family_writein[recode]

    # "Something else": clear write-ins get a category, the rest are spread
    something_else = religion == "Something else"
    writein = lookup_writeins(writeins, "religpew_t", ces.religpew_t)
    category[something_else] = writein[something_else].fillna(SPREAD)
    # Atheists, agnostics and non-answers who attend are in the congregation network too
    category[religion.isin(["Nothing in particular", "Atheist", "Agnostic"]) | religion.isna()] = SPREAD
    return category


def small_family_merges(category):
    """Protestant families with fewer than MIN_RESPONDENTS -> {family: PROTESTANT}."""
    counts = category.value_counts()
    not_families = set(DIRECT_RELIGIONS) | {JEHOVAHS_WITNESS, SPREAD, DROPPED}
    return {fam: PROTESTANT for fam, n in counts.items()
            if fam not in not_families and n < MIN_RESPONDENTS}


def attendance_table(ces, category):
    """National monthly attenders per category (METHODOLOGY 3.2)."""
    w = ces.commonweight
    total_weight = w.sum()
    df = pd.DataFrame({"category": category, "w": w, "w_monthly": w * ces.monthly})
    counted = df[~df.category.isin([SPREAD, DROPPED])]
    table = counted.groupby("category").agg(n=("w", "size"), weight=("w", "sum"),
                                            monthly_weight=("w_monthly", "sum"))
    spread_monthly = df.loc[df.category == SPREAD, "w_monthly"].sum()
    k = spread_factor(table.monthly_weight.sum(), spread_monthly)
    table["monthly_rate"] = table.monthly_weight / table.weight
    table["attenders_national"] = k * table.monthly_weight / total_weight * US_POPULATION_2020
    monthly_share = df.w_monthly.sum() / total_weight
    return table.reset_index(), k, monthly_share


def spread_factor(counted_monthly, spread_monthly):
    """k = (counted + spread monthly attenders) / counted monthly attenders."""
    return (counted_monthly + spread_monthly) / counted_monthly


# ---------------------------------------------------------------- 2. USRC

def load_usrc(path=DATA / "USRC_counties.csv"):
    """Load USRC, drop the blank and "Total" footer rows, parse numbers."""
    usrc = pd.read_csv(path, low_memory=False, dtype={"Group Code": str, "FIPS": str})
    usrc = clean_usrc(usrc)
    return usrc


def clean_usrc(usrc):
    """Drop footer rows (by value) and turn "1,234" strings into numbers."""
    usrc = usrc[usrc.FIPS.notna() & (usrc.FIPS != "Total")].copy()
    for col in ["Congregations", "Adherents"]:
        usrc[col] = pd.to_numeric(usrc[col].astype(str).str.replace(",", ""), errors="coerce")
    return usrc


def add_categories(usrc, bodies, merges):
    """Join usrc_bodies.csv categories; apply any small-family merges."""
    usrc = usrc.merge(bodies[["group_code", "category"]],
                      left_on="Group Code", right_on="group_code", how="left")
    usrc["category"] = usrc.category.replace(merges)
    return usrc


def national_adherents(usrc):
    """National USRC adherents per category (bodies with adherent counts only)."""
    return usrc.groupby("category").Adherents.sum(min_count=1).rename("adherents_national")


# ---------------------------------------------------------------- 3. Ratios

def category_ratios(attendance, adherents):
    """r_c = national attenders / national adherents; also the overall ratio R."""
    table = attendance.merge(adherents, left_on="category", right_index=True, how="left")
    table["ratio"] = table.attenders_national / table.adherents_national
    both = table.adherents_national.notna()
    overall = table.attenders_national[both].sum() / table.adherents_national[both].sum()
    return table, overall


def county_bodies(usrc, county, state, ratios, overall):
    """USRC bodies in the county with their attenders = ratio x adherents (whole people)."""
    rows = usrc[(usrc["County Name"] == county) & (usrc["State Name"] == state)]
    bodies = rows[["Group Code", "Group Name", "category", "Congregations", "Adherents"]].copy()
    bodies.columns = ["group_code", "group_name", "category", "congregations", "adherents"]
    ratio_by_category = dict(zip(ratios.category, ratios.ratio))
    bodies["ratio"] = bodies.category.map(ratio_by_category).fillna(overall)
    bodies["attenders"] = (bodies.ratio * bodies.adherents.fillna(0)).round().astype(int)
    bodies["attenders_per_congregation"] = bodies.attenders / bodies.congregations  # average, for display
    return bodies.reset_index(drop=True)


# ---------------------------------------------------------------- 4. Sites

def load_sites(path=DATA / "utah_places_of_worship.geojson"):
    """Load OSM places of worship with the columns the rules use."""
    # reindex, not [...]: a county where no site has, say, a denomination tag has no such column
    sites = gpd.read_file(path).reindex(columns=["id", "name", "denomination", "religion", "building", "geometry"])
    sites = sites.rename(columns={"id": "site_id"})
    sites["name"] = sites.name.where(sites.name.notna(), "")  # never the string "nan"
    return sites.sort_values("site_id").reset_index(drop=True)


def match_site(site, rules):
    """Apply osm_tags.csv rules in order. Returns (status, group_code, category, rule)."""
    name = site["name"].lower()
    if site["building"] == "temple":
        return "excluded", "", "", "building=temple"
    for _, r in rules.iterrows():
        key, value = r.osm_key, r.osm_value
        hit = ((key == "name_exclude" and value in name) or
               (key == "denomination" and value == site["denomination"]) or
               (key == "religion" and value == site["religion"] and pd.isna(site["denomination"])) or
               (key == "name_contains" and value in name) or
               (key == "name_any" and name != ""))
        if not hit:
            continue
        if key == "name_exclude":
            return "excluded", "", "", f"{key}={value}"
        if r.usrc_group_code or r.category:
            return "matched", r.usrc_group_code, r.category, f"{key}={value}"
        return "unmatched", "", "", f"{key}={value} (unmatched on purpose)"
    return "unmatched", "", "", "no rule"


def order_rules(rules):
    """Order rules so the first match wins as in DESIGN.md: exclude, tags, names."""
    order = {"name_exclude": 0, "denomination": 1, "religion": 2, "name_contains": 3, "name_any": 4}
    rules = rules.assign(_order=rules.osm_key.map(order))
    return rules.sort_values("_order", kind="stable").drop(columns="_order")


def match_sites(sites, rules, merges):
    """Match every site; flag prison chapels."""
    rules = order_rules(rules)
    rules["category"] = rules.category.replace(merges)
    result = sites.apply(lambda s: match_site(s, rules), axis=1, result_type="expand")
    sites = sites.copy()
    sites[["match_status", "group_code", "category", "match_rule"]] = result
    sites["prison"] = sites.name.str.lower().apply(lambda n: any(w in n for w in PRISON_WORDS))
    return sites


def largest_remainder(n, weights):
    """Split n items in proportion to weights; whole numbers that add up to n."""
    weights = np.asarray(weights, dtype=float)
    quotas = n * weights / weights.sum()
    counts = np.floor(quotas).astype(int)
    leftover = n - counts.sum()
    counts[np.argsort(-(quotas - counts), kind="stable")[:leftover]] += 1
    return counts


def assign_generic_sites(sites, bodies):
    """Sites matched only to a category get a body, split by county congregations.

    Weight = a body's USRC congregations not already covered by its own
    specifically tagged sites (falls back to all congregations if none are left).
    """
    sites = sites.copy()
    generic = (sites.match_status == "matched") & (sites.group_code == "")
    specific_sites = sites[~generic & (sites.match_status == "matched")].group_code.value_counts()
    for category, group in sites[generic].groupby("category"):
        candidates = bodies[(bodies.category == category) & (bodies.congregations > 0)].copy()
        if candidates.empty:
            sites.loc[group.index, "match_status"] = "unmatched"
            sites.loc[group.index, "match_rule"] += " (no county body in category)"
            continue
        already = candidates.group_code.map(specific_sites).fillna(0)
        candidates["weight"] = (candidates.congregations - already).clip(lower=0)
        if candidates.weight.sum() == 0:
            candidates["weight"] = candidates.congregations
        candidates = candidates.sort_values("weight", ascending=False)
        counts = largest_remainder(len(group), candidates.weight)
        codes = np.repeat(candidates.group_code.to_numpy(), counts)
        sites.loc[group.index, "group_code"] = codes
    return sites


# ---------------------------------------------------------------- 5. Allocate

def split_evenly(total, n):
    """Split a whole number into n whole numbers as evenly as possible."""
    base, extra = divmod(int(total), n)
    return [base + 1] * extra + [base] * (n - extra)


def spread_congregations(n_congregations, n_sites):
    """Spread congregations over sites as evenly as possible (at least 1 each)."""
    if n_congregations < n_sites:
        return [1] * n_sites
    return split_evenly(n_congregations, n_sites)


def allocate(sites, bodies):
    """Congregations per site and attenders per congregation; unplaced bodies."""
    congregations, unplaced = [], []
    matched = sites[sites.match_status == "matched"]
    for body in bodies.itertuples():
        body_sites = matched[matched.group_code == body.group_code].site_id.tolist()
        if not body_sites:
            if body.attenders > 0:
                unplaced.append({"group_code": body.group_code, "group_name": body.group_name,
                                 "attenders": body.attenders, "reason": "no matching OSM site"})
            continue
        k = 0 if pd.isna(body.congregations) else int(body.congregations)
        per_site = spread_congregations(k, len(body_sites))
        attenders = iter(split_evenly(body.attenders, sum(per_site)))
        for site_id, n in zip(body_sites, per_site):
            for i in range(1, n + 1):
                congregations.append({"congregation_id": f"{site_id}-{i}", "site_id": site_id,
                                      "group_code": body.group_code, "attenders": next(attenders)})
    congregations = pd.DataFrame(congregations, columns=["congregation_id", "site_id",
                                                         "group_code", "attenders"])
    unplaced = pd.DataFrame(unplaced, columns=["group_code", "group_name", "attenders", "reason"])
    return congregations, unplaced


def site_issues(sites, bodies):
    """Readable issues per site, e.g. 'fewer USRC congregations than sites'."""
    sites_per_body = sites[sites.match_status == "matched"].group_code.value_counts()
    body = bodies.set_index("group_code")
    issues = []
    for s in sites.itertuples():
        f = []
        if s.match_status == "unmatched":
            f.append("unmatched")
        if s.prison:
            f.append("prison chapel")
        if s.match_status == "matched" and s.group_code in body.index:
            b = body.loc[s.group_code]
            if pd.isna(b.adherents):
                f.append("no USRC adherent count")
            if not pd.isna(b.congregations) and b.congregations < sites_per_body[s.group_code]:
                f.append("fewer USRC congregations than sites")
        elif s.match_status == "matched":
            f.append("body not in county USRC")
        issues.append("; ".join(f))
    return issues


# ---------------------------------------------------------------- 6. Validate

def county_population(usrc, county, state):
    """County population backed out of USRC: adherents / (% of population)."""
    rows = usrc[(usrc["County Name"] == county) & (usrc["State Name"] == state)]
    pct = pd.to_numeric(rows["Adherents as % of Total Population"].str.rstrip("%"), errors="coerce")
    return (rows.Adherents / (pct / 100)).median()


def validate(bodies, congregations, unplaced, sites, ratios, monthly_share, county_pop):
    """Simple checks. Returns (report lines, list of failures)."""
    lines, failures = [], []

    placed = congregations.groupby("group_code").attenders.sum()
    lost = unplaced.groupby("group_code").attenders.sum()
    for b in bodies.itertuples():
        total = placed.get(b.group_code, 0) + lost.get(b.group_code, 0)
        if total != b.attenders:
            failures.append(f"attenders not conserved for {b.group_name}: {total} vs {b.attenders}")
    lines.append(f"Conservation: placed + unplaced = county attenders for {len(bodies)} bodies"
                 + ("" if not failures else " -- FAILED"))

    small = ratios[ratios.n < MIN_RESPONDENTS]
    for c in small.itertuples():
        failures.append(f"category {c.category} has only {c.n} CES respondents")
    lines.append(f"Sample size: smallest category n = {ratios.n.min()} (minimum {MIN_RESPONDENTS})")

    missing = bodies[bodies.category.isna()]
    lines.append(f"USRC bodies without a category: {list(missing.group_name)}")
    lines.append(f"Sites: {sites.match_status.value_counts().to_dict()}")

    lines.append(f"National: CES monthly+ share of adults = {monthly_share:.1%} (Pew: about 33%)")
    total = bodies.attenders.sum()
    lines.append(f"County: {total:,.0f} monthly attenders / {county_pop:,.0f} people = "
                 f"{total / county_pop:.1%} (CES Salt Lake County 36.8%, Utah 41.6%)")
    lines.append(f"Unplaced attenders: {unplaced.attenders.sum():,.0f}")

    lines.append("Attenders per congregation (min / median / max) by body:")
    per = congregations.groupby("group_code").attenders.agg(["min", "median", "max", "size"])
    names = dict(zip(bodies.group_code, bodies.group_name))
    for code, r in per.sort_values("size", ascending=False).iterrows():
        lines.append(f"  {names.get(code, code)}: {r['min']:.0f} / {r['median']:.0f} / "
                     f"{r['max']:.0f}  ({int(r['size'])} congregations)")

    lines.append("Prison chapels:")
    prisons = sites[sites.prison]
    if prisons.empty:
        lines.append("  none found in OSM names")
    for s in prisons.itertuples():
        got = congregations[congregations.site_id == s.site_id].attenders.sum()
        lines.append(f"  {s.name}: {got:.0f} attenders; status {s.match_status} ({s.match_rule})")
    return lines, failures


# ---------------------------------------------------------------- Run

def run(county="Salt Lake County", state="Utah", sites_path=DATA / "utah_places_of_worship.geojson"):
    """Run every step for one county and write outputs/<county_state>/."""
    writeins = pd.read_csv(MAPPINGS / "ces_writeins.csv")
    body_map = pd.read_csv(MAPPINGS / "usrc_bodies.csv", dtype={"group_code": str})
    rules = pd.read_csv(MAPPINGS / "osm_tags.csv", dtype=str, keep_default_na=False)

    ces = load_ces()
    category = ces_categories(ces, writeins)
    merges = small_family_merges(category)
    category = category.replace(merges)
    attendance, k, monthly_share = attendance_table(ces, category)

    usrc = add_categories(load_usrc(), body_map, merges)
    ratios, overall = category_ratios(attendance, national_adherents(usrc))
    bodies = county_bodies(usrc, county, state, ratios, overall)

    sites = match_sites(load_sites(sites_path), rules, merges)
    sites = assign_generic_sites(sites, bodies)
    congregations, unplaced = allocate(sites, bodies)
    sites["n_congregations"] = sites.site_id.map(congregations.site_id.value_counts()).fillna(0).astype(int)
    sites["attenders"] = sites.site_id.map(congregations.groupby("site_id").attenders.sum()).fillna(0).astype(int)
    sites["attenders_per_congregation"] = (sites.attenders / sites.n_congregations.replace(0, np.nan)
                                           ).round().fillna(0).astype(int)   # average, whole people
    sites["issues"] = site_issues(sites, bodies)

    pop = county_population(usrc, county, state)
    lines, failures = validate(bodies, congregations, unplaced, sites, ratios, monthly_share, pop)
    uncategorized_share = (k - 1) / k
    lines = [f"County: {county}, {state}",
             f"Uncategorized monthly attenders ('Something else' with no usable write-in, "
             f"'Nothing in particular', Atheist, Agnostic, no answer): {uncategorized_share:.1%} of all monthly attenders. "
             f"Spread across all categories in proportion to their attenders (k = {k:.3f}).",
             f"Overall ratio R = {overall:.3f}", f"Small-family merges: {merges or 'none'}", ""] + lines
    lines += ["", "FAILURES:"] + failures if failures else ["", "All checks passed."]

    out = OUTPUTS / f"{county}_{state}".lower().replace(" ", "_")
    out.mkdir(parents=True, exist_ok=True)
    sites.to_file(out / "sites.geojson", driver="GeoJSON")
    congregations.to_csv(out / "congregations.csv", index=False)
    unplaced.to_csv(out / "unplaced.csv", index=False)
    ratios.round({"monthly_rate": 4, "ratio": 4, "attenders_national": 0}).to_csv(out / "category_ratios.csv", index=False)
    (out / "validation_report.txt").write_text("\n".join(lines) + "\n")

    if failures:
        raise AssertionError("Validation failed:\n" + "\n".join(failures))
    return {"sites": sites, "congregations": congregations, "unplaced": unplaced,
            "ratios": ratios, "bodies": bodies, "report": lines}


if __name__ == "__main__":
    print("\n".join(run()["report"]))
