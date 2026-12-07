# Estimating Monthly Church Attenders per Congregation in Utah — Methodology

Status: design for version 1 (v1). Test county: Salt Lake County, Utah.

## 1. Goal

Estimate, for each place of worship in a county, the number of people who attend religious services at least monthly, split into congregations (e.g., LDS wards). The result is a congregation layer for a synthetic social network of Utah (built on the synthetic population of Jiang et al., 2024), used in agent-based models of poverty and inequality.

## 2. Data sources

| Source | Use | Notes |
|---|---|---|
| Cooperative Election Study (CES) 2025 Common Content, `datasets/CES25_Common.dta` (n = 17,000; Ansolabehere et al., 2025) | Religion shares and monthly attendance rates, national | Variables: `religpew`, `religpew_protestant`, `religpew_t`, `pew_churatd`, weight `commonweight` |
| U.S. Religion Census (USRC) 2020, county file `datasets/USRC_counties.csv` (Association of Statisticians of American Religious Bodies [ASARB], 2023) | Adherents and congregations per religious body per county | "Adherents" = members, their children, and non-member attendees (Grammich, 2023). 217 of 372 bodies report adherents (ASARB, 2023). |
| OpenStreetMap (OSM) `amenity=place_of_worship`, Salt Lake County, exported 2026-11-09 via Overpass (ODbL), `datasets/utah_places_of_worship.geojson` (OpenStreetMap contributors, 2026) | Locations of places of worship | 719 points |
| U.S. Census 2020 resident population: 331,449,281 (U.S. Census Bureau, 2021) | Converts CES shares to people | Same year as USRC |
| Pew Research Center (2025a), *Religious attendance and congregational involvement* | Plausibility check | About one-third of U.S. adults attend at least monthly |

## 3. Method

### 3.1 Categories (mappings)
Both data sources are mapped to a shared set of **categories**:
- CES religions: Catholic, Mormon (LDS), Orthodox, Jewish, Muslim, Buddhist, Hindu.
- CES Protestant families (`religpew_protestant`): Baptist, Methodist, Nondenominational, Lutheran, Presbyterian, Pentecostal, Episcopalian, Church of Christ/Disciples, Congregational/UCC, Holiness, Reformed, Adventist, Other Protestant. Jehovah's Witnesses are their own category, because USRC treats them as their own tradition (Grammich, 2023).
- Each USRC body is assigned one category by hand, using its name and its tradition in the Association of Religion Data Archives (Association of Religion Data Archives [ARDA], n.d.).

A category must have **at least 30 CES respondents**. A Protestant family below that is merged into a single "Protestant" category. In CES 2025 the smallest family, Reformed, has n = 45.

### 3.2 Monthly attenders per category (national)
**Monthly+** means `pew_churatd` is *more than once a week*, *once a week* or *once or twice a month*. "Don't know" and missing answers are dropped from every sum.

**Who goes where** (monthly+ respondents):

| Group | Who | Share of monthly+ (weighted) |
|---|---|---|
| Assigned to category $c$ | Chose a religion or Protestant family; or chose "Something else"/"Nothing in particular" and wrote in a clear denomination (`mappings/ces_writeins.csv`) | 84.3% |
| Spread group | "Something else" with no usable write-in, "Nothing in particular", Atheist, Agnostic, no religion answer (the last three: 1.1%, n = 54) | 15.7% |

Write-ins of just "Christian" (or "born again", "follower of Christ") go to Nondenominational; their monthly attendance (45%, n = 112) is close to Nondenominational Protestants' (55%). The spread group is kept because its members attend, so they belong in the network.

**Weighted sums.** CES respondents are not a perfectly representative sample, so each one counts with a survey weight that makes the sample match U.S. adult demographics (age, sex, race, education, region, etc.). CES supplies these weights as a separate column (Ansolabehere et al., 2025), `commonweight` ($w_i$ for respondent $i$), next to the survey answers. All counts below are sums of weights, not of respondents:

