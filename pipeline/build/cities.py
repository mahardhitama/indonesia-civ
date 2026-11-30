"""Cities = the 514 kab/kota, placed at a point inside their own polygon, plus nation.json.

Each city keeps a true position (x, y): the representative point of its largest polygon (its centroid when that lies
inside). Its banner cell is the Indonesian land cell under that point, snapped to the nearest land cell when it is
water or foreign; bigger cities choose first and a city whose cell is taken moves to the nearest free land cell within
6 rings (own province first), else to the nearest free water cell, so every city has a unique cell. Economy comes only
from the kab/kota's own BPS rows (see yields.py); national figures only from BPS's national rows ("00").
"""

from __future__ import annotations

import math
from collections import Counter

from ..core.geo import MapProjection, Shape
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, load_interim_payload, write_web
from .world import NAME_OVERRIDE, PROVINCE_ABBR, representative_point
from .yields import GDP_INDUSTRIES, GDP_LETTERS, JOB_FIELDS, YIELDS, economy, latest_years

REQUIRES = ["_world", "bps_regions", "geoboundaries", "pdrb", "bps_api", "education", "wages", "capitals"]
PRODUCES = ["cities.json", "nation.json"]

CAPITAL = "3173"  # Kota Jakarta Pusat
PLACE_RINGS = 6
PEERS = 5
RANK_KEYS = ["population", "gdp", "gdp_per_capita", "growth"] + [y["key"] for y in YIELDS]


# Per-kab/kota welfare and education figures for the city panel: lens indicators plus APS 16–18 and literacy, which
# cover too few kab/kota for a lens (< 90 %) but are shown where BPS has them. Each is {value, year} or null.
BPS_SOCIAL = {"ipm": ("ipm", 1), "poverty": ("poverty_pct", 0.01), "rls": ("rls", 1), "hls": ("hls", 1)}
EDU_SOCIAL = {"aps_16_18": "aps_16_18", "literacy": "melek_huruf", "internet": "internet"}


def social(code: str, ind: dict, education: dict, wages: dict) -> dict:
    out = {}
    for key, (src, scale) in BPS_SOCIAL.items():
        ys = [(int(y), v[code]) for y, v in ind.get(src, {}).get("years", {}).items() if v.get(code) is not None]
        out[key] = {"value": round(max(ys)[1] * scale, 6), "year": max(ys)[0]} if ys else None
    for key, src in EDU_SOCIAL.items():
        e = education.get(src) or {}
        v = (e.get("values") or {}).get(code)
        out[key] = {"value": v, "year": e["other_years"].get(code, e["year"])} if v is not None else None
    w = (wages.get("values") or {}).get(code)
    out["wage"] = {"value": w["amount"], "year": wages["year"], "kind": w["kind"]} if w else None
    return out


def national_social(ind: dict) -> dict:
    """BPS's national rows ("00") of the panel indicators, {key: {year: value}}, so a kab/kota is compared with the
    nation in its own year."""
    return {key: {y: round(v["00"] * scale, 6) for y, v in ind.get(src, {}).get("years", {}).items() if v.get("00") is not None}
            for key, (src, scale) in BPS_SOCIAL.items()}


def short_names(regencies: list[dict]) -> dict[str, str]:
    """code → map name: the BPS name ("Kota " kept, never "Kab. "), plus " (ABBR)" only where two rows share it."""
    base = {r["code"]: NAME_OVERRIDE.get(r["code"], r["name"]) for r in regencies}
    n = Counter(base.values())
    return {c: f"{b} ({PROVINCE_ABBR[c[:2]]})" if n[b] > 1 else b for c, b in base.items()}


def ring_search(grid: HexGrid, start: int, max_rings: int):
    """Yield (ring, cell) for every cell within `max_rings` steps of `start`, nearest rings first."""
    seen = {start}
    frontier = [start]
    yield 0, start
    for ring in range(1, max_rings + 1):
        nxt = []
        for c in frontier:
            for n in grid.neighbours(c):
                if n not in seen:
                    seen.add(n)
                    nxt.append(n)
                    yield ring, n
        frontier = nxt


def nearest(grid: HexGrid, start: int, x: float, y: float, ok, rank, max_rings: int):
    """The cell passing `ok` in the first ring that has one, plus one more ring, by (rank(cell), distance)."""
    found, best = None, None
    for ring, c in ring_search(grid, start, max_rings):
        if found is not None and ring > found + 1:
            break
        if not ok(c):
            continue
        found = ring if found is None else found
        score = (rank(c), math.dist(grid.center(*grid.col_row(c)), (x, y)))
        if best is None or score < best[0]:
            best = (score, c)
    return best[1] if best else None


def free_cell(grid, owner, taken, cell, x, y, state, max_rings=2):
    """Nearest untaken land cell within `max_rings`, preferring `state`; None if there is none."""
    best = None
    for _, c in ring_search(grid, cell, max_rings):
        if owner[c] < 0 or c in taken:
            continue
        score = (owner[c] != state, math.dist(grid.center(*grid.col_row(c)), (x, y)))
        if best is None or score < best[0]:
            best = (score, c)
    return best[1] if best else None


