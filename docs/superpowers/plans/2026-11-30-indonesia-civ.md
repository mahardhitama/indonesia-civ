# indonesia-civ Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fork usaciv into a Bahasa Indonesia strategy-map of Indonesia's 514 kab/kota and 38 provinces, with economy + education lenses, from BPS and other open data.

**Architecture:** Copy `reference/usaciv/` to the repo root and keep its shape: stdlib-only Python pipeline (`source → interim → builder → web/data`), static ES-module/Canvas site, `docs/DATA_CONTRACTS.md` as the contract, `pipeline check` as the gate. US sources/builders/extensions out of scope are deleted; Indonesian sources are added (BPS WebAPI, geoBoundaries, committed CSVs transcribed from BPS publications and governor decrees, WRI power plants). The browser changes only where it is US-specific, plus translation.

**Tech Stack:** Python ≥ 3.11 stdlib via `uv`; `unittest`; plain JS ES modules + Canvas 2D; extraction-only scripts may use `pdfplumber` (separate `uv` group, never imported by `pipeline/`).

**Spec:** `docs/superpowers/specs/2026-11-30-indonesia-civ-design.md` (read it first; this plan argues from it).

## Global Constraints

- `pipeline/` imports the Python standard library only. Non-stdlib tools live in `tools/extract/` under `[dependency-groups] extract = ["pdfplumber"]`.
- `null` = no data. Never write `0` or a province value as a stand-in for a missing kab/kota value.
- Hex radius **15 km** (`HEX_RADIUS_KM = 15.0`), margin 200 km, pointy-top odd-r grid (unchanged `hexgrid.py`).
- Projection: equal-area. Use **Lambert cylindrical equal-area, standard parallel 0°, central meridian 118°E**, spherical R = 6371.0088 km (same constant as `geo.py`).
- Region ids: BPS codes. kab/kota `id` = 4-digit string (e.g. `"3578"`), province code = 2-digit string (e.g. `"35"`), current (post-2022, 38-province) codes.
- Counts that `check` enforces: **514** kab/kota in `cities.json`, **38** provinces in `states.json`, every one matched to ≥ 1 boundary polygon.
- `BPS_API_KEY` comes from the environment, else from repo-root `.env`. Never log, print, commit or embed it in a URL saved to a manifest (manifests store the URL with the key replaced by `<KEY>`).
- BPS API: at most 1 request / 2 s; on HTTP 429 back off 20 s × attempt, up to 6 attempts.
- UI copy, Almanac and help in Bahasa Indonesia; numbers with `id-ID` (`Rp`, `rb / jt / M / T`, decimal comma).
- Keep Karpathy's MIT notice in `LICENSE` above ours. Never copy real game names/art.
- Tests: `uv run python -m unittest discover -s tests`. Gate: `uv run python -m pipeline check` (exit 0, no FAIL).
- `reference/usaciv/` is never modified.

## Review Focus

1. **Name collisions between kab and kota** ("Bandung" vs "Kota Bandung", "Kota Baru" = *Kabupaten* Kotabaru in Kalsel, "Kota Bekasi" vs "Bekasi"): a wrong join silently swaps two regions' data. Test in Task 3.
2. **Papua 2022 split:** BPS tables older than 2023 use old codes (91xx/94xx) for kab now in provinces 92–96. A join on old codes drops or misfiles ~40 kab. Test in Task 3 (crosswalk) and Task 6 (BPS rows remapped).
3. **Tiny/island kab/kota with no land cell** (Kepulauan Seribu, Kota Magelang, Talaud): they must still get a unique banner cell and a non-empty `footprint`. Test in Task 9.
4. **Mixed years:** a lens whose kab/kota values come from different years must say so in `note`; growth must use the same two years for every row. Test in Task 11.
5. **BPS suppressed / dash values** (`"-"`, `"…"`, `""`, `"NA"`) must parse to `null`, never `0`. Test in Task 6 and Task 7.

---

### Task 1: Fork and prune

