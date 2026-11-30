"""Tile resources: the real power plants of the Global Power Plant Database, placed on the hex map.

Like strategic resources on a Civ tile, but only meaningful sites: each fuel has a size threshold (stated in its
description). The database lists the units of one complex as separate plants (Tanjung Jati B and its expansion share
one coordinate), so capacity is summed per fuel per hex first and the threshold applies to that sum. Plants a hex or
two off the coast snap to the nearest Indonesian land hex; those further out are dropped (and counted in the log).

Each item is tagged with its kab/kota (`cbsa`, the key keeps its usaciv name: the kab/kota code of the largest
plant's own position, by point-in-polygon on the geoBoundaries outlines, not of its hex) and province (`state`, abbr of
that kab/kota's province), and `summary` totals the mapped sites per type, nationally and per
province. Mines and oil & gas are not mapped (future work). `types` is in rank order: when only one icon fits a
cell the frontend shows the first type present.
"""

from __future__ import annotations

import math
from collections import defaultdict

from ..core.geo import MapProjection, Shape, ShapeIndex
from ..core.hexgrid import HexGrid
from ..core.store import load_interim, write_web
from .world import PROVINCE_ABBR

REQUIRES = ["_world", "wri_gppd", "geoboundaries"]
PRODUCES = ["resources.json"]

MIN_MW = {"hydro": 100, "coal": 500, "gas": 500, "geothermal": 50, "wind": 50, "solar": 50}  # per fuel per hex
SNAP_RINGS = 2  # a plant in a sea/foreign hex snaps to Indonesian land up to this many hexes away
TYPE_OF = {"coal": "coal_plant", "gas": "gas_plant"}  # fuel -> resource type (others share their name)
NEAREST_KM = 30.0  # a plant outside every outline (coastal/offshore) takes the kab/kota whose outline is this close
SOURCE = "wri_gppd"
SUM_RULE = ("Kapasitas dijumlahkan per heksagon untuk bahan bakar ini (unit satu kompleks sering tercatat sebagai "
            "beberapa pembangkit), lalu ambang berlaku pada jumlahnya.")


def _t(id, name, emoji, color, description):
    return {"id": id, "name": name, "category": "energy", "emoji": emoji, "icon": f"r-{id}", "color": color,
            "unit": "MW", "description": f"{description} {SUM_RULE}", "source": SOURCE}


TYPES = [
    _t("hydro", "PLTA (tenaga air)", "💧", "#3fa7d6",
       f"Pembangkit listrik tenaga air dengan kapasitas total sedikitnya {MIN_MW['hydro']} MW per heksagon (WRI GPPD v1.3)."),
    _t("coal_plant", "PLTU batubara", "🏭", "#5a5a5a",
       f"Pembangkit berbahan bakar batubara dengan kapasitas total sedikitnya {MIN_MW['coal']} MW per heksagon (WRI GPPD v1.3)."),
    _t("gas_plant", "PLTG/PLTGU gas", "⚡", "#f08a24",
       f"Pembangkit berbahan bakar gas alam dengan kapasitas total sedikitnya {MIN_MW['gas']} MW per heksagon (WRI GPPD v1.3)."),
    _t("geothermal", "PLTP (panas bumi)", "♨️", "#d9534f",
       f"Pembangkit panas bumi yang totalnya sedikitnya {MIN_MW['geothermal']} MW per heksagon (WRI GPPD v1.3)."),
    _t("wind", "PLTB (tenaga angin)", "🌬️", "#9fd8cb",
       f"Kluster pembangkit tenaga angin yang totalnya sedikitnya {MIN_MW['wind']} MW per heksagon (WRI GPPD v1.3)."),
    _t("solar", "PLTS (tenaga surya)", "☀️", "#ffc93c",
       f"Kluster pembangkit tenaga surya skala besar yang totalnya sedikitnya {MIN_MW['solar']} MW per heksagon "
       "(WRI GPPD v1.3; panel atap tidak termasuk)."),
]
RANK = {t["id"]: i for i, t in enumerate(TYPES)}
SUMMARY_NOTE = ("Hanya jumlah pembangkit yang dipetakan: tiap jenis punya ambang ukuran (lihat deskripsinya), jadi ini "
                "bukan total kapasitas terpasang provinsi atau nasional. Basis data WRI v1.3 (2021) tidak memuat "
                "pembangkit surya atau angin di Indonesia, sehingga kedua jenis itu bisa kosong.")


