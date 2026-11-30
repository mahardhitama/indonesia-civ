# Data contracts (v2)

The pipeline (Python) and the browser (web/js) agree on these files in `web/data/`. Change a contract here first, then on
both sides. All coordinates are **map km**: cylindrical equal-area (`cea`, `lon0` 118), origin top-left, y **down** (see `pipeline/core/geo.py`).
Per-cell arrays have length `grid.cols * grid.rows`, with index `row * cols + col` (pointy-top, odd-r layout, see
`pipeline/core/hexgrid.py` ⇄ `web/js/hex.js`). `null` always means "no data". Never write `0` as a stand-in for "unknown".

## Pipeline conventions

* **Sources** (`pipeline/sources/*.py`) are discovered automatically: any `Source` subclass with `info = SourceInfo(...)`.
  `process()` returns a dict. It may include `"vintage"` (str) and `"_files"` (list of raw-file paths relative to
  `data/raw/<id>/` that this processing actually used; the Almanac cites only those).
* **Builders** (`pipeline/build/*.py`) are discovered automatically: a module with `REQUIRES`, `PRODUCES` and `build()`.
  They run in dependency order. Interims made by builders start with `_`. Helpers without `build()` (e.g. `yields.py`) are fine.
* The **`_world` interim** (made by `world`) holds: `grid`, `projection` (`MapProjection` kwargs), `owner`, `county`,
  `county_samples` (the kab/kota index at 7 points of each Indonesian land cell, `[]` for other cells; sample 0 = centre),
  `states` (2-digit province codes, same order as world.json states), `counties` (the 514 kab/kota codes), `water`, `cover`, `pct` (same as world.json). Builders that need to know whether a
  cell is land must use `owner[cell] >= 0`.
* Python is **standard library only**. Downloads go through `Source.download()` (or `Source.download_prefix()` for the
  leading block of a big sorted file), which cache them and record provenance in `data/raw/<id>/manifest.json`;
  `Source.discard(rel_path)` forgets a cached file that turned out to be bad. All three wrap `core.fetch`.
* Under `--offline` (`core.fetch.OFFLINE`, `Source.offline`) sources skip discovery requests and use the newest complete
  cached data; a download of a file that is not cached raises `OfflineError`.
