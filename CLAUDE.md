# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

indonesia-civ draws real Indonesia as a turn-based-strategy hex map from public data (BPS, geoBoundaries, NASA MODIS, WRI). It is a visualisation, not a game. Fork of Andrej Karpathy's usaciv (MIT); `reference/usaciv/` is the untracked upstream copy. The README and all UI strings are Indonesian; keep user-facing copy in Indonesian with id-ID number formats.

Two halves that only meet through files in `web/data/`:
- **`pipeline/`**: Python, standard library only on purpose (no runtime dependencies; `pdfplumber` is an optional `extract` group for one-off PDF tables).
- **`web/`**: static site, plain ES modules and Canvas 2D. No framework, no npm, no build step.

## Commands

Needs [uv](https://docs.astral.sh/uv/) (Python 3.11+).

```bash
uv run python -m pipeline serve                  # http://127.0.0.1:8765, serves web/
uv run python -m pipeline all [--offline]        # fetch + process + build + check
uv run python -m pipeline fetch|process|build [names…]   # one stage, optionally named sources/builders
uv run python -m pipeline build --deps <builder> # also runs upstream builders; --force rebuilds up-to-date ones
uv run python -m pipeline check                  # validates web/data; exit 1 on any FAIL
uv run python -m pipeline list                   # sources and builders, in build order
uv run python -m pipeline package                # indonesia-civ.zip (+ indonesia-civ-source.zip)
uv run python -m unittest discover -s tests      # all tests
uv run python -m unittest tests.test_hexgrid     # one module (tests.test_hexgrid.ClassName.test_x for one test)
node web/dev/format.test.mjs                     # self-check for web/js/format.js
```

No linter is configured. `web/data/` is committed, so `serve` works without running the pipeline. `BPS_API_KEY` (env or a repo-root `.env`, never committed) is only needed to refresh BPS indicators; without it the committed `data/interim/bps_api.json` is used. Downloads are cached in `data/raw/` (git-ignored). `web/dev/art.html` is a tile-art gallery drawn by the real render modules, but `gallery.js` imports `ext/layers/*`, which no longer exists, so it does not load as is.

## Data pipeline

Flow is always **source → interim → builder → `web/data/*.json`**.

- `pipeline/sources/*.py`: auto-discovered `Source` subclasses (`info = SourceInfo(...)`); `fetch()` downloads raw files through `Source.download()` (cached, provenance recorded in `data/raw/<id>/manifest.json`), `process()` writes `data/interim/<id>.json`.
- `pipeline/build/*.py`: auto-discovered modules with `REQUIRES`, `PRODUCES`, `build()`; run in dependency order; up-to-date builders are skipped. A builder may define `check(web_dir)` returning `(PASS|NOTE|WARN|FAIL, message)` lines that `pipeline check` picks up automatically. Report a missing output as NOTE, never FAIL, since tests run every check against a synthetic dataset. Builder-made interims start with `_`.
- `catalog` writes `sources.json` from the source registry and download manifests; this is the bibliography shown in the in-app Almanak.
- **`docs/DATA_CONTRACTS.md` is the contract** for every `web/data` file. Change it first, then pipeline and browser together. Rules it enforces: `null` means "no data", never `0`; the coordinate system is map km in cylindrical equal-area (`cea`, lon0 118), y down; per-cell arrays are indexed `row * cols + col` on a pointy-top odd-r grid (`pipeline/core/hexgrid.py` mirrors `web/js/hex.js`, keep them in sync); land is `owner[cell] >= 0`.

## Web architecture

- `web/js/main.js` is the composition root. It builds the `app` API object (see its "extension API" section; also `window.__app`) and owns the render loop: a static layer is rendered into an off-screen cache keyed by `cacheKey()` (lens, band, zoom, etc.) and `draw()` blits it plus overlays and banners each frame. Anything that changes what the static layer shows must invalidate that key, or the map will not repaint.
- `world.js` turns `world.json` plus a lens into per-cell colours (`applyLens`); `render/` (`map.js`, `banners.js`, `overlays.js`, `art/*` procedural terrain, city, water and site art) draws it. All imagery is generated in code.
- `ui/` holds panels, lenses (legend and histogram band), Almanak (`pedia.js`), minimap; `app/` holds the API pieces (`api.js`), search, share, and URL-hash state (`urlstate.js`).
- **Extensions** live in `web/js/ext/<name>/index.js`, exporting `install(app)`, and are listed in `ext/index.js` (`MODULES`). A missing or failing extension is logged and skipped. City View (`ext/cityView`) is the only one; it injects `css/cityview.css` itself on demand. Extensions use `app.ui.dock`, `app.ui.addTopButton`, `app.ui.addMapToggle`, `app.registerMode`, `app.hash.register`, and `app.on/emit` events.
- Show/hide of panels, popovers, docks and modals is the `hidden` attribute; code elsewhere reads it as state (`!el.hidden`). Animation is CSS keyed to that attribute (see the motion block at the end of `css/style.css`), so keep toggling `hidden` and clear a panel's contents only after the exit fade (about 200 ms), as `hidePanel`, `undock` and the yield report do.
- The top bar, lens dock, legend and panels reposition around open docks via `--dock-left` / `--dock-right` and `body` classes (`panel-open`, `dock-open`, `minimap-on`); phones (max-width 700px) switch to bottom sheets. Check layout changes at roughly 700, 1000, 1200, 1440 and phone widths: the top bar clips controls off-screen rather than wrapping.

## Before publishing

Replace the placeholder address in `web/index.html` (social-card tags) and `SITE_URL` in `web/js/app/share.js`.