**Files:**
- Create (copy from `reference/usaciv/`): `pipeline/`, `web/`, `tests/`, `docs/DATA_CONTRACTS.md`, `pyproject.toml`, `uv.lock`, `LICENSE`, `README.md`
- Modify: `.gitignore`, `pyproject.toml`, `LICENSE`
- Delete (from the copy): sources `acs bea_gdp bls_qcew cbsa_delineation cdc_places census_boundaries census_gazetteer dmdc eia_860m eia_coal eia_shale_plays faf5 ipeds mirta msha_mines nlcd noaa_billion nps nps_visits nrhp_nhl nsf_herd oldcc openfema pep transport_hubs usrc_2020 _resource_util`; builders `citizens counties disasters districts growth infrastructure military trade wonders yields`; tests for each deleted module (`test_citizens test_city_view test_county_lenses test_districts test_gdp_fill test_growth test_infrastructure test_military test_trade test_wonders`); `web/js/ext/advisors`, `web/js/ext/layers`, `web/dev/trailer`, `docs/images`.
- Keep but stub until rewritten: builders `world cities states lenses resources catalog` (Tasks 9–12 rewrite them); set each stub's `REQUIRES = []`, `PRODUCES` unchanged, `build()` raising `NotImplementedError("rewritten in plan task N")`.

- [ ] **Step 1:** Copy the files, delete the list above, `web/js/ext/index.js` loads only `cityView` (decided in Task 15).
- [ ] **Step 2:** `pyproject.toml`: `name = "indonesia-civ"`, description in Indonesian, add `[dependency-groups] extract = ["pdfplumber"]`. `LICENSE`: Karpathy's MIT text unchanged, then `Copyright (c) 2026 indonesia-civ contributors` paragraph.
- [ ] **Step 3:** `.gitignore`: append usaciv's entries; then `data/interim/*` with `!data/interim/bps_api.json`; keep `.env`.
- [ ] **Step 4:** Fix `tests/test_builders.py::RealRegistryTest` and `tests/test_builder_checks.py` to the remaining builder set.
- [ ] **Step 5:** Run `uv run python -m unittest discover -s tests` → all pass (hexgrid, store, fetch, check, builders). `uv run python -m pipeline list` prints sources `etopo natural_earth` and the six builders.
- [ ] **Step 6:** Commit `chore: fork usaciv and prune out-of-scope layers`.

### Task 2: Projection, env, BPS client

**Files:**
- Modify: `pipeline/core/geo.py` (add `CylindricalEqualArea`; `MapProjection` uses it)
- Create: `pipeline/core/env.py`, `pipeline/core/bps.py`
- Test: `tests/test_geo.py`, `tests/test_bps.py`

**Interfaces:**
- Produces: `CylindricalEqualArea(lon0=118.0, lat_ts=0.0)` callable `(lon, lat) -> (x_km, y_km)`, `.inverse(x, y) -> (lon, lat)`. `MapProjection(min_x, max_y, margin)` unchanged API, `to_dict()` adds `"kind": "cea", "lon0": 118.0`.
- Produces: `env.get(name: str) -> str | None` (environment first, then repo-root `.env`, `KEY=value` lines, quotes stripped).
- Produces: `bps.BpsClient(key: str, sleep=time.sleep)`, `.get(path: str) -> dict` (path after `/v1/api/`, appends `/key/<key>/`), `.redacted(url) -> str`; `bps.parse_value(s) -> float | None`; `bps.RateLimited` exception.

- [ ] **Step 1: Failing tests**

```python
def test_cea_roundtrip(self):
    p = CylindricalEqualArea()
    for lon, lat in [(95.3, 5.5), (141.0, -9.1), (106.8, -6.2)]:
        x, y = p(lon, lat); lo, la = p.inverse(x, y)
        self.assertAlmostEqual(lo, lon, 6); self.assertAlmostEqual(la, lat, 6)
def test_cea_equal_area(self):  # 1°×1° cell area at equator vs at 10°S scales with cos(lat) exactly
    p = CylindricalEqualArea()
    a = lambda lat: abs((p(119, lat+1)[1]-p(119, lat)[1]) * (p(119, lat)[0]-p(118, lat)[0]))
    self.assertAlmostEqual(a(-10.5)/a(-0.5), math.cos(math.radians(-10))/math.cos(0), 3)
def test_parse_value(self):
    for s in ["-", "…", "", "NA", None]: self.assertIsNone(parse_value(s))
    self.assertEqual(parse_value("12,5"), 12.5); self.assertEqual(parse_value("1.234,5"), 1234.5); self.assertEqual(parse_value(7), 7.0)
def test_429_backoff(self):  # fake opener raises 429 twice then returns {"status":"OK"}; sleeps recorded
    ...; self.assertEqual(slept[-2:], [40, 2])   # 20×attempt backoff, then the 2 s pacing
def test_key_redacted(self):
    self.assertNotIn("SECRET", BpsClient("SECRET").redacted("https://webapi.bps.go.id/v1/api/x/key/SECRET/"))
def test_env_file(self):  # tmp .env with BPS_API_KEY="abc" and no environ var → "abc"
```