* **Builder checks.** Any module in `pipeline/build/` may define `check(web_dir: Path) -> list[(level, message)]`, level one
  of `PASS`, `NOTE`, `WARN`, `FAIL`. `pipeline check` discovers and runs them after its own checks (section "builder
  checks", each line prefixed with the module name), so a new builder never edits `pipeline/check.py`. Rules: read only
  `web_dir` (tests point it at a tiny synthetic dataset); report a **missing output as a NOTE** (never WARN/FAIL: the unit
  tests run every discovered check against a dataset without your files); a check that raises is reported as a FAIL.
  Validate your file's shape against this document (keys, types, null rules, cell ranges against world.json) and add a
  short data-quality summary (counts, coverage) as PASS/NOTE lines.
* **The check gate** (`uv run python -m pipeline check`, exit 1 on any FAIL) reads `web/data` only. Besides each file's
  shape it enforces: 514 kab/kota (cities.json, world.json `counties`) and 38 provinces (states.json, `states`), each
  owning at least one hex; city ids are 4-digit strings that start with their province's code and equal the world.json
  kab/kota geoids; `cell` unique per city and `footprint` = the kab/kota's own hexes plus its cell; `ranks` and
  `ranks_province` are 1..N permutations; one `growth_years` window in every row ending at nation.json `year` (a nation
  or kab/kota rate may be null; a province always has one; growth is a signed fraction, WARN beyond ±25%); nation yield
  `unit` is `idr`; lens `format` is one of `int|idr|pct|float|minutes|years|category`, `pct` values are signed fractions in
  -1..1, `values` match the grid and are null off Indonesian land, and the `wage` lens has `tags`; no web/data file
  holds a BPS key (only `<KEY>`). Its data-quality report also compares each city's and province's `gdp_by_industry`
sum with `gdp` (WARN above it by more than 0.5 %, NOTE below: "N/A"/"-" cells; not the nation, whose PDB includes
product taxes). It does not compare a lens with an interim, so "no 0 where the source is null" is
  covered by `tests/test_lenses.py` instead. A `counties.json` left over from the US fork is not read.
* **BPS interims.** `bps_regions` = `{provinces: [{code, name}], regencies: [{code, name, province, kind}]}` (38 + 514,
  current codes). `bps_api.indicators[key] = {var_id, title, unit, years: {"2025": {code: value | null}}}` where code is
  `"00"` (national), a 2-digit province or a 4-digit kab/kota; national rows come only from BPS's own national tables
  (P0: var 184, Kota+Desa, March, because var 621 has no national row). `pdrb = {years, adhb|adhk: {"2025": {code: row}}}`,
  `row = {A..RSTU, total}` in rupiah; kab/kota from the committed CSVs in `data/manual/pdrb`, provinces from var
  2268/2267, `"00"` from var 65 (national PDB). `bps_regions.json`, `bps_api.json` and `pdrb.json` are committed: without
  `BPS_API_KEY` those sources keep (or, for pdrb, read their province and national rows from) the committed interim, so a
  fresh clone builds the same data.

## world.json

```jsonc
{
  "version": 2,
  "grid": {"radius": 25, "cols": 117, "rows": 90},
  "width": 5002.0, "height": 3301.7, "margin": 200,
  "projection": {"kind": "cea", "lon0": 118.0, "min_x": -2556.2, "max_y": 674.5, "margin": 200},  // MapProjection.to_dict()
  "owner":  [int],   // -1 water, -2 foreign land (Malaysia, Timor-Leste, PNG, Brunei ...), >=0 index into states
  "county": [int],   // index into counties (the 514 kab/kota), -1 if none; >= 0 exactly where owner >= 0
                     // Every county owns >= 1 cell: one that wins no 4-of-7 majority takes the cell holding a point
                     // inside its largest polygon (centroid, else nearest interior point), in code order; if an
                     // earlier such county took it, or it is another county's only cell, the nearest free cell
                     // within 2 rings (distance, then index). That cell becomes land of the county and its state.
  "elev":   [int],   // metres. Land: mean of land samples only. Water: mean of the hex's ETOPO samples below sea
                     // level (its depth, <= 0); lakes: min(mean, 0); -4000 where ETOPO has no samples
  "elev_max": [int], // optional: metres, the highest land sample in the hex (0 for water); the art uses it for snow
  "water":  [int],   // 0 land, 1 ocean, 2 coast (next to land or shallower than 200 m), 3 lake
  "relief": [int],   // 0 flat, 1 hills, 2 mountains, 3 peaks (alpine). 0 for water. A hex whose lower 60% of land
                     // samples is flat lowland (spread < 60 m, under 400 m) is eased one class (valley floors)
  "cover":  [int],   // land-cover id (see tables.cover). 0 = unknown/none (water, foreign land)
  "island": [int],   // island id, >= 0 exactly where owner >= 0 (Indonesian land), else -1. Ids are numbered by hex
                     // count (0 = the largest). An island = geoBoundaries kab/kota outline rings that share a vertex
                     // or lie inside one another (holes and the enclaved kota that fill them); a hex takes the island
                     // of most of its 7 kab/kota samples, a sliver hex its land neighbours' most common island. Two
                     // neighbouring land cells with different ids are separated by a strait narrower than a hex: the
                     // map draws a water channel along their shared edge. The gap-fill never makes land of a water
                     // hex whose land neighbours are on two islands. Checked (pipeline check, builder "world") on
                     // Selat Bali, Madura, Lombok, Sunda, Bangka and Muli (Pulau Dolok).
  "pct": {           // share of the cell's land samples, 0..100 ints (Indonesian cells; 0 elsewhere)
    "forest": [int], "crop": [int], "pasture": [int], "grass": [int], "shrub": [int],
    "wetland": [int], "developed": [int]
  },
  "tables": {
    "water":  [{"id": 0, "name": "Land"}, {"id": 1, "name": "Ocean", "color": "#1b4266", "rule": "..."}, ...],
    "relief": [{"id": 0, "name": "Flat", "rule": "..."}, ...],
    "cover":  [{"id": 1, "key": "forest_deciduous", "name": "Hutan", "color": "#4f7a35", "igbp": [3, 4], "rule": "..."}, ...]
  },
  "states":   [{"fips": "11", "abbr": "ACEH", "name": "Aceh"}],            // the 38 provinces, BPS 2-digit code
  "counties": [{"geoid": "1101", "name": "Simeulue"}],                    // the 514 kab/kota, BPS 4-digit code
  "rivers":   [{"name": "Barito", "rank": 6, "pts": [x0, y0, x1, y1, ...]}]   // clipped to the map; no lake centerlines
}
```

Cover ids (fixed): 0 none · 1 forest_deciduous · 2 forest_evergreen · 3 forest_mixed · 4 scrub (scrub & desert) ·
5 grassland · 6 pasture · 7 cropland · 8 wetland · 9 urban · 10 barren · 11 ice.
Display names follow the Kemenhut land-cover classes (SNI 7645-1:2014), merged to what MODIS can tell apart: ids 1-3 all
read "Hutan" (same rule text; the Almanak shows them as one row), 6 pasture never occurs and is labelled "(tidak dipakai)"
and hidden from user lists. `tables.notes.cover` carries the general note.
Dominant cover per cell = the largest group among its land samples (MODIS IGBP classes, see `tables.cover[].rule`). A
cell is **urban** when built-up (IGBP 13) is at least the threshold share of its land samples.

## cities.json

The 514 kab/kota ("cities"), a list sorted by population, descending:

```jsonc
{
  "id": "3578",                   // BPS 4-digit kab/kota code
  "name": "Kota Surabaya",        // short name: BPS name, "Kota " kept for a kota, "Kabupaten"/"Kab. " never shown;
                                  // " (ABBR)" with the province abbr only when another row has the same short name
  "full": "Kota Surabaya",        // "Kabupaten <name>" for a kabupaten (6302 = "Kabupaten Kotabaru")
  "states": ["JATIM"], "metro": true, "capital": false,   // metro: kind == "kota"; capital: 3173 Kota Jakarta Pusat
  "province_capital": true,       // the kab/kota holding its province's ibu kota (capitals source,
                                  // data/manual/capitals/ibukota_provinsi.csv); exactly one per province (check fails
                                  // otherwise); 3173 is both capital and province_capital
  "x": 2169.6, "y": 1681.2,       // representative point of the largest polygon (its centroid when inside), map km
  "cell": 16133,                  // unique per city; banners anchor here (see below)
  "population": 2940265, "employed": 1561997,   // BPS 2790 (sum of age groups); employed = sum of the 3 job fields
  "gdp_population": 2925010,      // population in gdp_year (the per-capita denominator), null if BPS has none
  "yields": {"food": 9.9e11, "production": 2.4e14, "gold": 8.3e14, "science": 6.7e13, "culture": 1.3e13},  // rupiah
  "jobs": {"pertanian": 3173, "industri": 309064, "jasa": 1249760},  // BPS 2825 workers 15+, or null
  "unemployment": 0.0484,         // TPT / 100 (BPS 2824)
  "gdp": 8.3e14, "gdp_year": 2025,                       // PDRB ADHB total, rupiah; null if unpublished
  "gdp_by_industry": {"pertanian": 9.9e11, "pertambangan": null, "...": 0},  // by PDRB field; null = "-" in BPS
  "growth": 0.0587, "growth_years": [2024, 2025],         // PDRB ADHK total(y) / total(y-1) - 1
  "social": {                                             // panel-only indicators; each {value, year} or null
    "ipm": {"value": 86.33, "year": 2026}, "poverty": {"value": 0.0332, "year": 2026},   // poverty: fraction
    "rls": {"value": 11.31, "year": 2026}, "hls": {"value": 14.89, "year": 2026},        // years of schooling
    "aps_16_18": {"value": 0.8495, "year": 2025}, "literacy": null,                    // fractions; own year each
    "internet": {"value": 0.8916, "year": 2025},
    "wage": {"value": 5288796, "year": 2026, "kind": "UMK"}                            // rupiah/month; kind UMK | UMP
  },
  "footprint": [16133],                                   // land cells of the kab/kota, sorted (see below)
  "ranks": {"population": 6, "gdp": 3, "gdp_per_capita": 16, "growth": 64,
            "food": 418, "production": 5, "gold": 3, "science": 6, "culture": 7},   // among all 514; null if value null
  "ranks_province": {"population": 1, "...": 1},          // same keys, among the kab/kota of the same province
  "peers": ["3202", "3172", "..."]                        // ids of the 5 cities closest in population
}
```

US-only fields (`median_income`, `median_rent`, `home_value`, `rent_burden`, `counties`, `pop_series`,
`gdp_undisclosed`, `gdp_estimated`) are not written. The year each field uses is in nation.json `years` (the same for
every row).

* **`cell`**: the Indonesian land cell (`owner >= 0`) under (x, y), snapped to the nearest land cell (own province
  first, within 8 rings) when that is water or foreign land. Bigger cities choose first; a city whose cell is taken moves
  to the nearest free land cell within 6 rings (own province first). If there is none, it takes the nearest free water
  cell (banner over the sea). Every city has a unique `cell`; it need not be one of the city's own hexes.
* **`footprint`**: the land cells whose world.json `county` is this kab/kota, plus the city's own `cell` (never empty).
* **`ranks`** / **`ranks_province`**: 1 = highest, for `population`, `gdp`, `gdp_per_capita` (`gdp / gdp_population`, both of the PDRB year),
  `growth` (1 = fastest) and each yield key. `null` where the value is null; non-null ranks are a permutation of 1..N
  (N = rows with a value, overall or in the province), ties broken by population.
* **`peers`**: the 5 other cities whose population is closest to this one's, by ratio (|log(p / q)|), nearest first.

**Yields** are slices of PDRB ADHB (current prices, rupiah) by business field (see nation.json `yields` and
`gdp_letters`): food = A, production = B + C + F, gold = total, science = J + M,N, culture = R,S,T,U. A "-" (null) field
counts as 0 in these sums only when the row's total is published; a row without a total has every yield `null`.

**Growth** (cities, states and `nation.nation`): real PDRB growth, `ADHK total(y) / ADHK total(y-1) - 1`, a fraction,
with `growth_years = [y-1, y]` = the last two PDRB years, the same in every row and file; `y` equals nation.json
`year`. `null` where either total is unpublished. The nation's rate is BPS's national PDB (var 65), never a sum of provinces.

## states.json

A list of the 38 provinces in the same order as world.json `states`, each with the same economic fields as a city
(`population`, `gdp_population`, `employed`, `yields`, `jobs`, `unemployment`, `gdp`, `gdp_year`, `gdp_by_industry`,
`growth`, `growth_years`) plus `fips` (2-digit BPS province code), `abbr`, `name`, `ranks: {yieldKey: 1..38}` (1 = largest), and
`label: {x, y, angle, size}` (null for a province without hexes). Every figure is BPS's own province row (2-digit code),
**never a sum of its kab/kota**; `null` where BPS publishes none. `label` is an optional suggested anchor for the big
province name: `angle` in degrees clockwise, `size` a suggested font height in map km, clamped to 14..110 km. The
frontend may compute its own.

Also, per province:

```jsonc
"land": {"forest": 0.133, "crop": 0.569, "pasture": 0.0, "grass": 0.223, "shrub": 0.0, "wetland": 0.023,
         "developed": 0.052},   // or null
"energy": {"unit": "MW", "total": 30530, "by_type": {"...": 0}, "sites": {"...": 0}, "note": "..."}  // optional
```

* **`land`**: land-cover shares as **0..1 fractions**: the mean of world.json `pct` over the province's cells
  (`owner == index`) that have land-cover samples (`cover > 0`). `null` for a province without such cells.
* **`energy`**: MW summed from resources.json items whose `state` is the province, for every resource type with unit
  `MW` (`0` = no mapped site). **It only counts the mapped sites above each type's threshold**, so it is **not** the
  province's total generating capacity; `note` says so. The key is **absent** while resources.json is not built (or
  holds no Indonesian sites).