def place_cells(cities: list[dict], grid: HexGrid, owner: list[int], state_of: dict) -> dict[str, list[str]]:
    """Set each city's unique `cell` (cities in population order). Returns {what happened: [names]}."""
    taken: set[int] = set()
    log: dict[str, list[str]] = {}
    far = grid.cols + grid.rows
    for c in cities:
        state = state_of[c["id"][:2]]
        start = max(grid.cell_at(c["x"], c["y"]), 0)
        cell = start
        if owner[cell] < 0:
            cell = nearest(grid, start, c["x"], c["y"], lambda i: owner[i] >= 0, lambda i: owner[i] != state, 8)
            log.setdefault("snapped off water/foreign cells", []).append(c["name"])
        elif owner[cell] != state:
            alt = free_cell(grid, owner, taken, cell, c["x"], c["y"], state)
            if alt is not None and owner[alt] == state:
                cell = alt
                log.setdefault("pulled back into their own province", []).append(c["name"])
        if cell is None or cell in taken:
            alt = free_cell(grid, owner, taken, cell if cell is not None else start, c["x"], c["y"], state, PLACE_RINGS)
            if alt is None:
                alt = nearest(grid, start, c["x"], c["y"], lambda i: owner[i] == -1 and i not in taken, lambda i: 0, far)
                log.setdefault(f"over the sea (no free land within {PLACE_RINGS} rings)", []).append(c["name"])
            else:
                log.setdefault("moved to a free nearby cell", []).append(c["name"])
            cell = alt
        taken.add(cell)
        c["cell"] = cell
    return log


def add_ranks(cities: list[dict]) -> None:
    """ranks (all cities) and ranks_province (within the province): 1 = highest, null where the value is null; cities
    are sorted by population, so ties keep population order. peers: the PEERS cities closest in population (ratio)."""
    def value(c, key):
        if key == "gdp_per_capita":
            return c["gdp"] / c["gdp_population"] if c["gdp"] is not None and c["gdp_population"] else None
        return c[key] if key in ("population", "gdp", "growth") else c["yields"][key]

    for field, group in (("ranks", lambda c: ""), ("ranks_province", lambda c: c["id"][:2])):
        for c in cities:
            c[field] = {}
        for key in RANK_KEYS:
            counter: Counter = Counter()
            for c in sorted((c for c in cities if value(c, key) is not None), key=lambda c: -value(c, key)):
                counter[group(c)] += 1
                c[field][key] = counter[group(c)]
            for c in cities:
                c[field].setdefault(key, None)
    for i, c in enumerate(cities):
        lp = math.log(c["population"])
        near = sorted((abs(math.log(o["population"]) - lp), j) for j, o in enumerate(cities) if j != i)
        c["peers"] = [cities[j]["id"] for _, j in near[:PEERS]]


def build() -> None:
    world = load_interim("_world")
    regions = load_interim("bps_regions")
    rings = {r["code"]: r["rings"] for r in load_interim("geoboundaries")["regencies"]}
    pdrb_payload, bps_payload = load_interim_payload("pdrb"), load_interim_payload("bps_api")
    pdrb, ind = pdrb_payload["data"], bps_payload["data"]["indicators"]
    years = latest_years(pdrb, ind)
    proj = MapProjection.from_dict(world["projection"])
    grid = HexGrid(**world["grid"])
    owner = world["owner"]
    state_of = {fips: i for i, fips in enumerate(world["states"])}
    names = short_names(regions["regencies"])
    education, wages = load_interim("education")["indicators"], load_interim("wages")
    province_capitals = set(load_interim("capitals")["capitals"].values())

    cities = []
    for r in regions["regencies"]:
        code = r["code"]
        x, y = representative_point(Shape([[proj(lon, lat) for lon, lat in ring] for ring in rings[code]]))
        full = NAME_OVERRIDE.get(code, r["name"])
        cities.append({
            "id": code,
            "name": names[code],
            "full": full if r["kind"] == "kota" else f"Kabupaten {full}",
            "states": [PROVINCE_ABBR[code[:2]]],
            "metro": r["kind"] == "kota",
            "capital": code == CAPITAL,
            "province_capital": code in province_capitals,
            "x": round(x, 1),
            "y": round(y, 1),
            **economy(code, pdrb, ind, years),
            "social": social(code, ind, education, wages),
        })
    cities.sort(key=lambda c: -(c["population"] or 0))
    log = place_cells(cities, grid, owner, state_of)

    k_of = {code: k for k, code in enumerate(world["counties"])}
    feet: dict[int, set[int]] = {}
    for i, k in enumerate(world["county"]):
        if k >= 0 and owner[i] >= 0:
            feet.setdefault(k, set()).add(i)
    for c in cities:
        c["footprint"] = sorted(feet.get(k_of.get(c["id"]), set()) | {c["cell"]})
    add_ranks(cities)

    print(f"    {len(cities)} kab/kota; years used {years}")
    nulls = {k: sum(c[k] is None for c in cities) for k in ("population", "gdp", "growth", "jobs", "unemployment")}
    print(f"    nulls: {nulls}")
    for label, items in log.items():
        print(f"    {len(items)} {label}: {', '.join(items[:8])}{' …' if len(items) > 8 else ''}")
    dup = [c["name"] for c in cities if c["name"] != c["full"].removeprefix("Kabupaten ")]
    if dup:
        print(f"    disambiguated: {', '.join(dup)}")

    write_web("cities.json", cities)
    write_web("nation.json", {
        "vintage": bps_payload["vintage"],
        "year": years["gdp"],
        "years": years,
        "gdp_vintage": pdrb_payload["vintage"],
        "nation": {**economy("00", pdrb, ind, years), "social": national_social(ind)},
        "yields": YIELDS,
        "industries": JOB_FIELDS,
        "gdp_industries": GDP_INDUSTRIES,
        "gdp_letters": GDP_LETTERS,
    })
