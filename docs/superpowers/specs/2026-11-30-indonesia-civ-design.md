# indonesia-civ: Indonesia as a strategy-game map — design

Date: 2026-11-30 · Status: awaiting approval

## Intent

Fork Andrej Karpathy's **usaciv** (MIT, source in `reference/usaciv/`) and rebuild it for Indonesia: the real country
drawn like a 4X strategy map, every number from public data. It is a visualizer, not a game.

**Who it is for and why:** Indonesians curious about their own region's economy and education. Success = someone
finds their kabupaten/kota in a few seconds, sees how it compares with its neighbours and the country, and can trace
every number to its BPS (or other) source.

## Goals

- The usaciv core, retargeted to Indonesia:
  - painted hex terrain map (elevation, land cover, coasts, province colours/borders);
  - **all 514 kabupaten/kota as "cities"** with yield banners; provinces (38) play the role of US states;
  - top bar with national yields; yield report with leaderboards;
  - city panel and province panel;
  - **lenses** (choropleths over hexes) focused on **economy and education**;
  - **resources** on tiles (power plants, mines, oil & gas);
  - **Almanac**: what every number means and where it comes from;
  - search (kab/kota and provinces), share link/image, minimap, help, keyboard shortcuts, phone layout.
- Interface and Almanac in **Bahasa Indonesia**.

## Non-goals (v1)

- usaciv's optional layers: City View citizens/districts, Advisors/Explorer, roads/rail/ports/airports, military,
  wonders, trade routes, disasters. (The browser already treats these files as optional; missing = not shown.)
- Faith, wellbeing, veterans, health lenses.
- English UI / bilingual toggle.
- Time slider / historical series.
- Hosting/deployment setup (the site stays a static `web/` folder; packaging can come later).
- Kecamatan (district) level data.

## Anti-goals (failure even if it works)

- Numbers that look authoritative but mix years or definitions silently. Every value carries its year; mixed vintages
  are stated in the lens/legend note.
- Writing `0` (or a province value) where a kab/kota value is missing. Missing stays `null` and is shown as "tidak ada data".
- Copying any real game's names, art or icons (usaciv's own rule: everything drawn in code).
- A map where Java is an unreadable pile of overlapping banners.

## Constraints

- Keep usaciv's architecture and conventions: static site (ES modules, Canvas 2D, no framework/npm/build step);
  Python pipeline, **standard library only**, run with `uv`; flow `source → interim → builder → web/data`;
  `docs/DATA_CONTRACTS.md` is the contract; `pipeline check` is the gate (any FAIL exits 1); stdlib `unittest`.
- `null` = no data, never `0`. Keep usaciv's MIT notice (Karpathy) alongside ours.
- Data licences: BPS data reused with attribution; other sources must be openly licensed (public domain / CC BY) and
  credited in the Almanac.
- `reference/usaciv/` stays an untouched reference copy. The new project lives at the repo root
  (`pipeline/`, `web/`, `docs/`, `tests/`, `pyproject.toml`).

## Approaches considered

- **A. Fork + fully automated fetch from the BPS API.** Reproducible, one-command refresh. Rejected for v1: much
  kab/kota data (e.g. PDRB by sector, school participation) lives only in publications or on 38 provincial BPS sites
  with different layouts; full automation means brittle scraping and a long road to anything visible.
- **B. Fork + hybrid sources (chosen).** Pipeline fetches whatever is machine-readable (BPS WebAPI, boundaries, ETOPO,
  land cover, power plants). Tables only available as downloads/PDF are transcribed once into **committed CSVs**,
  each wrapped as a normal `Source` with full provenance, so the Almanac cites them like any other source. Output
  matches the data contracts, so the browser changes little beyond translation and Indonesian formatting. Fastest to
  ship; any CSV can later be replaced by an automated fetch without touching builders.
- **C. Fresh build on Leaflet/MapLibre.** Rejected: loses the strategy-map look that is the point, and discards
  working code.

## Design

### Geography and map

- **Extent:** all of Indonesia (≈ 95°E–141°E, 11°S–6°N). Neighbouring land (Malaysia, Brunei, Timor-Leste, PNG,
  Singapore, southern Philippines) is `owner = -2` (foreign), as Canada/Mexico are in usaciv.