## nation.json

```jsonc
{
  "vintage": "BPS WebAPI, retrieved 2026-11-30", "year": 2025,     // year = the PDRB year (gdp_year, growth end)
  "years": {"gdp": 2025, "population": 2026, "unemployment": 2025, "jobs": 2025},  // year used per field, all rows
  "gdp_vintage": "BPS, Tinjauan Regional ...",
  "nation": { /* same economic shape as a city, from BPS national rows ("00"): PDB from var 65 (total = published PDB,
                 incl. product taxes less subsidies), P0 from var 184; null where none is published (jobs, employed):
                 never a sum of provinces. Plus "social": {"ipm"|"poverty"|"rls"|"hls": {"2025": 75.9, ...}}, the
                 national rows by year (poverty a fraction), for the panels' "vs nasional" in the area's own year */ },
  "yields": [{"key": "food", "icon": "y-food", "emoji": "🌾", "label": "Pangan", "color": "#7fbf3f",
              "unit": "idr", "letters": ["A"], "industries": ["pertanian"], "description": "..."}],
  "industries": {"pertanian": "Pertanian", "industri": "Industri Pengolahan", "jasa": "Jasa"},   // `jobs` keys
  "gdp_industries": {"pertanian": "Pertanian, Kehutanan, dan Perikanan", "...": "..."},          // `gdp_by_industry` keys
  "gdp_letters": {"pertanian": "A", "...": "...", "jasa_perusahaan": "MN", "jasa_lainnya": "RSTU"}  // BPS field letters
}
```