class Placer:
    """lon/lat → (x, y, Indonesian land cell). Points just offshore snap to a nearby land hex."""

    def __init__(self, world):
        self.proj = MapProjection.from_dict(world["projection"])
        self.grid = HexGrid(**world["grid"])
        self.owner = world["owner"]

    def land_cell(self, x, y, rings: int = SNAP_RINGS) -> int:
        """The land cell at x/y, else the nearest one in the first ring (up to `rings`) holding any; -1 if none."""
        cell = self.grid.cell_at(x, y)
        if cell < 0:
            return -1
        if self.owner[cell] >= 0:
            return cell
        seen, frontier = {cell}, [cell]
        for _ in range(rings):
            ring = []
            for c in frontier:
                for n in self.grid.neighbours(c):
                    if n not in seen:
                        seen.add(n)
                        ring.append(n)
            land = [n for n in ring if self.owner[n] >= 0]
            if land:
                return min(land, key=lambda n: _dist2(self.grid.center(*self.grid.col_row(n)), (x, y)))
            frontier = ring
        return -1


def _dist2(a, b) -> float:
    return (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2


def _fmt(n: float) -> str:
    return f"{n:,.0f}".replace(",", ".")


def power_plants(world: dict, plants: list[dict]) -> tuple[list[dict], dict]:
    place = Placer(world)
    groups = defaultdict(list)  # (fuel, cell) -> [(plant, x, y)]
    stats = {"snapped": 0, "dropped": 0}
    for p in plants:
        if p["fuel"] not in MIN_MW:
            continue
        x, y = place.proj(p["lon"], p["lat"])
        cell = place.land_cell(x, y)
        if cell < 0:
            stats["dropped"] += 1
            continue
        stats["snapped"] += place.grid.cell_at(x, y) != cell
        groups[(p["fuel"], cell)].append((p, x, y))

    items = []
    for (fuel, cell), group in groups.items():
        mw = sum(p["mw"] for p, _, _ in group)
        if mw < MIN_MW[fuel]:
            continue
        group.sort(key=lambda g: -g[0]["mw"])
        lead = group[0][0]
        x = sum(g[1] * g[0]["mw"] for g in group) / mw
        y = sum(g[2] * g[0]["mw"] for g in group) / mw
        if len(group) == 1:
            name, detail = lead["name"], ""
        else:
            name = f"{lead['name']} (+{len(group) - 1})"
            detail = f"{len(group)} pembangkit tergabung, terbesar {lead['name']} ({_fmt(lead['mw'])} MW)"
        owners = list(dict.fromkeys(p["owner"] for p, _, _ in group if p["owner"]))
        years = [p["year"] for p, _, _ in group if p["year"]]
        parts = [detail, ", ".join(owners[:2]) + (f" dan {len(owners) - 2} lainnya" if len(owners) > 2 else ""),
                 f"beroperasi sejak {min(years)}" if years else ""]
        items.append({"type": TYPE_OF.get(fuel, fuel), "name": name, "x": x, "y": y, "cell": cell, "value": round(mw),
                      "_ll": (lead["lon"], lead["lat"]), "detail": "; ".join(s for s in parts if s) or "data pemilik tidak tersedia"})
    return items, stats


def _settle(items: list[dict], grid: HexGrid) -> int:
    """Round x/y, and move any point whose rounded position is not in its cell (snapped sites, a cluster's mean
    point) to that cell's centre, so x/y and cell always agree. Returns how many moved."""
    moved = 0
    for it in items:
        x, y = round(it["x"], 1), round(it["y"], 1)
        if grid.cell_at(x, y) != it["cell"]:
            x, y = (round(v, 1) for v in grid.center(*grid.col_row(it["cell"])))
            moved += 1
        it["x"], it["y"] = x, y
    return moved


def _seg_km(p, a, b) -> float:
    """Distance (km) from lon/lat point p to segment a-b (local equirectangular, fine at 30 km)."""
    k = math.cos(math.radians(p[1])) * 111.32
    ax, ay, bx, by = (a[0] - p[0]) * k, (a[1] - p[1]) * 111.32, (b[0] - p[0]) * k, (b[1] - p[1]) * 111.32
    px = py = 0.0
    dx, dy = bx - ax, by - ay
    t = 0.0 if dx == dy == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(ax + t * dx - px, ay + t * dy - py)


class Regencies:
    """lon/lat → kab/kota code from the geoBoundaries outlines: the one holding the point, else the nearest
    outline within NEAREST_KM, else None."""

    def __init__(self, regencies: list[dict]):
        self.codes = [r["code"] for r in regencies]
        self.shapes = [Shape(r["rings"]) for r in regencies]
        self.index = ShapeIndex(self.shapes, cell_km=1.0)  # buckets are 1 degree squares here

    def __call__(self, lon, lat):
        k = self.index.locate(lon, lat)
        if k >= 0:
            return self.codes[k]
        best, pad = (NEAREST_KM, None), NEAREST_KM / 100  # degrees, generous
        for code, s in zip(self.codes, self.shapes):
            x0, y0, x1, y1 = s.bbox
            if not (x0 - pad <= lon <= x1 + pad and y0 - pad <= lat <= y1 + pad):
                continue
            d = min(_seg_km((lon, lat), a, b) for r in s.rings for a, b in zip(r, r[1:] + r[:1]))
            if d < best[0]:
                best = (d, code)
        return best[1]


def locate(items: list[dict], world: dict, regencies: Regencies) -> int:
    """Set each item's `cbsa` (kab/kota holding the plant's own position, else the hex centre's kab/kota when no
    outline is near) and `state` (the abbr of that kab/kota's province, which is the province the plant is in even
    when a coarse hex belongs to its neighbour; the hex owner's abbr if the province has no hex). Returns how many
    items needed the hex fallback."""
    abbr_of = {f: PROVINCE_ABBR[f] for f in world["states"]}
    abbrs = list(abbr_of.values())
    owner, county, codes = world["owner"], world["county"], world["counties"]
    fallback = 0
    for it in items:
        c = it["cell"]
        code = regencies(*it.pop("_ll"))
        if code is None:
            fallback += 1
            code = codes[county[c]] if county[c] >= 0 else None
        it["cbsa"] = code
        it["state"] = abbr_of.get(code[:2]) if code else None
        if it["state"] is None:
            it["state"] = abbrs[owner[c]] if owner[c] >= 0 else None
    return fallback


def summarize(items: list[dict], types: list[dict]) -> dict:
    """National and per-province {type: {count, value, unit}} over the mapped items."""
    national = {t["id"]: {"count": 0, "value": 0, "unit": t["unit"]} for t in types}
    states: dict[str, dict] = {}
    for it in items:
        rows = [national[it["type"]]]
        if it["state"]:
            rows.append(states.setdefault(it["state"], {}).setdefault(it["type"], {"count": 0, "value": 0, "unit": "MW"}))
        for row in rows:
            row["count"] += 1
            row["value"] += it["value"]
    return {"note": SUMMARY_NOTE, "national": national, "states": dict(sorted(states.items()))}


def build() -> None:
    world = load_interim("_world")
    items, stats = power_plants(world, load_interim("wri_gppd")["plants"])
    items.sort(key=lambda it: (RANK[it["type"]], -it["value"]))
    moved = _settle(items, Placer(world).grid)
    fallback = locate(items, world, Regencies(load_interim("geoboundaries")["regencies"]))
    present = {it["type"] for it in items}
    types = [t for t in TYPES if t["id"] in present]
    write_web("resources.json", {"types": types, "items": items, "summary": summarize(items, types)})
    counts = defaultdict(int)
    for it in items:
        counts[it["type"]] += 1
    print("    " + ", ".join(f"{t['id']} {counts[t['id']]}" for t in TYPES))
    print(f"    {len(items)} items; {stats['snapped']} plants snapped to a nearby land hex, {stats['dropped']} dropped "
          f"(no Indonesian land hex within {SNAP_RINGS} hexes); {moved} items moved to their hex centre; "
          f"{fallback} items outside every outline took their hex's kab/kota")
