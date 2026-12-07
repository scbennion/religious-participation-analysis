# Estimating Monthly Church Attenders per Congregation in Utah — Methodology

Status: design for version 1 (v1). Test county: Salt Lake County, Utah.

## 1. Goal

Estimate, for each place of worship in a county, the number of people who attend religious services at least monthly, split into congregations (e.g., LDS wards). The result is a congregation layer for a synthetic social network of Utah (built on Jiang et al. 2024), used in agent-based models of poverty and inequality.

## 2. Data sources

| Source | Use | Notes |
|---|---|---|
| Cooperative Election Study (CES) 2025 Common Content, `datasets/CES25_Common.dta` (n = 17,000) | Religion shares and monthly attendance rates, national | Variables: `religpew`, `religpew_protestant`, `religpew_t`, `pew_churatd`, weight `commonweight` |
| U.S. Religion Census (USRC) 2020, county file `datasets/USRC_counties.csv` (ASARB) | Adherents and congregations per religious body per county | "Adherents" = members, their children, and non-member attendees (Grammich 2023). 217 of 372 bodies report adherents. |
| OpenStreetMap (OSM) `amenity=place_of_worship`, Salt Lake County, exported 2026-11-09 via Overpass (ODbL), `datasets/utah_places_of_worship.geojson` | Locations of places of worship | 719 points |
| U.S. Census 2020 total population: 331,449,281 | Converts CES shares to people | Same year as USRC |
| Pew Research Center (2025a), *Religious attendance and congregational involvement* | Plausibility check | About one-third of U.S. adults attend at least monthly |

## 3. Method

### 3.1 Categories (mappings)
Both data sources are mapped to a shared set of **categories**:
- CES religions: Catholic, Mormon (LDS), Orthodox, Jewish, Muslim, Buddhist, Hindu.
- CES Protestant families (`religpew_protestant`): Baptist, Methodist, Nondenominational, Lutheran, Presbyterian, Pentecostal, Episcopalian, Church of Christ/Disciples, Congregational/UCC, Holiness, Reformed, Adventist, Other Protestant. Jehovah's Witnesses are their own category, because USRC treats them as their own tradition.
- Each USRC body is assigned one category by hand, using its name and its tradition in the Association of Religion Data Archives (ARDA).

A category must have **at least 30 CES respondents**. A Protestant family below that is merged into a single "Protestant" category. In CES 2025 the smallest family, Reformed, has n = 45.

### 3.2 Monthly attenders per category (national)
"Monthly+" means `pew_churatd` is *more than once a week*, *once a week*, or *once or twice a month*. "Don't know" and missing answers are dropped. For each category c, with CES weights w:

- M_c = Σ w over monthly+ respondents in c
- W = Σ w over all respondents

**Respondents who answered "Something else" or "Nothing in particular" but attend monthly+** (about 16% of weighted monthly attenders) are handled in two steps:
1. Clear denominational write-ins (`religpew_t`, e.g., "Baptist", "Catholic") are recoded to their category (`mappings/ces_writeins.csv`). Write-ins of just "Christian" (including misspellings) and similar answers ("born again", "follower of Christ") are recoded to Nondenominational. These respondents were offered Protestant and Catholic, chose "Something else", and described themselves only as Christian. That fits Christians who don't identify with any denomination. Their monthly attendance (45%, n = 112) is in line with Nondenominational Protestants (55%).
2. The rest are spread across all categories in proportion to each category's attenders. **Atheist, Agnostic and no-answer (missing religion) monthly attenders** (about 1.1% of monthly attenders, n = 54) are spread the same way: they attend services, so they belong in the congregation network. Together these are 15.7% of all monthly attenders in CES 2025. The spread uses the factor

  k = (Σ_c M_c + M_spread) / Σ_c M_c

National monthly attenders in category c:

  **Attenders_c = k · (M_c / W) · P**, with P = 331,449,281

### 3.3 Ratio of attenders to USRC adherents
A_c = national USRC adherents of all bodies in category c (only bodies that report adherents).

  **r_c = Attenders_c / A_c**