`unit: "idr"` = rupiah per year. Each yield's `description` names its PDRB field letters.

## lenses.json

Produced by `pipeline/build/lenses.py` (UI copy in Bahasa Indonesia).

```jsonc
{
  "vintage": "BPS ...",
  "groups": [{"id": "penduduk", "name": "Penduduk"}, {"id": "ekonomi", "name": "Ekonomi"}, {"id": "pendidikan", "name": "Pendidikan"}],
  "lenses": [{
    "id": "pdrb_per_capita", "group": "ekonomi", "name": "PDRB per kapita", "icon": "l-income", "emoji": "💵",
    "unit": "rupiah per orang per tahun", "format": "float|idr|pct|years", "scale": "log|linear",
    "domain": [13000000, 400000000],   // 2nd-98th percentile of the cell values, rounded outward (log: positive values only)
    "ramp": ["#..", "..."], "higher_is": "good|bad|neutral", "source": "pdrb", "description": "...",
    "values": [number|null],           // per cell; null = no data (never 0), null on water and foreign cells
    "note": "...",                     // optional: legend caveat (mixed years; wage: UMP)
    "tags": [string|null]              // optional, aligned with values: "UMP" on `wage` cells whose kab/kota uses the UMP
  }]
}
```

`pct` values are 0..1 fractions (poverty and TPT are divided by 100 from BPS percent); `idr` = rupiah. Groups only
appear when they have a lens.