- [ ] **Step 2:** Run `uv run python -m unittest tests.test_geo tests.test_bps` → FAIL (names undefined).
- [ ] **Step 3:** Implement. `parse_value`: strip, `None` for the null tokens above; if both `.` and `,` present treat `.` as thousands; lone `,` is decimal. `BpsClient.get` uses `urllib.request` with `User-Agent: indonesia-civ`, sleeps 2 s before each request, raises `RateLimited` after 6 × 429.
- [ ] **Step 4:** Tests pass.
- [ ] **Step 5:** Commit `feat(core): equal-area projection, .env reader, throttled BPS client`.

### Task 3: Region registry and committed-CSV sources

**Files:**
- Create: `pipeline/core/manual.py` (`ManualCsvSource`), `pipeline/sources/bps_regions.py`, `pipeline/sources/region_crosswalk.py`, `data/manual/region_crosswalk/region_crosswalk.csv` + `.meta.json`
- Test: `tests/test_regions.py`

**Interfaces:**
- Produces: `ManualCsvSource(Source)` with class attr `files: list[str]`; `fetch()` copies each `data/manual/<id>/<file>` into `data/raw/<id>/` through the manifest (sha256, bytes, `url` = the sidecar's `url`, `retrieved` = sidecar's `retrieved`); `rows(file) -> list[dict[str, str]]`; `meta(file) -> dict`. Sidecar `<file>.meta.json` keys: `title, publisher, url, table, year, retrieved, license, corrections: [{row, column, from, to, reason}]`.
- Produces interim `bps_regions`: `{"provinces": [{"code": "35", "name": "Jawa Timur"}], "regencies": [{"code": "3578", "name": "Kota Surabaya", "province": "35", "kind": "kota"|"kabupaten"}]}` — from BPS `domain/type/prov` and `domain/type/kabbyprov` (`prov=<code>`) endpoints.
- Produces interim `region_crosswalk`: `{"by_shape_name": {"Kota Bandung": "3273", "Bandung": "3204", "Kota Baru": "6302", "Waduk Cirata": null, ...}, "old_codes": {...}}`.

- [ ] **Step 1: Failing tests** (run against the committed CSV + a fixture `bps_regions` interim in `tests/fixtures/`)

```python
def test_crosswalk_covers_all_514(self):  # every code in fixture regencies appears exactly once as a value
def test_waduk_units_are_null(self):     self.assertIsNone(xw["Waduk Cirata"]); self.assertIsNone(xw["Wadung Kedungombo"])
def test_kab_kota_collisions(self):
    self.assertEqual(xw["Bandung"], "3204"); self.assertEqual(xw["Kota Bandung"], "3273")
    self.assertEqual(xw["Kota Baru"], "6302")        # Kabupaten Kotabaru, Kalimantan Selatan
    self.assertEqual(xw["Bekasi"], "3216"); self.assertEqual(xw["Kota Bekasi"], "3275")
def test_papua_old_codes(self):  # every old 91xx/94xx code of a kab now in provinces 92–96 maps to a current code
def test_manual_manifest(self):  # fetch() into a temp RAW writes sha256 matching the file and url from the sidecar
```

- [ ] **Step 2:** Tests fail.
- [ ] **Step 3:** Build the CSV (columns `shape_name, code, note`): one row per geoBoundaries ADM2 `shapeName` (519 rows; 5 non-regency units → empty code). Match names to BPS `regencies` by normalising (`lower`, drop `kabupaten `, collapse spaces/hyphens); every ambiguous or unmatched name resolved by hand with a `note`. Add a second CSV `papua_codes.csv` (`old_code, code`) from BPS's 2023 code change.
- [ ] **Step 4:** `uv run python -m pipeline fetch bps_regions region_crosswalk && uv run python -m pipeline process bps_regions region_crosswalk`; tests pass; fixture regenerated from the real interim (514 / 38).
- [ ] **Step 5:** Commit `feat(sources): BPS region registry and boundary crosswalk`.