$$
M_c = \sum_{i \,\in\, c,\ \text{monthly+}} w_i
\qquad\qquad
M_{\text{spread}} = \sum_{i \,\in\, \text{spread},\ \text{monthly+}} w_i
\qquad\qquad
W = \sum_{\text{all } i} w_i
$$

$M_c / W$ is the share of the population that is in category $c$ **and** attends monthly or more.

**Spread factor.** The spread group's religion is unknown, so every category is scaled up by the same factor:

$$
k = \frac{\text{all monthly attenders}}{\text{assigned monthly attenders}}
= \frac{\sum_{c} M_{c} + M_{\text{spread}}}{\sum_{c} M_{c}}
= \frac{100\%}{84.3\%} \approx 1.187
$$

The 15.7% is a share of *all* monthly attenders; measured against *assigned* attenders the spread group is 18.7% (15.7 / 84.3), which is why $k$ is 1.187 rather than 1.157. Every category grows by 18.7%, so each keeps its share. For example, Catholics are 27.6% of assigned attenders, so they receive 27.6% of the spread group.

**National monthly attenders** in category $c$, with $P = 331{,}449{,}281$ (U.S. population, 2020; U.S. Census Bureau, 2021):

$$
\boxed{\;T_c = k \cdot \frac{M_c}{W} \cdot P\;}
$$

### 3.3 Ratio of attenders to USRC adherents
Let $A_c$ be the national USRC adherents of all bodies in category $c$ (only bodies that report adherents). The ratio of monthly attenders per adherent is

$$
\boxed{\;r_c = \frac{T_c}{A_c}\;}
$$

- $r_c < 1$: rolls include people who don't attend monthly (e.g., LDS membership records include inactive members) [citation needed].
- $r_c > 1$: some attenders are not on any reported roll, e.g., members of bodies that report no adherent counts. This absorbs those bodies without estimating them separately.
- USRC bodies with no matching CES category (e.g., Bahá'í Faith, Unitarian Universalist Association) use the **overall** ratio across all categories, $R = \sum_c T_c \big/ \sum_c A_c$, not a religion-specific ratio. CES has no answer option for these religions, so their members are in "Something else" (Ansolabehere et al., 2025). These bodies are small:
  - **Bahá'í Faith USA:** 178,727 adherents in USRC 2020, 0.11% of all USRC adherents and about 0.05% of the U.S. population (Grammich, 2023, Table 1; `datasets/USRC_counties.csv`).
  - **Unitarian Universalist Association:** 201,541 adherents, 0.13% of USRC adherents (ASARB, 2023; Grammich, 2023).
  - **Sikhs:** the American Sikh Council reports 307 congregations nationally but no adherent count (ASARB, 2023; sum over counties in `datasets/USRC_counties.csv`), so this ratio never applies to Sikhs. They fall under "bodies with no adherent count" (3.4).
  - Pew's 2023–24 Religious Landscape Study puts all "other world religions" (which includes both Bahá'í and Sikh) at <1% of U.S. adults combined, and gives no separate figure for either (Pew Research Center, 2025b).

### 3.4 County attenders per body
For body $g$ in category $c$, with $a_g$ its USRC adherents in the county:

$$
\boxed{\;N_g = \operatorname{round}\left(r_c \cdot a_g\right)\;}
$$

Bodies with no adherent count get $N_g = 0$ (their attenders are absorbed by $r_c$; see 3.3).