| id | group | format, scale, higher_is | value |
|---|---|---|---|
| `density` | penduduk | float, log, neutral | BPS population ÷ `geoboundaries.area_km2` (people / km²) |
| `pdrb_per_capita` | ekonomi | idr, log, good | `gdp / gdp_population` exactly as `cities.json` (PDRB ADHB and population of the same, latest PDRB year) |
| `growth` | ekonomi | pct, linear, good | `cities.json` `growth` (ADHK, latest two years); can be negative |
| `poverty`, `tpt` | ekonomi | pct, linear, bad | BPS `poverty_pct`, `tpt` ÷ 100 |
| `wage` | ekonomi | idr, linear, good | 2026 UMK, else the province UMP; `tags` = `"UMP"`; `note` explains; exempt from the 90 % rule |
| `ipm` | pendidikan | float, linear, good | BPS IPM |
| `rls`, `hls` | pendidikan | years, linear, good | BPS rata-rata / harapan lama sekolah |
| `aps_16_18`, `literacy`, `internet` | pendidikan | pct, linear, good | education interim (`melek_huruf` → `literacy`) |

**Inclusion rule.** Each kab/kota uses its latest non-null value of the indicator (education: the value's own year,
`other_years.get(code, year)`). The lens year is the latest of those years. A lens is **omitted** when fewer than 90 %
of the 514 kab/kota have a value (`wage` is exempt). If any kab/kota value is from an older year than the lens year,
`note` says so (year and number of kab/kota). With today's data `aps_16_18` (65 %) and `literacy` (60 %) are omitted.

**Cell value** = mean of the kab/kota values under the hex's 7 `county_samples` (equal weight per sample = area-weighted;
samples without kab/kota or value are skipped; all skipped → null). Kab/kota that are the most common sample of no hex
would never show, so a hex whose owner (`world.county`) is not among its samples, or is the main sample of no hex
anywhere, takes its owner's value instead (50 cells today, one hex or more for every kab/kota). `tags`: `"UMP"` when more
than half of the contributing samples are kab/kota on the UMP.

## resources.json

Power plants only (mines and oil & gas are future work). Source: WRI Global Power Plant Database v1.3 (`wri_gppd`),
rows with `country == "IDN"`. UI text is Bahasa Indonesia. Known coordinate errors are corrected in the source step
(`wri_gppd.COORD_FIX`): Kamojang 1-3 and 4 (GPPD -6.42, 107.46, in Kab. Karawang) are moved to the Kamojang geothermal
field, about -7.14, 107.79, which the outlines place in Kab. Bandung (3204).

```jsonc
{
  "types": [{"id": "coal_plant", "name": "PLTU batubara", "category": "energy",
             "emoji": "🏭", "icon": "r-coal_plant", "color": "#5a5a5a",
             "unit": "MW", "description": "...", "source": "wri_gppd"}],
  "items": [{"type": "coal_plant", "name": "PLTU Suralaya", "x": 1234.5, "y": 2345.6, "cell": 4321,
             "value": 3400, "detail": "PLN -.PT Indonesia Power",
             "state": "BANTEN", "cbsa": "3672"}]
}
```