- r_c < 1: rolls include people who don't attend monthly (e.g., LDS membership records include inactive members).
- r_c > 1: some attenders are not on any reported roll, e.g., members of bodies that report no adherent counts. This absorbs those bodies without estimating them separately.
- USRC bodies with no matching CES category (e.g., Bahá'í Faith, Unitarian Universalist Association) use the **overall** ratio across all categories, R = Σ Attenders_c / Σ A_c, not a religion-specific ratio. CES has no answer option for these religions; their members are in "Something else". These bodies are small:
  - **Bahá'í Faith USA:** 178,727 adherents in USRC 2020, 0.11% of all USRC adherents and about 0.05% of the U.S. population (Grammich 2023, Table 1; `datasets/USRC_counties.csv`).
  - **Unitarian Universalist Association:** 201,541 adherents, 0.13% of USRC adherents (same sources).
  - **Sikhs:** the American Sikh Council reports 307 congregations but no adherent count, so this ratio never applies to Sikhs. They fall under "bodies with no adherent count" (3.4).
  - Pew's 2023–24 Religious Landscape Study puts all "other world religions" (which includes both Bahá'í and Sikh) at <1% of U.S. adults combined, and gives no separate figure for either (Pew Research Center 2025b).

### 3.4 County attenders per body
  **Attenders_g,county = r_c · Adherents_g,county**, for body g in category c.

Bodies with no adherent count get no attenders (their attenders are absorbed by r_c; see 3.3).