### 3.5 Places of worship
- **Excluded:** LDS temples; transient chapels (hospital, airport, cemetery, wedding chapels, shrines); LDS Institute of Religion buildings (most attendees also attend a home ward, the stronger network [citation needed]); OSM points that aren't places of worship (schools, event venues, businesses, offices), identified by name.
- **Included:** university chapels and prison chapels. Prison chapels are reported separately to see whether, and why, they receive attenders.
- **Matching** (`mappings/osm_tags.csv`; the first rule that applies wins):
  1. The OSM `denomination` tag is mapped to a USRC body. A generic tag (e.g., `baptist`) maps to a Protestant family; those sites are assigned to the family's bodies in the county in proportion to their USRC congregations that don't already have a specifically tagged site (each site is one congregation's building).
  2. If `denomination` is missing, a non-Christian `religion` tag (e.g., `muslim`) is used. `religion=christian` is too broad to use.
  3. If neither tag matches, the site's **name** is searched for keywords: specific ones first (e.g., "Nazarene", "Vineyard", "Baptist"), then generic ones ("church", "christian", "fellowship", "iglesia"). Finally, any site that has a name but matched nothing else is treated as a generic name.
- **Generic names** (e.g., "Valley Christian Church", "Lifestone Church") are assumed to be independent churches and mapped to Nondenominational, with low confidence. Rules are general keywords rather than site-by-site lookups, so they apply to any county. In Salt Lake County: 621 sites match by denomination tag, 17 by religion tag, 24 by a specific name and about 26 by a generic name.
- **Unmatched:** unnamed sites with no usable tag get zero attenders and are flagged. Many are likely untagged LDS meetinghouses (e.g., building outlines in Riverton and South Jordan; one checked against Google Maps was an LDS chapel); they are not assumed Nondenominational.

### 3.6 Congregations per site
For body $g$ in a county with $K_g$ USRC congregations and $S_g$ matched sites:
- If $K_g \ge S_g$, the congregations are spread across sites as evenly as possible (each site gets $\lfloor K_g / S_g \rfloor$ or one more). For LDS in Salt Lake County this is about 1,375 wards (ASARB, 2023) across about 500 matched OSM meetinghouses.
- If $K_g < S_g$, each site gets one congregation, and the body is flagged.
- If $S_g = 0$, the body's attenders are reported as **unplaced**.

Attenders are split equally across a body's congregations in the county, about $N_g / K_g$ each. All county counts are whole people: a body's attenders are rounded once, then split into whole numbers as evenly as possible (e.g., 101 over 5 congregations = 21, 20, 20, 20, 20), so totals are conserved exactly.

### 3.7 Full formula
**In words.** For one congregation of body $g$ in category $c$:
1. Estimate how many Americans in category $c$ attend monthly (CES): $T_c$.
2. Divide by the category's national USRC adherents to get attenders per adherent: $r_c$.
3. Multiply by the body's adherents in the county to get its county attenders: $N_g$.
4. Divide by the body's congregations in the county: $N_g / K_g$.

**Step by step**, using the pieces defined in 3.2–3.4:

$$
\text{attenders per congregation} = \frac{N_g}{K_g},
\qquad N_g = \operatorname{round}(a_g \cdot r_c),
\qquad r_c = \frac{T_c}{A_c},
\qquad T_c = k \cdot \frac{M_c}{W} \cdot P
$$

**All in one line**, with each part labeled:

$$
\text{attenders per congregation}
= \frac{1}{K_g} \cdot
\underbrace{\operatorname{round}\!\Bigg( a_g \cdot
\underbrace{\frac{\;\overbrace{k \cdot \frac{M_c}{W} \cdot P}^{\text{national attenders } T_c}\;}{A_c}}_{\text{attenders per adherent } r_c}
\Bigg)}_{\text{county attenders } N_g}
$$

**Worked example: LDS in Salt Lake County** (CES 2025, USRC 2020). Each row multiplies or divides the running result, and the units show what the result now counts.

| Step | Multiply / divide by | Result | Units of result |
|---|---|---|---|
| Start | $M_c / W$ (CES weighted share) | 0.00715 | LDS monthly attenders per person |
| × $P$ | 331,449,281 people | 2,370,506 | LDS monthly attenders (assigned) |
| × $k$ | 1.187 (spread factor) | 2,812,830 = $T_c$ | LDS monthly attenders (all) |
| ÷ $A_c$ | 6,523,604 national LDS adherents | 0.431 = $r_c$ | attenders per adherent |
| × $a_g$ | 609,125 county LDS adherents | 262,641 = $N_g$ (rounded) | county LDS attenders |
| ÷ $K_g$ | 1,375 county LDS wards | ≈ 191 | attenders per ward |

| Symbol | Meaning | Source |
|---|---|---|
| $w_i$ | Survey weight of respondent $i$ | CES `commonweight` |
| $M_c$ | Weighted monthly+ respondents in category $c$ | CES |
| $W$ | Weighted respondents, all religions | CES |
| $M_{\text{spread}}$ | Weighted monthly+ respondents with no category (spread group, 3.2) | CES |
| $k$ | Spread factor | CES |
| $P$ | U.S. population, 2020 | Census |
| $T_c$ | National monthly attenders in $c$ | CES × Census |
| $A_c$ | National adherents in $c$, reporting bodies only | USRC |
| $r_c$ | Monthly attenders per adherent in $c$ ($R$ for bodies with no CES category) | — |
| $a_g$ | County adherents of body $g$ | USRC |
| $N_g$ | County monthly attenders of body $g$ | — |
| $K_g$ | County congregations of body $g$ | USRC |
| $S_g$ | Matched OSM sites of body $g$ | OSM |

## 4. Assumptions
1. Children attend at the same rate as adults in their tradition (applied by using total population, not adults).
2. Each category's share of children equals its share of adults.
3. Attendance rates did not change meaningfully between 2020 (USRC) and 2025 (CES).
4. The ratio $r_c$ is the same in every county and for every body within a category. In particular, Utah LDS members are assumed to attend at the national LDS rate.
5. "Something else", "Nothing in particular", Atheist, Agnostic and no-answer monthly attenders are distributed like everyone else.
6. Attenders are spread equally across a body's congregations in a county.
7. OSM places of worship are complete and correctly tagged.

## 5. Validation (v1)
- **Internal consistency:** placed + unplaced attenders = county attenders for each body; congregations assigned = USRC congregations (or flagged); every OSM tag and USRC body is mapped or listed as unmatched.
- **Sample size:** every category has $\ge 30$ CES respondents.
- **Plausibility:**
  - National monthly attenders ≈ one-third of adults (Pew Research Center, 2025a).
  - Salt Lake County attenders ÷ county population, compared with CES (Salt Lake County 36.8%, n = 57; Utah 41.6%, n = 137; our weighted calculation from Ansolabehere et al., 2025).
  - Attenders per congregation (min / median / max) by body, to spot implausible ward or parish sizes.
  - Prison chapels: attenders received and why.

## 6. Known weaknesses
- CES estimates for small categories rest on 45–200 respondents.
- The national LDS ratio likely understates Utah LDS attendance [citation needed].
- Generic OSM tags (e.g., `baptist`) are split by congregation counts rather than identified.
- OSM maps buildings, not congregations; congregation counts per building are inferred.
- USRC and CES measure different things: congregational rolls vs. self-identification.
- Bodies without a CES category (e.g., Bahá'í, Unitarian Universalist) use the overall ratio $R$, a rough fill-in rather than a religion-specific estimate.

## 7. Future work
**Choices deferred in v1:**
- Pool CES cumulative years (e.g., 2020–2025) for larger samples.
- Use the RELTRAD split (Evangelical, Mainline and Black Protestant; Steensland et al., 2000) instead of Protestant families.
- Confidence intervals for $r_c$ (e.g., bootstrap over CES respondents).
- Sensitivity analyses: excluding vs. spreading "Something else"/"Nothing in particular"/Atheist/Agnostic/no answer; weekly vs. monthly threshold.
- Estimate adherents for bodies with no adherent counts (35 of 1,670 Salt Lake County congregations) instead of absorbing them in $r_c$.
- Traditions where almost no bodies report adherents (e.g., Chabad, "Other") are under-represented.

**Problems noted but not addressed:**
- Utah-specific LDS ratio, e.g., from a larger Utah survey sample.
- Tradition-specific share of children (LDS households have more children [citation needed]).
- Unequal congregation sizes (e.g., weight by building size or service times).
- **Unplaced attenders** (4,981 people in Salt Lake County, 1.3% of the county's 377,940 estimated attenders; `outputs/…/unplaced.csv`). These are attenders of USRC bodies that have congregations in the county but no matching OSM site, so they are in the county total but not assigned to any congregation in the network. Five bodies make up 3,850 of the 4,981: Mennonite Brethren (1,394), Reform Judaism (811), Bahá'í (713), Hindu Yoga and Meditation (503) and Russian Orthodox Church Outside of Russia (429). Fix by adding OSM tag/name rules for these bodies. Also check the Mennonite Brethren body mapping, since a large Mennonite Brethren presence in Salt Lake County is unexpected.
- Verify each generic-name site ("… Christian Church", "… Community Church") individually, e.g., by web search, recording the source and date; and identify unnamed sites by address. In v1 these are assumed Nondenominational or left unmatched.
- Identify unnamed OSM sites (13 of 719 in Salt Lake County, likely mostly LDS meetinghouses) by matching each to the nearest place in Overture Maps Places (Overture Maps Foundation, n.d.; open data, CDLA Permissive 2.0 / Apache 2.0, national coverage, includes religious organizations). Google Maps is not suitable: its terms do not allow storing place details for a published dataset (Google, n.d.).
- Validate OSM coverage both ways: a sample of OSM sites against directories, and directories against OSM.
- Compare ward sizes with external LDS data.
- Model prison congregations explicitly (inmates are group-quarters residents in the synthetic population; to verify in Jiang et al., 2024).
- Temples, Institute buildings and transient chapels as secondary networks.
- Extend beyond Salt Lake County (needs an OSM export per county).
- Generate person-to-person contact edges within congregations (a separate step).

## 8. References
- Ansolabehere, S., Schaffner, B. F., & Luks, S. (2025). *Cooperative Election Study, 2025 Common Content*; CES Cumulative guide 2006–2025. Harvard Dataverse.
- Association of Religion Data Archives (ARDA) (n.d.). Religious group profiles and family trees. https://www.thearda.com/
- Association of Statisticians of American Religious Bodies (ASARB) (2023). *2020 U.S. Religion Census*, county-level data (`datasets/USRC_counties.csv`). https://www.usreligioncensus.org/
- Google (n.d.). Google Maps Platform Terms of Service. https://cloud.google.com/maps-platform/terms
- Grammich, C. (2023). The U.S. Religion Census: Introduction and National Overview. In *2020 U.S. Religion Census*, ASARB. https://www.usreligioncensus.org/
- Jiang, N., Yin, F., Wang, B., & Crooks, A. T. (2024). A large-scale geographically explicit synthetic population with social networks for the United States. *Scientific Data* 11:1204.
- OpenStreetMap contributors (2026). `amenity=place_of_worship`, Salt Lake County, Overpass API export, 2026-11-09 (ODbL). https://www.openstreetmap.org/
- Overture Maps Foundation (n.d.). *Places* theme. https://docs.overturemaps.org/guides/places
- Pew Research Center (2025a, Feb 26). *Religious attendance and congregational involvement.* https://www.pewresearch.org/religion/2025/02/26/religious-attendance-and-congregational-involvement/
- Pew Research Center (2025b). *Religious Landscape Study (RLS), 2023–24.* https://www.pewresearch.org/religious-landscape-study/
- Steensland, B., Park, J. Z., Regnerus, M. D., Robinson, L. D., Wilcox, W. B., & Woodberry, R. D. (2000). The measure of American religion: Toward improving the state of the art. *Social Forces* 79(1), 291–318.
- U.S. Census Bureau (2021). *2020 Census Apportionment Results*: resident population of the 50 states and D.C., 331,449,281.