Types (`category: "energy"`, `unit: "MW"`), in rank order (only types with at least one item are listed; v1.3 has no
Indonesian solar or wind plants, so those two are absent today): `hydro` (PLTA, at least 100 MW), `coal_plant` (500),
`gas_plant` (500), `geothermal` (50), `wind` (50), `solar` (50). **Capacity is summed per fuel per hex** (the database
files the units of one complex as separate plants) and the threshold applies to that sum; an item with several plants is
named `"<largest> (+n)"`. `value` = the summed MW, rounded.

Each item also has `"cbsa"`: the key keeps its usaciv name but holds the **kab/kota code** (also a cities.json `id`)
of the item's **largest plant's own position** (its original lon/lat, before any hex snapping), by point-in-polygon on
the geoBoundaries ADM2 outlines (`geoboundaries` interim); a position in no outline (coastal/offshore) takes the kab/kota
whose outline is nearest within 30 km, else the kab/kota at the hex's centre (`world.counties[world.county[cell]]`), or
`null`. It is deliberately not the hex centre's kab/kota: a 15 km hex often straddles several (Paiton is in
Probolinggo 3513, its hex centre in Situbondo). `"state"` is the **province abbr** (`PROVINCE_ABBR`) of that kab/kota
(code prefix), so the two always agree; it can differ from the hex's owner (`world.owner[cell]`), which is used only when
`cbsa` is `null` or its province has no hex. A plant in a sea or foreign hex snaps to the nearest Indonesian land hex up
to 2 hexes away, else it is dropped (the build log counts both). `x`/`y` are the capacity-weighted mean position, or the
hex centre when that falls outside the item's `cell`.