### 3.5 Places of worship
- **Excluded:** LDS temples; transient chapels (hospital, airport, cemetery, wedding chapels, shrines); LDS Institute of Religion buildings (most attendees also attend a home ward, the stronger network); OSM points that aren't places of worship (schools, event venues, businesses, offices), identified by name.
- **Included:** university chapels and prison chapels. Prison chapels are reported separately to see whether, and why, they receive attenders.
- **Matching** (`mappings/osm_tags.csv`; the first rule that applies wins):
  1. The OSM `denomination` tag is mapped to a USRC body. A generic tag (e.g., `baptist`) maps to a Protestant family; those sites are assigned to the family's bodies in the county in proportion to their USRC congregations that don't already have a specifically tagged site (each site is one congregation's building).
  2. If `denomination` is missing, a non-Christian `religion` tag (e.g., `muslim`) is used. `religion=christian` is too broad to use.
  3. If neither tag matches, the site's **name** is searched for keywords: specific ones first (e.g., "Nazarene", "Vineyard", "Baptist"), then generic ones ("church", "christian", "fellowship", "iglesia"). Finally, any site that has a name but matched nothing else is treated as a generic name.
- **Generic names** (e.g., "Valley Christian Church", "Lifestone Church") are assumed to be independent churches and mapped to Nondenominational, with low confidence. Rules are general keywords rather than site-by-site lookups, so they apply to any county. In Salt Lake County: 621 sites match by denomination tag, 17 by religion tag, 24 by a specific name and about 26 by a generic name.
- **Unmatched:** unnamed sites with no usable tag get zero attenders and are flagged. Many are likely untagged LDS meetinghouses (e.g., building outlines in Riverton and South Jordan; one checked against Google Maps was an LDS chapel); they are not assumed Nondenominational.

### 3.6 Congregations per site
For body g in a county with K_g USRC congregations and S_g matched sites:
- If K_g ≥ S_g, the congregations are spread across sites as evenly as possible (each site gets ⌊K_g/S_g⌋ or one more). For LDS in Salt Lake County this is about 1,375 wards across about 500 meetinghouses.
- If K_g < S_g, each site gets one congregation, and the body is flagged.
- If S_g = 0, the body's attenders are reported as **unplaced**.

Attenders are split equally across a body's congregations in the county. All county counts are whole people: a body's attenders are rounded once, then split into whole numbers as evenly as possible (e.g., 101 over 5 congregations = 21, 20, 20, 20, 20), so totals are conserved exactly.

## 4. Assumptions
1. Children attend at the same rate as adults in their tradition (applied by using total population, not adults).
2. Each category's share of children equals its share of adults.
3. Attendance rates did not change meaningfully between 2020 (USRC) and 2025 (CES).
4. The ratio r_c is the same in every county and for every body within a category. In particular, Utah LDS members are assumed to attend at the national LDS rate.
5. "Something else", "Nothing in particular", Atheist, Agnostic and no-answer monthly attenders are distributed like everyone else.
6. Attenders are spread equally across a body's congregations in a county.
7. OSM places of worship are complete and correctly tagged.

## 5. Validation (v1)
- **Internal consistency:** placed + unplaced attenders = county attenders for each body; congregations assigned = USRC congregations (or flagged); every OSM tag and USRC body is mapped or listed as unmatched.
- **Sample size:** every category has ≥ 30 CES respondents.
- **Plausibility:**
  - National monthly attenders ≈ one-third of adults (Pew).
  - Salt Lake County attenders ÷ county population, compared with CES (Salt Lake County 36.8%, n = 57; Utah 41.6%, n = 137).
  - Attenders per congregation (min / median / max) by body, to spot implausible ward or parish sizes.
  - Prison chapels: attenders received and why.

## 6. Known weaknesses
- CES estimates for small categories rest on 45–200 respondents.
- The national LDS ratio likely understates Utah LDS attendance.
- Generic OSM tags (e.g., `baptist`) are split by congregation counts rather than identified.
- OSM maps buildings, not congregations; congregation counts per building are inferred.
- USRC and CES measure different things: congregational rolls vs. self-identification.
- Bodies without a CES category (e.g., Bahá'í, Unitarian Universalist) use the overall ratio R, a rough fill-in rather than a religion-specific estimate.

## 7. Future work
**Choices deferred in v1:**
- Pool CES cumulative years (e.g., 2020–2025) for larger samples.
- Use the RELTRAD split (Conservative, Mainline and Black Protestant) instead of Protestant families.
- Confidence intervals for r_c (e.g., bootstrap over CES respondents).
- Sensitivity analyses: excluding vs. spreading "Something else"/"Nothing in particular"/Atheist/Agnostic/no answer; weekly vs. monthly threshold.
- Estimate adherents for bodies with no adherent counts (35 of 1,670 Salt Lake County congregations) instead of absorbing them in r_c.
- Traditions where almost no bodies report adherents (e.g., Chabad, "Other") are under-represented.

**Problems noted but not addressed:**
- Utah-specific LDS ratio, e.g., from a larger Utah survey sample.
- Tradition-specific share of children (LDS households have more children).
- Unequal congregation sizes (e.g., weight by building size or service times).
- Unplaced attenders are counted in county totals but are missing from the network (Salt Lake County: 4,981, see `unplaced.csv`). Largest: Mennonite Brethren (~1,400; check its body mapping, which is unexpected for Utah), Reform Judaism (~800), Bahá'í (~700), Hindu Yoga and Meditation (~500), ROCOR (~430). Fix by adding OSM tag/name rules for these bodies.
- Verify each generic-name site ("… Christian Church", "… Community Church") individually, e.g., by web search, recording the source and date; and identify unnamed sites by address. In v1 these are assumed Nondenominational or left unmatched.
- Identify unnamed OSM sites (13 of 719 in Salt Lake County, likely mostly LDS meetinghouses) by matching each to the nearest place in Overture Maps Places (open data, CDLA Permissive 2.0 / Apache 2.0, national coverage, includes religious organizations). Google Maps is not suitable: its terms do not allow storing place details for a published dataset.
- Validate OSM coverage both ways: a sample of OSM sites against directories, and directories against OSM.
- Compare ward sizes with external LDS data.
- Model prison congregations explicitly (inmates are group-quarters residents in the synthetic population).
- Temples, Institute buildings and transient chapels as secondary networks.
- Extend beyond Salt Lake County (needs an OSM export per county).
- Generate person-to-person contact edges within congregations (a separate step).

## 8. References
- Ansolabehere, S., Schaffner, B. F., & Luks, S. Cooperative Election Study, 2025 Common Content; CES Cumulative guide 2006–2025.
- Grammich, C. (2023). The U.S. Religion Census: Introduction and National Overview. In *2020 U.S. Religion Census*, ASARB. https://www.usreligioncensus.org/
- Pew Research Center (2025a, Feb 26). *Religious attendance and congregational involvement.* https://www.pewresearch.org/religion/2025/02/26/religious-attendance-and-congregational-involvement/
- Pew Research Center (2025b). *Religious Landscape Study (RLS), 2023–24.* https://www.pewresearch.org/religious-landscape-study/
- Jiang, N., Yin, F., Wang, B., & Crooks, A. T. (2024). A large-scale geographically explicit synthetic population with social networks for the United States. *Scientific Data* 11:1204.
- OpenStreetMap contributors, Overpass API export (ODbL).
- Overture Maps Foundation. *Places* theme. https://docs.overturemaps.org/guides/places