### Task 4: Boundaries and neighbours

**Files:**
- Create: `pipeline/sources/geoboundaries.py`
- Modify: `pipeline/sources/natural_earth.py` (keep countries, lakes, rivers, coastline; bbox 90–146°E, 15°S–10°N; drop US roads/rail)
- Test: `tests/test_boundaries.py`

**Interfaces:**
- Produces interim `geoboundaries`: `{"regencies": [{"code": "3578", "shape_name": str, "area_km2": float, "rings": [[[lon, lat], ...]]}]}` (`area_km2` computed in the equal-area projection; used for density) from the ADM2 *simplified* GeoJSON (`https://www.geoboundaries.org/api/current/gbOpen/IDN/ADM2/` → `simplifiedGeometryGeoJSON`; licence CC BY 3.0 IGO; source BPS/WFP/OCHA, 2020), codes joined via `region_crosswalk`.

- [ ] **Step 1: Failing tests:** `test_all_514_codes_have_rings` (fixture: 3 shapes incl. one waduk → waduk dropped, others coded); `test_rings_are_lonlat` (all lon in 94–142, lat in −12–7).
- [ ] **Step 2–4:** Fail → implement (`geo.load_geojson`, `geo.geojson_rings`) → pass. Real run: `process geoboundaries` prints `514 regencies, 5 non-regency shapes dropped`.
- [ ] **Step 5:** Commit `feat(sources): geoBoundaries ADM2 and Indonesian Natural Earth extent`.

### Task 5: Land cover (time-boxed, with fallback)

**Files:**
- Create: `pipeline/sources/landcover.py` · Test: `tests/test_landcover.py`

**Interfaces:**
- Produces interim `landcover`: `{"step_deg": float, "lon0": float, "lat0": float, "cols": int, "rows": int, "rows_data": [str], "legend": {char: cover_id}}` (same row-string idea as usaciv `nlcd`), cover ids are usaciv's fixed 0–11; or `{"unavailable": true, "reason": str}`.

- [ ] **Step 1:** Spend ≤ 2 h finding a global land-cover raster fetchable as plain text or uncompressed GeoTIFF at ~2 km over 94–142°E, 12°S–7°N with an open licence (candidates: ESA WorldCover via a WCS text/plain export; Copernicus CGLS-LC100; MODIS MCD12Q1 via an open WCS). Record what was tried in the module docstring.
- [ ] **Step 2: Failing test:** `test_class_mapping` — the chosen product's tree classes → 2 (evergreen), cropland → 7, built-up → 9, wetland/mangrove → 8, bare → 10, snow/ice → 11, water → 0.
- [ ] **Step 3:** Implement; or, if nothing qualifies, `process()` returns `{"unavailable": true, ...}` and the world builder (Task 9) sets `cover` from relief only (land → 2 evergreen forest, `pct` all `null`), with the Almanac saying the terrain art is schematic.
- [ ] **Step 4:** Tests pass. **Step 5:** Commit `feat(sources): land cover (or documented fallback)`.

### Task 6: BPS API indicators

**Files:**
- Create: `pipeline/sources/bps_api.py` · Test: `tests/test_bps_api.py`, fixture `tests/fixtures/bps_var_621.json`

**Interfaces:**
- Consumes: `BpsClient`, `parse_value`, `region_crosswalk.old_codes`.
- Produces interim `bps_api` (committed): `{"indicators": {"<key>": {"var_id": int, "title": str, "unit": str, "years": {"2024": {"3578": 4.12 | null, ...}}}}, "vintage": "BPS WebAPI, retrieved <date>"}`.
- Indicator keys and var ids (domain `0000`; confirm each title on first fetch, fail loudly on mismatch):
  `ipm` 7 · `poverty_pct` 621 · `tpt` 2824 (total, both sexes) · `workers_by_field` 2825 (kept for the panel only) · `population` 2790 (sum of age groups). RLS / HLS: search `list/model/var` for "Rata-rata Lama Sekolah"/"Harapan Lama Sekolah" by kab/kota first; if absent from domain `0000`, they come from Task 8.