- **Projection:** replace usaciv's Albers (US-tuned) with an **equal-area projection suited to the equator**
  (builder's call; e.g. Lambert cylindrical equal-area or Albers with parallels near the equator). Must stay equal-area
  so hex areas and densities are comparable. Mirror the change in `web/js` wherever it inverts the projection.
- **Hex size (user decision):** **15 km radius** (≈ 26 km across, ≈ 585 km² per hex; ≈ 22,000 cells incl. sea,
  ≈ 230 land cells in Java + Bali for ~128 kab/kota). **Every kab/kota gets its own banner cell; a banner may be moved to the nearest free
  cell** when its own area has no free cell (usaciv's "unique where possible" rule, made strict on uniqueness). Small
  kota (Jakarta's units, Kota Magelang, Kepulauan Seribu…) will sit a cell or two from their true spot and may not
  colour any hex in lenses; their panel still shows their values. Banner level-of-detail at low zoom (show the
  largest, reveal more on zoom-in) is required so Java stays readable.
- **Boundaries:** kab/kota + province polygons from an openly licensed source (e.g. geoBoundaries IDN ADM1/ADM2, CC BY
  4.0). **The boundary vintage must match BPS's current 38 provinces / 514 kab/kota** (incl. the 2022 Papua
  provinces). Join on the BPS region code (`kode wilayah`); a crosswalk CSV handles any name/code mismatch. `check`
  fails if any of the 514 is unmatched.
- **Elevation:** ETOPO (same source as usaciv, global).
- **Land cover:** NLCD is US-only; replace with a global land-cover product available as a coarse raster without
  non-stdlib tooling (builder's call, e.g. ESA WorldCover / Copernicus via a WCS text export), mapped onto usaciv's
  fixed cover ids 0–11 (ice only on Puncak Jaya; add none).
- **Rivers/lakes/neighbours:** Natural Earth (global, public domain).

### Units

- **"Cities" = kab/kota** (`cities.json`, 514 rows). `id` = BPS 4-digit code. `full` = official name
  ("Kabupaten Bandung", "Kota Bandung"); `name` = short name, disambiguated where needed (Bandung vs Kota Bandung).
  `x, y` = location of the regency seat/city centre. `footprint` = cells whose majority falls in the kab/kota.
  `capital: true` for Jakarta (Kota Jakarta Pusat).
- **"States" = provinces** (`states.json`, 38). `abbr` = a short code the builder defines; `fips` slot holds the 2-digit
  BPS province code.
- **"Counties"** are not a separate level: lenses are computed per kab/kota and spread to hexes. If `counties.json` is
  still needed by any kept UI, it is one row per kab/kota.

### Yields (the five game yields)

Game meaning kept, Indonesian data. Gold = PDRB at current prices (rupiah). For the other four, the builder uses
**PDRB by business field (lapangan usaha)** from BPS "PDRB Kabupaten/Kota di Indonesia menurut Lapangan Usaha", which
covers every kab/kota, so all five yields are complete and consistent (rupiah):

| Yield | Meaning (KBLI 2020 business fields) |
|---|---|
| 🌾 Pangan (Food) | A: pertanian, kehutanan, perikanan |
| ⚙️ Produksi (Production) | B pertambangan + C industri pengolahan + F konstruksi |
| 💰 Emas (Gold) | total PDRB ADHB |
| 🔬 Sains (Science) | J informasi & komunikasi + M,N jasa perusahaan |
| 🎭 Budaya (Culture) | R,S,T,U jasa lainnya (incl. arts & recreation) |

(usaciv uses worker counts for the non-Gold yields; Sakernas workers by sector are not reliable for every kab/kota,
hence PDRB shares. Each yield's `description` states the exact field letters.)

City panel: population, PDRB, PDRB per capita, growth, PDRB by business field, plus the lens values for that kab/kota
and its rank among all 514 and within its province; 5 peers by population.

### Lenses (economy + education)

All per kab/kota, spread to hexes; each with year, source, unit, `higher_is`, and a legend `note` where needed.

| Group | Lens | Source |
|---|---|---|
| Penduduk | Kepadatan penduduk (base) | BPS population ÷ area |
| Ekonomi | PDRB per kapita | BPS PDRB ADHB / population |
| Ekonomi | Pertumbuhan ekonomi (PDRB ADHK growth) | BPS |
| Ekonomi | Persentase penduduk miskin (P0) | BPS Susenas (March) |
| Ekonomi | Tingkat pengangguran terbuka (TPT) | BPS Sakernas (August) |
| Ekonomi | Upah minimum (UMK, else UMP) | governor decrees → committed CSV. Kab/kota without a UMK show the provincial UMP, **labelled "UMP" in tooltip, panel and legend note** (user decision); exempt from the 90 % rule since it is complete by construction |
| Pendidikan | IPM | BPS |
| Pendidikan | Rata-rata lama sekolah (RLS) | BPS |
| Pendidikan | Harapan lama sekolah (HLS) | BPS |
| Pendidikan | Partisipasi sekolah (APS 16–18) | BPS Susenas |
| Pendidikan | Melek huruf 15+ | BPS Susenas |
| Pendidikan | Akses internet | BPS Susenas |

**Inclusion rule:** a lens ships only if ≥ 90 % of kab/kota have a value for one year; otherwise it is dropped (and
listed as a future idea), never filled with province values.

### Resources

- Power plants: WRI Global Power Plant Database (CC BY 4.0) or a newer open Indonesian source; thresholds per type as in
  usaciv, stated in each type's `description`.
- Mines and oil & gas fields: from an openly licensed source if one exists (builder's call); if none, ship power
  plants only and list the rest as future work.

### Sources and provenance

- BPS WebAPI (free API key `BPS_API_KEY`, already in the repo-root `.env`; the pipeline reads it from the environment,
  falling back to parsing `.env` with the stdlib. `.env` is in `.gitignore` and never committed or printed). The processed BPS interim is
  committed so a fresh clone builds without a key (my call); refreshing needs the key.
- **CSV extraction (user decision: the builder does it).** One-off extraction scripts live in `tools/extract/` and may
  use non-stdlib PDF tools (e.g. pdfplumber) via their own `uv` dependency group; only their CSV output is committed and
  the pipeline itself stays stdlib-only (my call). Scope: PDRB by business field (17 sectors × 514 kab/kota × ≥ 2
  years), any of APS 16–18 / literacy / internet not in the API, UMK + UMP from ~38 governor decrees. Accuracy gates
  in `check`: sectors sum to total PDRB within 0.5 %; every one of the 514 codes present; values within plausible
  ranges; any hand-corrected cell listed in the CSV sidecar.
- **CSV sources:** `data/manual/<source_id>/*.csv`, each with a header comment or sidecar giving publication title,
  URL, table, year and retrieval date. A `ManualCsvSource` base class loads them and records a sha256 provenance entry
  so `catalog` cites them in `sources.json` like downloaded files.
- Data vintage: the latest year with ≥ 90 % kab/kota coverage per indicator (likely 2024); lenses may differ in year,
  and the Almanac/legend says so.

### Browser changes

- Translate all UI strings, Almanac text and help into Bahasa Indonesia.
- Number formatting with `id-ID` locale: `Rp`, `rb / jt / M / T` (ribu, juta, miliar, triliun), decimal comma.
- Replace US-specific assumptions: projection inverse, state abbreviations, CBSA ids in URLs (`#city=<kode BPS>`,
  `#state=<kode provinsi | name>`), social-card URLs/title, "United States" brand → "Indonesia".
- Disable extensions/layers out of scope (Advisors, map layers). City View may stay if it degrades cleanly without
  citizens/districts files (builder's call); otherwise disable.

### Testing

- Adapt usaciv's stdlib unit tests to the new sources/builders; drop tests for removed ones; keep hexgrid/store/check
  tests.
- `pipeline check` must PASS with: all 514 kab/kota and 38 provinces present and matched, no cell owner errors, every
  lens coverage reported, no `0` standing in for missing data.
- Manual check in browser: find a small kota (e.g. Kota Mojokerto) by search; Java readable at home zoom.

## Decided by the user

- Purpose/audience: Indonesians curious about their own region's economy and statistics.
- Focus: economy and education.
- Core features only (as listed in Goals).
- Approach B (hybrid automated + committed CSV sources).
- The builder extracts the PDF/download-only tables into CSVs.
- Banners may move to a free neighbouring cell; hex radius 15 km (chosen over 25 km, which leaves Java with fewer land hexes than kab/kota).
- Minimum-wage lens uses UMK, falling back to a labelled UMP.

## My calls (correct any)

- kab/kota as "cities", provinces as "states".
- Bahasa Indonesia only.
- Non-Gold yields from PDRB by business field instead of worker counts.
- Lens list and the ≥ 90 % coverage rule.
- Equal-area equatorial projection; smaller hexes; geoBoundaries; WRI power plants.
- New project at repo root, `reference/usaciv/` untouched.
- Extraction scripts may use non-stdlib PDF tools outside the pipeline; sector-sum check at 0.5 %.
- Processed BPS API data committed so builds don't need a key.
- Province/nation totals use official BPS figures where published (not sums of kab/kota); "growth" = PDRB ADHK growth.

## Left to the builder

Exact projection and hex radius; land-cover source and class mapping; boundary source if geoBoundaries vintage
doesn't match; province `abbr` codes; mines/oil-gas source; whether City View survives; banner LOD thresholds;
exact BPS API table ids.