Items are the meaningful sites only (thresholds are in each type's `description`). The frontend draws at most
one icon per cell at low zoom (the highest-ranked type wins) and may show more when zoomed in.

```jsonc
"summary": {
  "note": "Hanya jumlah pembangkit yang dipetakan ...",
  "national": {"coal_plant": {"count": 20, "value": 20000, "unit": "MW"}},
  "states":   {"JABAR": {"coal_plant": {"count": 2, "value": 1500, "unit": "MW"}, "...": {}}}   // only types present
}
```

`summary.national` has every type in `types`; `summary.states` has, per province abbr with at least one item, the types
present there. `value` is the sum of the items' `value` (all MW types are additive).

## counties.json

Removed. The per-county table was a US layer; the Indonesian fork keeps its 514 kab/kota in cities.json and the lenses.
Any `web/data/counties.json` still on disk is stale and `check` ignores it.

## Removed US data files

`citizens.json`, `districts.json`, `infrastructure.json`, `military.json`, `trade.json`, `wonders.json` and
`disasters.json` (and `counties.json`, above) were US layers. Nothing in the Indonesian app loads them; they are not
built, `check` ignores them, and the City View works without them. `app.loadData(name)` remains for extensions.

## sources.json

A list of `{id, title, publisher, homepage, license, description, used_for, vintage, files: [{file, url, retrieved, sha256, bytes}]}`,
one entry per registered source (`pipeline/sources/`, ordered by id), including the committed-CSV sources
(`ManualCsvSource`: `capitals`, `education`, `pdrb`, `region_crosswalk`, `wages`), whose files are copied into `data/raw/<id>/` with
a manifest entry (url and retrieved from the CSV's `.meta.json`) so they carry a sha256 like any download. Today's ids:
`bps_api`, `bps_regions`, `capitals`, `education`, `etopo`, `geoboundaries`, `landcover`, `natural_earth`, `pdrb`,
`region_crosswalk`, `wages`, `wri_gppd`. `files` lists only files the latest `process()` used (`_files`), or every
manifest entry if the source didn't say. A file saved by `download_prefix()` has a `partial` note in the manifest, and
its `sha256`/`bytes` describe the saved part. A manifest URL never holds the BPS key (stored as `<KEY>`).

## Browser module boundaries (web/js)

* `world.js`: `prepareWorld(world, cities, extras) → w` with `w.grid`, `w.raw`, `w.stateColor[]`, `w.cityByCell: Map<cell, city>`,
  `w.straitLines` (flat [x0, y0, x1, y1, ...] hex edges between land cells of different islands; map.js and the minimap
  draw them as water channels);
  `applyLens(w, lens, band = null)` sets `w.colors`/`w.rgb`; exports `WATER = -1`, `FOREIGN = -2`.
* `camera.js`: `Camera` with `fit()`, `toScreen()`, `toWorld()`, `zoomAt()`, `panBy()`, `centerOn()`, `flyTo(x, y, scale, ms)`,
  `step(dt) → bool stillMoving`, `view()`.
* `render/*`: map drawing and banners. `main.js` owns input, state and wiring. `ui/*` owns DOM panels.
* The `state` object (owned by `main.js`, read by `render/*`): `cities`, `lens` (a lenses.json lens or null = terrain),
  `band` (`[t0, t1]` in normalised lens units 0..1, or null: cells outside are dimmed, see `applyLens`), `hoverCell`,
  `selectedCity` (a city object or null), `selectedState` (a state index, abbr, fips or `{index|abbr|fips}`, or null;
  resolved with `world.js` `stateIndex(w, ref)`), `showResources`.
* `render/snapshot.js`: `renderToCanvas(target, cam, w, state, nation, opts) → {cam, hits}` draws a full frame off-screen
  (share images, OG cards) without touching the on-screen cache. `target` is a canvas, OffscreenCanvas or 2D context;
  `opts`: `banners = true`, `overlay = true`, `dpr = 1`, `fit = "contain"|"cover"|"same"`, or an explicit `scale`, `x`, `y`.

## Browser extension API (window.__app; main.js "extension API", app/api.js)

Extensions live in `web/js/ext/<name>/index.js` and export `install(app)`; `ext/index.js` loads `cityView` (the US fork's `advisors` and
`layers` extensions are not part of the Indonesian app). The API:

**Data.**
* `app.data.<name>`: the core files (`world`, `cities`, `states`, `nation`, `lenses`, `resources`, `sources`) are loaded
  before anything runs. Optional files: `undefined` until loaded, `null` when missing (404) or invalid.
* `app.loadData(name) → Promise<data | null>`: loads `data/<name>.json` once (cached promise; later calls return the same
  promise) and sets `app.data[name]`. Emits `"data"` `{name, data}` when it arrives. Nothing is requested automatically: the
  Indonesian build has no optional data files yet.

**Static map layers** (art that belongs in the cached map, drawn once per cache render):

```js
const off = app.registerStaticLayer({
  id: "roads",                 // unique; registering the same id again replaces the layer
  z: 55,                       // where it draws among the built-in steps (app.layerZ / render/map.js Z)
  draw(ctx, vp, w, o) {},      // required. ctx starts in world km (saved/restored around the call)
  visible() { return on; },    // optional; false = not drawn, not hit-tested (part of the cache key)
  sig() { return "v1"; },      // optional; any string that changes when the art must re-render (cache key)
  minRpx: 6, maxRpx: Infinity, // optional zoom range in hex radius css px (drawn when minRpx <= Rpx < maxRpx)
  hit(xKm, yKm, Rpx) { return item | null; },   // optional hover / click test, pointer in world km
  tooltip(item) { return "<b>html</b>" | {text: "plain"} | null; },  // optional; a string is HTML: escape data yourself
  click(item, ev) { return true; },             // optional; true consumes the click (see below)
  warm(ctx, vp, w, o) {},      // optional; paint sprites for vp's zoom in idle time (stamps may land anywhere)
  snapshot: true,              // default true: drawn into share images too
});
off();   // or app.unregisterStaticLayer("roads" | layer)
```

* `o` = `{Rpx, s, dpr, lod, lens, selectedCity, showResources, snapshot, app, cells, range: {r0, r1, c0, c1},
  world(), screen(), toScreen(x, y) → [css px]}`. `cells` are the visible cell indices; `o.screen()` switches ctx to
  screen css px of the cache canvas (use `o.toScreen`), `o.world()` back. Use sprites (`render/art/sprites.js`
  getSprite/drawSprite) for anything richer than a few paths.
* Built-in z steps: `WATER 10`, `LAND 20` (land tiles), `GRID 30`, `GLYPHS 40` (terrain), `RIVERS_BORDERS 50`, `CITIES 60`
  (city tiles), `FOG 70` (edge mist), `RESOURCES 80` (screen-space icons), `LABELS 90` (state names). A layer with z
  between two steps draws after the lower one; equal to a step = right after it. Suggested slots: 45 terrain
  improvements, **55 roads and rail**, 58 restricted ground / protected land hatching, **65 sites** (ports, airports,
  forts, wonders, plaques), **85 trade routes** (above resources, under state names).
* The cache key includes every layer's id, `visible()` and `sig()`, so toggling or restyling re-renders the cache and
  nothing else does. Errors in `draw`/`hit`/`sig`/... are logged once per layer and the layer is skipped.
* **Performance**: nothing may animate continuously (an idle map draws no frames); keep each layer under ~3 ms per cache
  render at typical zooms (time it with `drawStatic(..., {layers: app.staticLayers(), timings: T})`: it reports
  `layer:<id>`); precompute geometry once (not per draw); cull to `vp`.
* `app.staticLayers()` lists the registered layers; `app.hitLayer(mx, my)` (screen css px) → `{layer: id, item} | null`.

**Hover and click.** The hover tooltip asks the layers (highest z first, only those drawn at the current zoom) after the
city banners: the first non-null `hit()` wins and its `tooltip(item)` is shown (the cell tooltip otherwise). The
`"hover"` event payload is `{cell, city, resource, x, y, layer, item}` (`layer` = id or null). A click builds
`ev = {cell, city, resource, state, x, y, pointerType, layer, item}`; outside a mode the layer's `click(item, ev)` goes
first (true consumes it), then the `"mapclick"` handlers, then the default (select city/state). While a mode is active
(City View, advisors) the `"mapclick"` handlers go first and the layer's `click` only after them.

**Map toggles.** `app.ui.addMapToggle({id, label, icon, get() → bool, set(on), title?, default?}) → remove()`: a switch
in the "Map" menu next to the Resources toggle in the lens dock (one button + a small menu, so it fits phones). `set` is
yours (flip the state your layer's `visible()` reads); main redraws. The hash key `layers` lists the switches that are on
(`#layers=roads,rail,military`, `layers=none`) and is written only while some switch differs from its default; switches
added after load are set from it, and ids whose extension has not loaded yet stay in the URL. `app.ui.mapToggles()` →
`[{id, label, on}]`. `app.ui.setMapToggle(id, on) → bool` switches one from code exactly as the menu would (redraw,
hash), e.g. an advisor's "show roads, rail and forts" button; false if no toggle has that id (yet).

**URL.** Core keys: `lens`, `city` (4-digit BPS kab/kota code, e.g. `3578`), `state`, `at`, plus extension keys
(`layers`, ...).
* `#state=` accepts a 2-digit BPS province code (`35`), an abbreviation (`JATIM`, `jatim`) or a province name
  (`Jawa Timur`); a link keeps the form it was opened with.
* `at=x,y,z`: `x`, `y` = the map-km point at the centre of the screen (rounded), and `z` = **log2(camera scale ÷
  home-fit scale)**, the zoom relative to the "whole country fits" view: `0` = home framing, `1` = twice as close,
  negative = zoomed out past it. It is relative so a link frames the same area on any screen size; it is *not* the
  absolute scale (css px per km) that `app.flyTo(x, y, scale)` and `camera.scale` use. Convert with
  `scale = fitScale × 2^z`. `at` is written only once the user (or an extension) has moved the camera.
* When the hash is written: during a fly-to the link names the **destination** right away (within one 350 ms debounce
  of the flight starting); after a pan or wheel zoom it catches up 350 ms after the camera settles; `app.setMode`
  writes it on the next task. Lens, selection and mode changes push a history entry (Back undoes them); camera moves
  replace the current one. `app.hash.flush()` writes immediately (Share calls it before copying).

**Optional state and debug handles** (not data contracts; don't rely on them from other extensions without asking):
* `state.cityBadges`: an optional `Map<city id, {label, color: "#rrggbb"}>` that `render/banners.js` reads to draw a
  city-type tab on banners that show their yield row. Nothing fills it in the Indonesian build (no districts.json);
  absent = no tabs.
* `app.cityView.model`: read-only getter on the City View's current model (debugging).

**Who reads which fields.** The City View (`web/js/ext/cityView`) reads cities.json (economy, `social`, `ranks`,
`ranks_province`, `peers`), states.json and nation.json (`nation`, incl. `social`); update it when renaming a field in
those files.

**Lenses.** Legend ticks print numbers only (plus short units: %, $, min, /km²); a longer `unit` is printed once under
the ticks, so keep `unit` a plain phrase ("adherents per 100 residents"), not part of the number. `lens.note` is shown in the legend; `format: "category"` lenses get a swatch legend (see lenses.json).