- Fetch the latest 3 years available per var. If `BPS_API_KEY` is missing and the committed interim exists, `fetch()` and `process()` keep the committed interim and print a NOTE.

- [ ] **Step 1: Failing tests:** `test_parse_var_table` (fixture → `years["2024"]["3578"] == 4.12`); `test_dash_is_null`; `test_old_papua_code_remapped` (fixture row `9101` lands under its current code); `test_title_mismatch_raises`; `test_no_key_keeps_committed`.
- [ ] **Step 2–4:** Fail → implement (BPS `list/model/data/lang/ind/domain/0000/var/<id>/th/<th>` returns `datacontent` keyed `vervar+var+turvar+tahun+turtahun`; decode with the response's `vervar`/`tahun` lists) → pass. Real run: each indicator reports kab/kota coverage per year.
- [ ] **Step 5:** Commit code + `data/interim/bps_api.json`: `feat(sources): BPS API indicators (IPM, poverty, TPT, population)`.

### Task 7: PDRB by business field (extracted CSV)

**Files:**
- Create: `tools/extract/pdrb_kabkota.py`, `data/manual/pdrb/pdrb_adhb_<year>.csv`, `data/manual/pdrb/pdrb_adhk_<year>.csv` (+ `.meta.json` each; two latest years), `pipeline/sources/pdrb.py`
- Test: `tests/test_pdrb.py`

**Interfaces:**
- CSV columns: `code, A, B, C, D, E, F, G, H, I, J, K, L, MN, O, P, Q, RSTU, total` (rupiah **millions** as published; KBLI 2020 letters as BPS groups them in "PDRB Kabupaten/Kota di Indonesia menurut Lapangan Usaha").
- Produces interim `pdrb`: `{"years": [2023, 2024], "adhb": {"2024": {"3578": {"A": 1.2e12, ..., "total": ...}}}, "adhk": {...}}` in **rupiah** (× 1e6).

- [ ] **Step 1:** `tools/extract/pdrb_kabkota.py <pdf> <year> <adhb|adhk>` (pdfplumber) writes the CSV; rows keyed by code via `bps_regions` name match; unreadable cells left empty and listed in the sidecar `corrections` once fixed by hand.
- [ ] **Step 2: Failing tests:** `test_sectors_sum_to_total` (every row, both years, |Σ − total| / total ≤ 0.005, else the row's code in the failure message); `test_all_514_present`; `test_units_rupiah` (Kota Surabaya 2024 total between 5e14 and 9e14); `test_empty_cell_is_null`.
- [ ] **Step 3–4:** Implement source → pass.
- [ ] **Step 5:** Commit `feat(data): PDRB by business field for 514 kab/kota`.

### Task 8: Education and wage CSVs

**Files:**
- Create: `data/manual/education/{rls,hls,aps_16_18,melek_huruf,internet}.csv` (+ `.meta.json`), `data/manual/wages/upah_minimum_<year>.csv` (+ `.meta.json`), `tools/extract/` helpers as needed, `pipeline/sources/education.py`, `pipeline/sources/wages.py`
- Test: `tests/test_education_wages.py`

**Interfaces:**
- Education CSV columns: `code, year, value` (RLS/HLS years; APS/literacy/internet as percent 0–100 in the CSV). Skip any indicator already delivered by Task 6.
- Wages CSV columns: `code, umk, ump, decree, effective` (rupiah per month; `umk` empty where the kab/kota has none; `ump` always filled from the provincial decree).
- Produces interims `education`: `{"<key>": {"year": int, "unit": str, "values": {"3578": 11.2 | null}}}`; `wages`: `{"year": int, "values": {"3578": {"amount": 4961753, "kind": "UMK"|"UMP", "decree": str}}}`.

- [ ] **Step 1: Failing tests:** `test_percent_to_fraction` (CSV 95.1 → interim 0.951); `test_wage_falls_back_to_ump` (empty `umk` → `kind == "UMP"`, `amount == ump`); `test_wages_complete` (514 values); `test_ranges` (RLS 0–16, HLS 0–20, fractions 0–1).
- [ ] **Step 2–4:** Fail → transcribe/extract → implement → pass. Each indicator prints its kab/kota coverage; indicators under 90 % are still kept in the interim (Task 11 drops the lens).
- [ ] **Step 5:** Commit `feat(data): education indicators and minimum wages`.

### Task 9: World builder

**Files:**
- Modify (rewrite): `pipeline/build/world.py` · Test: `tests/test_world.py` (small synthetic two-island fixture built with `make_hex_fixture.py`)

**Interfaces:**
- `REQUIRES = ["geoboundaries", "bps_regions", "natural_earth", "etopo", "landcover"]`, `PRODUCES = ["_world", "world.json"]`.
- world.json per the contract with: `owner` = province index (into `states`, sorted by code), `county` = kab/kota index (into `counties`, sorted by code), `states: [{"fips": "35", "abbr": <see below>, "name": "Jawa Timur"}]`, `counties: [{"geoid": "3578", "name": "Kota Surabaya"}]`, `projection` = `MapProjection.to_dict()`. Province `abbr`: the official 2–5-letter abbreviation (e.g. `JATIM`, `DKI`, `PAPSEL`); list kept in `world.py` as `PROVINCE_ABBR`.
- `_world.county_samples` unchanged semantics. A hex is land when ≥ 4 of 7 samples fall in a kab/kota polygon (usaciv rule).

- [ ] **Step 1: Failing tests:** `test_owner_from_regency_prefix` (a hex inside regency `3578` has owner = index of province `35`); `test_foreign_land` (Malaysia sample → `-2`); `test_grid_size` (real-extent smoke via projected bbox: cols×rows between 18,000 and 26,000 at 15 km); `test_projection_in_world_json`.
- [ ] **Step 2–4:** Fail → implement (replace Albers use with `MapProjection`; ETOPO request bbox 94–142°E, 12°S–7°N; land cover per Task 5 or fallback) → pass. Real run prints grid size and land-cell count.
- [ ] **Step 5:** Commit `feat(build): Indonesian world grid`.

### Task 10: Cities (kab/kota), provinces, nation

**Files:**
- Modify (rewrite): `pipeline/build/cities.py`, `pipeline/build/states.py`; Create: `pipeline/build/yields.py` (helper, no `build`)
- Test: `tests/test_cities.py`

**Interfaces:**
- `yields.YIELDS` (labels Indonesian): `food` "Pangan" = A; `production` "Produksi" = B + C + F; `gold` "Emas" = total ADHB; `science` "Sains" = J + MN; `culture` "Budaya" = RSTU. All `unit: "idr"`. `description` names the letters.
- `cities.json` rows per contract, with: `id` code; `name` (short, `Kota ` kept for kota; `Kab. ` never shown; duplicate short names get the province abbr, e.g. "Bandung (JABAR)"); `full`; `states: [abbr]`; `metro: kind == "kota"`; `capital: id == "3173"`; `x, y` = projected polygon centroid of the largest ring (seat coordinates are out of scope); `population` (BPS 2790, latest year); `gdp`, `gdp_year`, `gdp_by_industry` (letters → readable keys); `growth` = ADHK total (y) / ADHK total (y−1) − 1, `growth_years: [y−1, y]`; `jobs` from `workers_by_field` or `null`; US-only fields (`median_rent`, `home_value`, `rent_burden`, `median_income`) omitted; `unemployment` = TPT / 100; `ranks` over all 514 and new `ranks_province`; `peers` 5 by population; `footprint`; `cell`.
- Cell placement: `free_cell(..., max_rings=6)`; if still none, take the nearest **water** cell not taken (banner over sea). Every city gets a unique `cell`; `footprint` always contains `cell`.
- `states.json`: provinces with official BPS province totals where Task 6/7 sources publish them, else `null` (never sums), `label`, `land`; no `energy` key if resources absent.
- `nation.json`: `vintage`, `year`, `yields` (YIELDS), `industries` (letter → Indonesian label), national totals from BPS national figures.

- [ ] **Step 1: Failing tests:** `test_every_city_unique_cell` (514 distinct `cell`); `test_tiny_island_gets_cell_and_footprint` (fixture regency with no land hex); `test_growth_same_years_all_rows`; `test_missing_pdrb_is_null_not_zero`; `test_short_name_disambiguation` ("Bandung (JABAR)" only when another row shares "Bandung"); `test_yield_sums` (`production == B + C + F`).
- [ ] **Step 2–4:** Fail → implement → pass.
- [ ] **Step 5:** Commit `feat(build): kab/kota cities, provinces and nation`.

### Task 11: Lenses

**Files:**
- Modify (rewrite): `pipeline/build/lenses.py` · Test: `tests/test_lenses.py`
- Modify: `docs/DATA_CONTRACTS.md` (lenses: optional `tags: [string|null]` per cell; inclusion rule)

**Interfaces:**
- Lens ids, group, format, `higher_is`: `density` (penduduk, float people/km², log, neutral) · `pdrb_per_capita` (ekonomi, idr, log, good) · `growth` (ekonomi, pct, linear, good) · `poverty` (ekonomi, pct, bad) · `tpt` (ekonomi, pct, bad) · `wage` (ekonomi, idr, good, `tags` = `"UMP"` on cells whose kab/kota uses the UMP, legend `note` says so) · `ipm` (pendidikan, float, good) · `rls` (pendidikan, years, good) · `hls` (pendidikan, years, good) · `aps_16_18` (pendidikan, pct, good) · `literacy` (pendidikan, pct, good) · `internet` (pendidikan, pct, good).
- Groups: `[{"id": "penduduk", "name": "Penduduk"}, {"id": "ekonomi", "name": "Ekonomi"}, {"id": "pendidikan", "name": "Pendidikan"}]`.
- Cell value = area-weighted mean over the cell's 7 county samples (usaciv `_spread`). A kab/kota value is taken from the **latest year with ≥ 90 % coverage**; the lens is omitted if no year reaches 90 % (`wage` exempt). If any kab/kota value comes from a different year than the lens's year, `note` states it.

- [ ] **Step 1: Failing tests:** `test_lens_dropped_under_90pct`; `test_wage_exempt_and_tagged`; `test_mixed_year_note`; `test_null_spreads_as_null` (a cell whose samples are all null kab/kota → `null`); `test_domain_percentiles` (2nd–98th).
- [ ] **Step 2–4:** Fail → implement → pass.
- [ ] **Step 5:** Commit `feat(build): economy and education lenses`.

### Task 12: Resources and catalog

**Files:**
- Create: `pipeline/sources/wri_gppd.py`; Modify (rewrite): `pipeline/build/resources.py`; Modify: `pipeline/build/catalog.py` only if `ManualCsvSource` manifests need it
- Test: `tests/test_resources.py`

**Interfaces:**
- Source: WRI Global Power Plant Database v1.3 CSV (CC BY 4.0), rows with `country == "IDN"`.
- Types (`category: "energy"`, unit MW): `coal_plant` ≥ 500 MW, `gas_plant` ≥ 500, `hydro` ≥ 100, `geothermal` ≥ 50, `solar`/`wind` clusters ≥ 50 per hex. Item `state` = province abbr; the contract's `cbsa` key keeps its name but holds the kab/kota code (update the text in `docs/DATA_CONTRACTS.md`).
- Mines and oil & gas: not in v1 (spec: power plants only if no open source); Almanac lists them as future work.

- [ ] **Step 1: Failing tests:** `test_thresholds`; `test_item_has_province_and_regency`; `test_summary_by_province`.
- [ ] **Step 2–4:** Fail → implement → pass. `uv run python -m pipeline build --force` completes; `sources.json` lists every source incl. the CSV ones with sha256.
- [ ] **Step 5:** Commit `feat: power plants and source catalog`.

### Task 13: Check gate for Indonesia

**Files:**
- Modify: `pipeline/check.py`, `tests/test_check.py`

- [ ] **Step 1: Failing tests:** FAIL when `cities.json` ≠ 514 rows, `states.json` ≠ 38, a city's `cell` duplicated, a lens has `values` length ≠ grid size, a `wage` lens without `tags`, any `0` in a lens where the source interim has `null` for that kab/kota, `growth_years` differ across rows. Remove `CONUS_EXCLUDE`, US `ECON_NUMBERS` fields, county checks.
- [ ] **Step 2–4:** Fail → implement → pass. `uv run python -m pipeline check` exits 0 on the real build.
- [ ] **Step 5:** Commit `feat(check): Indonesian invariants`.

### Task 14: Browser: projection, formats, URLs, brand

**Files:**
- Modify: `web/js/render/art/terrain.js` (geo inverse = CEA from `world.json.projection`; delete `SHIPPED_PROJ` and US region rules: Colorado Plateau, Great Basin, township rotation), `web/js/format.js`, `web/js/app/urlstate.js`, `web/js/app/search.js`, `web/js/app/share.js` (`SITE_URL` placeholder `https://example.org/indonesia-civ/` until hosting is decided), `web/js/ui/lenses.js` + `web/js/ui/tooltip.js` (show `tags[cell]` after the value), `web/index.html` (title, meta, brand "Indonesia", emblem ★ kept, `lang="id"`)
- Test: manual (no JS test harness in usaciv); verification commands below

**Interfaces:**
- `format.js`: `money(n)` → `"Rp 4,9 T"` style with suffixes `rb`, `jt`, `M`, `T`; `int(n)` → `toLocaleString("id-ID")`; `pct` uses decimal comma; `yieldValue` handles unit `"idr"`.
- URL: `#city=<4-digit code>`, `#state=<2-digit code | abbr | name>`.

- [ ] **Step 1:** Implement. **Step 2:** `uv run python -m pipeline serve`, open `http://127.0.0.1:8765`; verify: map draws all islands; search "Mojokerto" offers Kab. and Kota; `#city=3578` opens Kota Surabaya; a `wage` hover on a UMP kab shows "UMP"; no console errors (`read_console_messages`).
- [ ] **Step 3:** Commit `feat(web): Indonesian projection, formats and URLs`.

### Task 15: Bahasa Indonesia UI, Almanac, City View decision

**Files:**
- Modify: every user-visible string in `web/js/ui/*.js`, `web/js/app/help.js`, `web/js/render/banners.js`, `web/js/ext/cityView/*` (if kept), `web/index.html`; rewrite `web/js/ui/pedia.js` content (what each yield/lens means, sources, "Membaca peta dengan jujur" section mirroring usaciv's honesty notes: yields are PDRB shares, positions schematic, missing stays missing, banners of small kota moved, mixed years)
- Modify: `README.md` (Indonesian, credits: usaciv/Karpathy MIT, BPS, geoBoundaries CC BY 3.0 IGO, WRI CC BY 4.0, Natural Earth, NOAA ETOPO)

- [ ] **Step 1:** City View: load a city with `citizens.json`/`districts.json` absent; if it renders GDP-by-industry, peers and footprint without errors, keep it (translate); otherwise remove it from `ext/index.js`.
- [ ] **Step 2:** Translate. Verify with `grep -rnE "\b(the|and|of|Search|county|state)\b" web/js/ui web/js/app web/index.html` → only code identifiers, no visible English copy.
- [ ] **Step 3:** Commit `feat(web): Bahasa Indonesia interface and Almanac`.

### Task 16: Readability and performance on Java

**Files:**
- Modify: `web/js/render/banners.js` (`popFloor(Rpx)` thresholds), possibly `web/js/render/art/lod.js`

- [ ] **Step 1:** At home zoom, ≤ ~25 banners and none overlapping; at the zoom where Java fills the screen, every Jakarta and Surabaya-area kab/kota banner appears; tune `popFloor`.
- [ ] **Step 2:** Performance: on a throttled-CPU (4×) desktop profile and a phone-size viewport, first frame < 3 s and pan/zoom without visible stutter; `web/data` total < 12 MB (`du -sh web/data`). If over, round lens values to 3 significant digits and drop `elev_max`.
- [ ] **Step 3:** Commit `perf(web): banner de-cluttering and data size for Indonesia`.

### Task 17: End-to-end and package

- [ ] **Step 1:** `uv run python -m pipeline all` (with key) → exit 0; then `uv run python -m pipeline all --offline` without `BPS_API_KEY` in env and `.env` temporarily renamed → exit 0 using the committed `bps_api` interim.
- [ ] **Step 2:** `uv run python -m unittest discover -s tests` → all pass.
- [ ] **Step 3:** Browser walkthrough of the spec's success test: find Kota Mojokerto by search in < 10 s, compare it with Kab. Mojokerto (rank in province, peers), open its Almanac source; every lens legend shows its year.
- [ ] **Step 4:** `uv run python -m pipeline package` → zip builds (rename output to `indonesia-civ.zip` in `pipeline/package.py`).
- [ ] **Step 5:** Commit `chore: end-to-end build and package`.
