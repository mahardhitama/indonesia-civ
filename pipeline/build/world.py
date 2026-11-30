"""The map itself: hex grid, land/water, relief, land cover, provinces ("states"), kab/kota ("counties"), rivers.

Adapted from usaciv's world builder: geoBoundaries ADM2 kab/kota outlines replace the Census state and county
outlines (a hex's province is the first two digits of its kab/kota code), MODIS IGBP land cover replaces NLCD,
and the cylindrical equal-area MapProjection replaces Albers.

Also saves interim "_world" (grid + projection + per-cell province/kab-kota/water/cover)
so the other builders can drop their data onto the same hexes.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from pathlib import Path

from ..core.geo import MapProjection, Shape, ShapeIndex, ring_contains
from ..core.hexgrid import SQRT3, HexGrid
from ..core.store import load_interim, save_interim, write_web
from ..sources.etopo import LAT as ETOPO_LAT, LON as ETOPO_LON
from ..sources.landcover import IGBP_TO_COVER

REQUIRES = ["geoboundaries", "bps_regions", "natural_earth", "etopo", "landcover"]
PRODUCES = ["_world", "world.json"]

HEX_RADIUS_KM = 15.0
MARGIN_KM = 200.0

# Province abbreviations in common Indonesian use (Kemendagri publishes none officially). Most are 2-5 letters;
# the customary ones for the Kalimantan, Sulawesi, Jawa Tengah, Banten and new Papua provinces are longer.
PROVINCE_ABBR = {
    "11": "ACEH", "12": "SUMUT", "13": "SUMBAR", "14": "RIAU", "15": "JAMBI", "16": "SUMSEL", "17": "BKL",
    "18": "LPG", "19": "BABEL", "21": "KEPRI", "31": "DKI", "32": "JABAR", "33": "JATENG", "34": "DIY",
    "35": "JATIM", "36": "BANTEN", "51": "BALI", "52": "NTB", "53": "NTT", "61": "KALBAR", "62": "KALTENG",
    "63": "KALSEL", "64": "KALTIM", "65": "KALTARA", "71": "SULUT", "72": "SULTENG", "73": "SULSEL",
    "74": "SULTRA", "75": "GTLO", "76": "SULBAR", "81": "MALUKU", "82": "MALUT", "91": "PABAR", "92": "PBD",
    "94": "PAPUA", "95": "PAPSEL", "96": "PAPTENG", "97": "PAPPEG",
}
# Kab/kota names that BPS labels misleadingly. 6302 is Kabupaten Kotabaru (Kalimantan Selatan), which the BPS
# list spells "Kota Baru": shown as "Kotabaru" so the UI doesn't present it as a kota (city).
NAME_OVERRIDE = {"6302": "Kotabaru"}

# Cell owner codes (besides province index >= 0)
WATER, FOREIGN = -1, -2

# --- tables (written to world.json so the frontend and Almanac read one definition) ---------

LAND, OCEAN, COAST, LAKE = range(4)
TIDAL_SEA_SHARE = 0.5  # share of ETOPO samples below 0 m that keeps a sea-centred hex as water
COAST_DEPTH_M = -200
WATER_TABLE = [
    {"id": LAND, "name": "Daratan", "rule": "Sedikitnya 4 dari 7 titik sampel heksagon (pusat + 6) jatuh di batas kab/kota geoBoundaries atau batas negara Natural Earth, kecuali pusatnya laut dan rata-rata ETOPO1 di atau di bawah permukaan laut, atau sedikitnya separuh sampel ETOPO1-nya begitu (selat dan teluk sempit tetap perairan)."},
    {"id": OCEAN, "name": "Laut dalam", "color": "#1b4266", "rule": "Laut lebih dalam dari 200 m dan tidak bersebelahan dengan daratan."},
    {"id": COAST, "name": "Pesisir", "color": "#2d6d97", "rule": "Laut di sebelah heksagon daratan, atau lebih dangkal dari 200 m (rata-rata ETOPO1)."},
    {"id": LAKE, "name": "Danau", "color": "#3a80b0", "rule": "Heksagon perairan (sebagian besar dari 7 titik sampelnya bukan daratan) yang titik danau Natural Earth 1:50m-nya lebih banyak dari titik laut, atau berada di atas permukaan laut."},
]

WATER_NOTE = (
    "geoBoundaries kab/kota outlines and Natural Earth country and lake outlines don't meet exactly. A sea hex whose "
    "ETOPO1 mean is above sea level (and under half of its samples below it) becomes land when at least 4 of its 6 neighbours are land, or when it touches both "
    "Indonesian and foreign land, but never when its land neighbours are on two different islands (a strait); it takes the neighbours' majority owner. Narrow straits and bays stay water when the hex centre is sea and its "
    "ETOPO1 mean is at or below sea level or at least half of its ETOPO1 samples are. A sea hex's "
    "elevation is the mean of its ETOPO1 samples below sea level (its water depth). Islands: kab/kota outline rings "
    "that share a vertex or lie inside one another form one island; a land hex takes the island of most of its "
    "samples, and where two land hexes of different islands meet the map draws a strait channel along their edge."
)

FLAT, HILLS, MOUNTAINS, PEAKS = range(4)
LAND_MIN_ALT_M = -100  # ETOPO samples below this inside a land hex are treated as sea floor
RELIEF_TABLE = [
    {"id": FLAT, "name": "Datar", "rule": "Simpangan baku ketinggian di dalam heksagon di bawah 85 m."},
    {"id": HILLS, "name": "Perbukitan", "rule": "Simpangan baku ketinggian ≥ 85 m."},
    {"id": MOUNTAINS, "name": "Pegunungan", "rule": "Simpangan baku ketinggian ≥ 260 m, atau rata-rata ketinggian ≥ 2.300 m."},
    {"id": PEAKS, "name": "Puncak", "rule": "Rata-rata ketinggian ≥ 2.700 m (alpin)."},
]
RELIEF_NOTE = (
    "From ETOPO1 samples (~5.6 km apart, about 20 per hex) with altitude ≥ -100 m, so bays and sea floor don't "
    "count; all samples are used if none qualify. Water hexes are always flat."
)

URBAN_MIN_PCT = 30
# id, key, name, colour, rule. Ids are fixed by docs/DATA_CONTRACTS.md; the IGBP classes per id come from
# sources/landcover.py.
FOREST_RULE = (
    "Gabungan hutan lahan kering primer/sekunder, hutan rawa, hutan mangrove dan hutan tanaman; MODIS juga sering "
    "membaca perkebunan (mis. sawit) sebagai hutan. Hutan (IGBP 1-5) kelompok terbesar; tiga warna dasarnya menunjukkan "
    "jenis terbesar: gugur daun (3, 4), selalu hijau (1, 2: sebagian besar hutan hujan tropis) atau campuran (5)."
)
# Display names follow the Kemenhut land-cover classes (SNI 7645-1:2014), merged to what MODIS can tell apart. The three
# forest ids share one name and one rule (the Almanak lists them as one "Hutan" row); pasture never occurs and is hidden
# from user-facing lists, but its row stays because the contract fixes ids 0-11.
COVER = [
    (1, "forest_deciduous", "Hutan", "#4f7a35", FOREST_RULE),
    (2, "forest_evergreen", "Hutan", "#2f5a3a", FOREST_RULE),
    (3, "forest_mixed", "Hutan", "#43703f", FOREST_RULE),
    (4, "scrub", "Semak belukar", "#c9b07a", "Semak rapat atau terbuka (6, 7) kelompok terbesar."),
    (5, "grassland", "Savana/padang rumput", "#a9b35a", "Sabana berkayu, sabana dan padang rumput (8, 9, 10) kelompok terbesar."),
    (6, "pasture", "Padang gembala (tidak dipakai)", "#8fb04e", "Tidak ada di klasifikasi Kemenhut maupun IGBP, jadi tidak pernah muncul dan tidak ditampilkan."),
    (7, "cropland", "Pertanian", "#c2b84e", "Gabungan sawah, pertanian lahan kering dan pertanian lahan kering campur semak. Lahan pertanian dan mosaik pertanian/vegetasi alami (12, 14) kelompok terbesar."),
    (8, "wetland", "Rawa", "#4f8a6e", "Lahan basah tanpa hutan; hutan rawa dan mangrove masuk Hutan. Lahan basah permanen (11) kelompok terbesar."),
    (9, "urban", "Permukiman", "#8a8378", f"Lahan terbangun (13) ≥ {URBAN_MIN_PCT}% daratan heksagon, apa pun isi lainnya."),
    (10, "barren", "Tanah terbuka", "#bfae95", "Lahan terbuka/tandus (16) kelompok terbesar."),
    (11, "ice", "Es & salju", "#e8eef2", "Tidak ada kelas Kemenhut; hanya gletser Puncak Jaya: heksagon daratan di sana yang sampel ETOPO1 tertingginya ≥ 4.400 m."),
]
# The part before the blank line is the user-facing note the Almanak shows; the rest documents the method.
COVER_NOTE = (
    "Nama kelas mengikuti klasifikasi penutupan lahan Kementerian Kehutanan (SNI 7645-1:2014). Datanya dari citra MODIS "
    "(piksel ~2 km), yang tidak bisa membedakan semua 23 kelas Kemenhut, jadi beberapa kelas digabung.\n\n"
    "From MODIS MCD12Q1 IGBP land cover (~2 km pixels), sampled on a 2 km lattice inside each Indonesian hex (about "
    "150 points). Water and no-data pixels are ignored; shares are of the remaining land points, rounded to whole "
    "percent, and the urban threshold is applied to the rounded developed share. Foreign hexes have cover 0 (none). "
    "The source renders snow and ice like its no-data colour, so ice comes from elevation instead (Puncak Jaya only)."
)
# Groups competing for the dominant cover, by cover id (urban is decided by its threshold first).
GROUPS = {
    "forest": (1, 2, 3), "scrub": (4,), "grassland": (5,), "pasture": (6,), "cropland": (7,),
    "wetland": (8,), "barren": (10,), "ice": (11,),
}
URBAN_ID, ICE_ID, FALLBACK_COVER = 9, 11, 2
PCT = {
    "forest": (1, 2, 3), "crop": (7,), "pasture": (6,), "grass": (5,), "shrub": (4,),
    "wetland": (8,), "developed": (9,),
}
LANDCOVER_STEP_KM = 2.0

# Ice: the only glaciers are on Puncak Jaya (Carstensz, 4,884 m). The land-cover source loses them (white =
# no-data), so a land hex inside this lon/lat box whose highest ETOPO1 sample is ≥ 4,400 m is ice (cover 11).
GLACIER_BOX = (136.5, -4.5, 137.7, -3.7)  # lon0, lat0, lon1, lat1
GLACIER_MIN_M = 4400


def is_glacier(lon: float, lat: float, elev_max: float) -> bool:
    x0, y0, x1, y1 = GLACIER_BOX
    return x0 <= lon <= x1 and y0 <= lat <= y1 and elev_max >= GLACIER_MIN_M


def classify_relief(mean: float, std: float) -> int:
    if mean >= 2700:
        return PEAKS
    if std >= 260 or mean >= 2300:
        return MOUNTAINS
    if std >= 85:
        return HILLS
    return FLAT


def is_valley_floor(samples: list) -> bool:
    """True when the lower 60% of a hex's land samples is flat lowland (within 60 m, under 400 m): the hex is mostly
    valley floor even if a range at its edge makes the whole hex's spread look hilly or mountainous."""
    if len(samples) < 6:
        return False
    v = sorted(samples)
    lo = v[: max(3, int(len(v) * 0.6))]
    return lo[-1] < 400 and lo[-1] - lo[0] < 60


def dominant_cover(counts: Counter, land: int) -> int:
    """Cover id for a hex from its cover-id counts (land = points that are not water or no-data)."""
    if not land:
        return 0
    if round(100 * counts[URBAN_ID] / land) >= URBAN_MIN_PCT:  # same rounding as pct.developed
        return URBAN_ID
    best, best_n = None, 0
    for g, ids in GROUPS.items():  # dict order breaks ties
        n = sum(counts[c] for c in ids)
        if n > best_n:
            best, best_n = g, n
    if best is None:
        return 0  # only urban land below the threshold
    return max(GROUPS[best], key=lambda c: counts[c])


def representative_point(shape: Shape) -> tuple[float, float]:
    """A point inside the shape's largest ring: its centroid if inside the shape, else the interior point of a
    21×21 scan of the ring's bounding box nearest that centroid (else the ring's first vertex)."""
    def area_centroid(ring):
        a = cx = cy = 0.0
        for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
            f = x0 * y1 - x1 * y0
            a, cx, cy = a + f, cx + (x0 + x1) * f, cy + (y0 + y1) * f
        return (abs(a) / 2, (cx / (3 * a), cy / (3 * a))) if a else (0.0, ring[0])

    area, (cx, cy) = max((area_centroid(r) for r in shape.rings), key=lambda t: t[0])
    if shape.contains(cx, cy):
        return cx, cy
    ring = next(r for r in shape.rings if area_centroid(r)[0] == area)
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    x0, y0, w, h = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    pts = [(x0 + w * (a + 0.5) / 21, y0 + h * (b + 0.5) / 21) for a in range(21) for b in range(21)]
    inside = [p for p in pts if shape.contains(*p)]
    return min(inside, key=lambda p: math.dist(p, (cx, cy))) if inside else ring[0]


def fit_projection(rings) -> tuple[MapProjection, float, float]:
    """Projection that puts the lon/lat rings' bounding box at the margin; returns (projection, width, height)."""
    probe = MapProjection(0, 0, 0)
    pts = [probe._proj(lon, lat) for ring in rings for lon, lat in ring]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    proj = MapProjection(min(xs), max(ys), MARGIN_KM)
    return proj, max(xs) - min(xs) + 2 * MARGIN_KM, max(ys) - min(ys) + 2 * MARGIN_KM


def simplify(points: list[tuple[float, float]], min_km: float) -> list[tuple[float, float]]:
    out = [points[0]]
    for p in points[1:-1]:
        if math.dist(p, out[-1]) >= min_km:
            out.append(p)
    out.append(points[-1])
    return out


def clip_segment(p, q, w, h):
    """Liang–Barsky: the part of segment p→q inside [0,w]×[0,h], or None."""
    (x0, y0), (x1, y1) = p, q
    dx, dy = x1 - x0, y1 - y0
    t0, t1 = 0.0, 1.0
    for pk, qk in ((-dx, x0), (dx, w - x0), (-dy, y0), (dy, h - y0)):
        if pk == 0:
            if qk < 0:
                return None
            continue
        t = qk / pk
        if pk < 0:
            t0 = max(t0, t)
        else:
            t1 = min(t1, t)
        if t0 > t1:
            return None
    return (x0 + t0 * dx, y0 + t0 * dy), (x0 + t1 * dx, y0 + t1 * dy)


def clip_polyline(pts, w, h) -> list[list[tuple[float, float]]]:
    """Split a polyline into the pieces that lie inside the map rectangle."""
    pieces, cur = [], []
    for p, q in zip(pts, pts[1:]):
        seg = clip_segment(p, q, w, h)
        if seg is None:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = []
            continue
        a, b = seg
        if cur and math.dist(cur[-1], a) < 1e-9:
            cur.append(b)
        else:
            if len(cur) >= 2:
                pieces.append(cur)
            cur = [a, b]
        if b != q:  # left the map inside this segment
            pieces.append(cur)
            cur = []
    if len(cur) >= 2:
        pieces.append(cur)
    return pieces


def land_runs(pts, is_land, step: float = 2.0) -> list[list[tuple[float, float]]]:
    """Split a projected polyline (densified every `step` km) into the runs whose points satisfy is_land."""
    runs, cur = [], []
    for k, (p, q) in enumerate(zip(pts, pts[1:])):
        n = max(1, math.ceil(math.dist(p, q) / step))
        for j in range(0 if k == 0 else 1, n + 1):
            t = j / n
            pt = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
            if is_land(pt):
                cur.append(pt)
            else:
                if len(cur) >= 2:
                    runs.append(cur)
                cur = []
    if len(cur) >= 2:
        runs.append(cur)
    return runs


def join_lines(lines: list[list[tuple[float, float]]], tol: float = 0.5) -> list[list[tuple[float, float]]]:
    """Greedily join polylines whose ends meet (within `tol` km), reversing pieces as needed."""
    lines = [list(l) for l in lines]
    joined = True
    while joined:
        joined = False
        for a in range(len(lines)):
            for b in range(len(lines)):
                if a == b or not lines[a] or not lines[b]:
                    continue
                la, lb = lines[a], lines[b]
                for la2, lb2 in ((la, lb), (la, lb[::-1]), (la[::-1], lb), (la[::-1], lb[::-1])):
                    if math.dist(la2[-1], lb2[0]) <= tol:
                        lines[a] = la2 + lb2[1:]
                        lines[b] = []
                        joined = True
                        break
        lines = [l for l in lines if l]
    return lines


def hex_lattice(radius: float, step: float) -> list[tuple[float, float]]:
    """Offsets of a square lattice (spacing `step`) that fall inside a pointy-top hex."""
    half_w = SQRT3 / 2 * radius
    n = int(radius // step) + 1
    out = []
    for iy in range(-n, n + 1):
        for ix in range(-n, n + 1):
            x, y = (ix + 0.5) * step, (iy + 0.5) * step
            if abs(x) <= half_w and abs(y) <= radius - abs(x) / SQRT3:
                out.append((x, y))
    return out


def majority(values: list, centre) -> object:
    """Most common value; ties go to `centre` if it is among the tied, else to the first seen."""
    counts = Counter(values)
    top = max(counts.values())
    tied = [v for v in counts if counts[v] == top]
    return centre if centre in tied else tied[0]


# Straits the map must show as water between islands (pipeline check): each side is kab/kota code prefixes, or a
# (lon, lat) point whose hex is taken. The two sides' hexes must share no island id.
STRAITS = [
    ("Selat Bali (Bali / Jawa Timur)", ("51",), ("3510", "3511", "3512", "3513")),
    ("Selat Madura (Madura / Jawa)", ("3526", "3527", "3528", "3529"), ("3578", "3515", "3514", "3513")),
    ("Selat Lombok (Lombok / Bali)", ("5201", "5202", "5203", "5208", "5271"), ("51",)),
    ("Selat Sunda (Sumatera / Jawa)", ("18",), ("36",)),
    ("Selat Bangka (Bangka / Sumatera Selatan)", ("1901", "1903", "1904", "1905", "1971"), ("16",)),
    ("Selat Muli (Pulau Dolok / Merauke daratan)", (138.4, -7.9), (140.0, -8.0)),
]


def strait_problems(w: dict, straits=STRAITS) -> list[str]:
    """For each strait, a message if the two sides share an island or a side has no Indonesian land hex."""
    grid = HexGrid(**w["grid"])
    proj = MapProjection.from_dict(w["projection"])
    codes = [c["geoid"] for c in w["counties"]]
    island, county = w["island"], w["county"]

    def side(spec):
        if isinstance(spec[0], (int, float)):
            cells = [grid.cell_at(*proj(*spec))]
        else:
            cells = [i for i, k in enumerate(county) if k >= 0 and codes[k].startswith(spec)]
        return {island[i] for i in cells if i >= 0 and island[i] >= 0}

    out = []
    for name, a, b in straits:
        ia, ib = side(a), side(b)
        if not ia or not ib:
            out.append(f"{name}: a side has no Indonesian land hex")
        elif ia & ib:
            out.append(f"{name}: both sides on island {sorted(ia & ib)}")
    return out


def check(web_dir: Path) -> list[tuple[str, str]]:
    path = Path(web_dir) / "world.json"
    if not path.exists():
        return [("NOTE", "world.json missing, island checks skipped")]
    w = json.loads(path.read_text())
    isl = w.get("island")
    n = len(w.get("owner") or [])
    if isl is None:
        return [("NOTE", "world.json has no island array, strait checks skipped")]
    if not isinstance(isl, list) or len(isl) != n:
        return [("FAIL", f"world.json island: expected a list of {n} ints")]
    bad = sum(1 for o, k in zip(w["owner"], isl) if not isinstance(k, int) or (k >= 0) != (o >= 0))
    if bad:
        return [("FAIL", f"world.json island: {bad} cells where island >= 0 does not match Indonesian land (owner >= 0)")]
    probs = strait_problems(w)
    out = [("FAIL", p) for p in probs]
    if not probs:
        out.append(("PASS", f"{len(set(isl)) - (-1 in isl)} islands; straits separate: " + ", ".join(s[0].split(" (")[0] for s in STRAITS)))
    return out


def ring_islands(rings: list) -> list[int]:
    """Island id per kab/kota outline ring: rings that share a vertex (neighbouring kab/kota on one coast) or lie
    inside one another (a polygon's holes, which enclaved kota fill) are one island. Ids in order of first ring."""
    parent = list(range(len(rings)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    def union(a, b):
        parent[find(a)] = find(b)

    first: dict = {}
    for k, ring in enumerate(rings):
        for p in ring:
            union(k, first.setdefault(tuple(p), k))
    boxes = [(min(x for x, _ in r), min(y for _, y in r), max(x for x, _ in r), max(y for _, y in r)) for r in rings]
    for k, ring in enumerate(rings):
        x, y = ring[0]
        for q, (x0, y0, x1, y1) in enumerate(boxes):
            if q != k and x0 < x < x1 and y0 < y < y1 and find(q) != find(k) and ring_contains(rings[q], x, y):
                union(k, q)
    ids: dict = {}
    return [ids.setdefault(find(k), len(ids)) for k in range(len(rings))]


def fills_gap(land_owners: list, land_islands: list) -> bool:
    """Sliver rule for an above-sea-level water hex, from its land neighbours' owners and islands: it becomes land
    with at least 4 land neighbours or on an Indonesian/foreign border, but never when those neighbours belong to two
    different Indonesian islands (that hex is a strait)."""
    if len({k for k in land_islands if k >= 0}) > 1:
        return False
    return len(land_owners) >= 4 or (FOREIGN in land_owners and any(o >= 0 for o in land_owners))


def build() -> None:
    bounds = load_interim("geoboundaries")["regencies"]
    regions = load_interim("bps_regions")
    ne = load_interim("natural_earth")
    etopo = load_interim("etopo")
    lc = load_interim("landcover")

    states = sorted(regions["provinces"], key=lambda p: p["code"])
    state_pos = {s["code"]: k for k, s in enumerate(states)}
    names = {r["code"]: NAME_OVERRIDE.get(r["code"], r["name"]) for r in regions["regencies"]}
    counties = sorted(bounds, key=lambda c: c["code"])
    missing = [c["code"] for c in counties if c["code"] not in names or c["code"][:2] not in state_pos]
    assert not missing, f"kab/kota outlines without a BPS name or province: {missing}"
    county_owner = [state_pos[c["code"][:2]] for c in counties]

    # Projection: fit the kab/kota outlines with a margin.
    proj, width, height = fit_projection(ring for c in counties for ring in c["rings"])
    grid = HexGrid.covering(width, height, HEX_RADIUS_KM)
    print(f"    grid {grid.cols}×{grid.rows} = {grid.size} hexes of {HEX_RADIUS_KM:g} km")
    (w_lon, n_lat) = proj.inverse(-grid.radius, -grid.radius)
    (e_lon, s_lat) = proj.inverse(grid.center(grid.cols - 1, 1)[0] + grid.radius, grid.center(0, grid.rows - 1)[1] + grid.radius)
    assert ETOPO_LON[0] <= w_lon and e_lon <= ETOPO_LON[1] and ETOPO_LAT[0] <= s_lat and n_lat <= ETOPO_LAT[1], (
        f"grid spans {w_lon:.2f}-{e_lon:.2f} E, {s_lat:.2f}-{n_lat:.2f} N: widen the ETOPO window in sources/etopo.py")

    def shape(rings):
        return Shape([[proj(lon, lat) for lon, lat in r] for r in rings])

    county_idx = ShapeIndex([shape(c["rings"]) for c in counties], cell_km=60)
    foreign_idx = ShapeIndex([shape(c["rings"]) for c in ne["countries"]], cell_km=200)
    lake_idx = ShapeIndex([shape(l["rings"]) for l in ne["lakes"]])
    # Islands: connected kab/kota outline rings (see ring_islands). Smallest ring first, so a point in an enclaved
    # kota finds the kota rather than the hole around it.
    all_rings = [r for c in counties for r in c["rings"]]
    ring_island = ring_islands(all_rings)
    ring_shapes = sorted(((shape([r]), ring_island[k]) for k, r in enumerate(all_rings) if len(r) >= 3),
                         key=lambda t: (t[0].bbox[2] - t[0].bbox[0]) * (t[0].bbox[3] - t[0].bbox[1]))
    ring_idx = ShapeIndex([sh for sh, _ in ring_shapes], cell_km=60)

    def island_at(x, y):
        k = ring_idx.locate(x, y)
        return ring_shapes[k][1] if k >= 0 else -1

    # --- elevation statistics per hex (land samples and all samples) -----------------------------
    stats_all = [[0, 0.0, 0.0] for _ in range(grid.size)]
    stats_land = [[0, 0.0, 0.0] for _ in range(grid.size)]
    samples_land = [[] for _ in range(grid.size)]  # land altitudes, for the peak height and the valley-floor test
    below_sea = [0] * grid.size  # ETOPO samples below 0 m ...
    below_sum = [0.0] * grid.size  # ... and their altitude sum
    for lat, lon, alt in zip(etopo["lat"], etopo["lon"], etopo["alt"]):
        i = grid.cell_at(*proj(lon, lat))
        if i < 0:
            continue
        if alt < 0:
            below_sea[i] += 1
            below_sum[i] += alt
        for st in (stats_all[i], stats_land[i]) if alt >= LAND_MIN_ALT_M else (stats_all[i],):
            st[0] += 1
            st[1] += alt
            st[2] += alt * alt
        if alt >= LAND_MIN_ALT_M:
            samples_land[i].append(alt)

    def sea_share(i):
        return below_sea[i] / stats_all[i][0] if stats_all[i][0] else 0.0

    def mean_std(st):
        n, s1, s2 = st
        if not n:
            return None, None
        m = s1 / n
        return m, math.sqrt(max(0.0, s2 / n - m * m))

    # --- ownership: majority of 7 sample points --------------------------------------------------
    # The centre plus six points 60% of the way to each corner. Each point is lake, a province (through its
    # kab/kota), foreign land or other water; the majority decides (the centre breaks ties). All seven also
    # give an area-weighted kab/kota mix for lenses.
    offsets = [(0.0, 0.0)] + [
        (0.6 * HEX_RADIUS_KM * math.cos(math.radians(60 * k - 30)), 0.6 * HEX_RADIUS_KM * math.sin(math.radians(60 * k - 30)))
        for k in range(6)
    ]
    owner = [WATER] * grid.size
    water = [OCEAN] * grid.size
    island = [-1] * grid.size  # majority island of the hex's kab/kota samples (Indonesian land only, set below)
    for i in range(grid.size):
        cx, cy = grid.center(*grid.col_row(i))
        kinds, votes = [], []
        for dx, dy in offsets:
            x, y = cx + dx, cy + dy
            if lake_idx.locate(x, y) >= 0:
                kinds.append("lake")
            elif (c := county_idx.locate(x, y)) >= 0:
                kinds.append(county_owner[c])
                votes.append(island_at(x, y))
            elif foreign_idx.locate(x, y) >= 0:
                kinds.append(FOREIGN)
            else:
                kinds.append("sea")
        land = [k for k in kinds if not isinstance(k, str)]
        m_all, _ = mean_std(stats_all[i])
        # Straits and bays narrower than half a hex stay water when the centre is sea and the hex is mostly
        # at or below sea level in ETOPO1.
        tidal = kinds[0] == "sea" and m_all is not None and (m_all <= 0 or sea_share(i) >= TIDAL_SEA_SHARE)
        if len(land) * 2 > len(kinds) and not tidal:
            ours = [k for k in land if k >= 0]
            n_foreign = len(land) - len(ours)
            if len(ours) > n_foreign or (len(ours) == n_foreign and kinds[0] != FOREIGN):
                owner[i] = majority(ours, kinds[0])
                island[i] = majority(votes, votes[0])
            else:
                owner[i] = FOREIGN
            water[i] = LAND
        else:
            wet = [k for k in kinds if isinstance(k, str)]
            # Points in neither the lake nor the land outlines are usually sea, but next to a lake they are
            # mostly gaps between the two datasets' shorelines, so a lake hex needs only to be above sea level.
            above_sea = m_all is not None and m_all > 0
            lakeish = "lake" in wet and (above_sea or majority(wet, kinds[0] if kinds[0] in wet else "lake") == "lake")
            water[i] = LAKE if lakeish else OCEAN

    # Sliver fix: geoBoundaries and Natural Earth outlines don't meet exactly, leaving water hexes on land along
    # the Borneo, Timor and New Guinea borders. A non-lake water hex whose ETOPO mean is above sea level becomes
    # land if at least 4 of its neighbours are land, or if it touches both Indonesian and foreign land, unless
    # its land neighbours are on two different islands (fills_gap). It takes its land neighbours' majority owner.
    slivers = []
    for i in range(grid.size):
        if water[i] != OCEAN:
            continue
        m, _ = mean_std(stats_all[i])
        nb = [j for j in grid.neighbours(i) if water[j] == LAND]
        land_nb = [owner[j] for j in nb]
        if m is not None and m > 0 and sea_share(i) < TIDAL_SEA_SHARE and fills_gap(land_nb, [island[j] for j in nb]):
            slivers.append((i, Counter(land_nb).most_common(1)[0][0]))
    for i, o in slivers:
        owner[i], water[i] = o, LAND
    print(f"    {len(slivers)} sliver water hexes turned into land: {[i for i, _ in slivers]}")

    # --- kab/kota for Indonesian cells -----------------------------------------------------------
    county = [-1] * grid.size
    county_samples: list[list[int]] = [[] for _ in range(grid.size)]
    for i in range(grid.size):
        if owner[i] >= 0:
            cx, cy = grid.center(*grid.col_row(i))
            county_samples[i] = [county_idx.locate(cx + dx, cy + dy) for dx, dy in offsets]
    # Hexes whose seven points all miss the kab/kota polygons (e.g. reclaimed slivers) borrow the most
    # common kab/kota of their same-province neighbours for the centre sample.
    borrowed = 0
    for i in range(grid.size):
        smp = county_samples[i]
        if smp and max(smp) < 0:
            nb = [k for j in grid.neighbours(i) if owner[j] == owner[i] for k in county_samples[j] if k >= 0]
            if nb:
                smp[0] = Counter(nb).most_common(1)[0][0]
                borrowed += 1
    # The hex's kab/kota must lie in its owner province (majority ownership can differ from the centre point):
    # the centre if it does, else the most common in-province sample, else any sample. county_samples keep
    # every point, so lenses still area-weight across province lines.
    off_state = 0
    for i, smp in enumerate(county_samples):
        valid = [k for k in smp if k >= 0]
        if not valid:
            continue
        same = [k for k in valid if county_owner[k] == owner[i]]
        pool = same or valid
        county[i] = smp[0] if smp[0] in pool else Counter(pool).most_common(1)[0][0]
        off_state += not same
    print(f"    {borrowed} hexes borrowed a neighbour's kab/kota; {off_state} have no kab/kota in their own province")

    # --- fallback: every kab/kota owns at least one hex ---------------------------------------------
    # Small kota and island kabupaten can lose every 4-of-7 majority. After the normal assignment, each kab/kota
    # that owns no hex (in code order) takes the hex containing representative_point() of its largest polygon. If an
    # earlier fallback region already took that hex, or it is the only hex of another kab/kota, it takes the nearest
    # free hex within 2 rings (by distance from the point to the hex centre, then cell index). The hex becomes land
    # of that kab/kota and its province, whatever it was (sea, lake, foreign land, another kab/kota's land); its
    # elevation, relief and cover are then computed like any land hex. county_samples: centre = the kab/kota, the
    # other six stay where they fall.
    owned = Counter(k for k in county if k >= 0)
    taken: set[int] = set()
    took = Counter()
    for k in range(len(counties)):
        if owned[k]:
            continue
        px, py = representative_point(county_idx.shapes[k])
        i0 = grid.cell_at(px, py)
        near = {i0} | {j for n in grid.neighbours(i0) for j in (n, *grid.neighbours(n))}
        free = [j for j in near if j not in taken and not (county[j] >= 0 and owned[county[j]] == 1)]
        i = min(free, key=lambda j: (math.dist(grid.center(*grid.col_row(j)), (px, py)), j))
        if water[i] != LAND:
            took["water"] += 1
        elif owner[i] == FOREIGN:
            took["foreign land"] += 1
        else:
            took["another kab/kota" + (" of another province" if owner[i] != county_owner[k] else "")] += 1
            owned[county[i]] -= 1
        owner[i], water[i], county[i] = county_owner[k], LAND, k
        island[i] = island_at(px, py)
        cx, cy = grid.center(*grid.col_row(i))
        county_samples[i] = [k] + [county_idx.locate(cx + dx, cy + dy) for dx, dy in offsets[1:]]
        owned[k] += 1
        taken.add(i)
    print(f"    {len(taken)} kab/kota without a hex got a fallback hex, taken from: {dict(took)}")

    # --- islands: every Indonesian land hex gets one; foreign land and water are -1 -----------------------------
    # Hexes without a kab/kota sample (slivers) take their land neighbours' most common island, spreading inwards;
    # one with none left is an island of its own. Ids are renumbered by hex count (0 = the largest island).
    for i in range(grid.size):
        if owner[i] < 0:
            island[i] = -1
    todo = [i for i in range(grid.size) if owner[i] >= 0 and island[i] < 0]
    while todo:
        found = [(i, Counter(island[j] for j in grid.neighbours(i) if owner[j] >= 0 and island[j] >= 0).most_common(1))
                 for i in todo]
        if not any(c for _, c in found):
            island[todo[0]] = max(island) + 1
        for i, c in found:
            if c:
                island[i] = c[0][0]
        todo = [i for i in todo if island[i] < 0]
    renum = {k: n for n, (k, _) in enumerate(Counter(k for k in island if k >= 0).most_common())}
    island = [renum.get(k, -1) for k in island]
    straits = sum(1 for i in range(grid.size) if island[i] >= 0
                  for j in grid.neighbours(i) if j > i and island[j] >= 0 and island[j] != island[i])
    print(f"    {len(renum)} islands; {straits} strait edges between land hexes of different islands")

    # --- elevation, water depth classes and relief -------------------------------------------------
    elev = [0] * grid.size
    relief = [FLAT] * grid.size
    elev_max = [0] * grid.size  # highest land sample (m): snow on high ranges whose mean is held down by valleys
    valley_floor = 0
    no_elev = 0
    for i in range(grid.size):
        if water[i] == LAND:
            m, sd = mean_std(stats_land[i])
            if m is None:
                m, sd = mean_std(stats_all[i])
                m = None if m is None else max(m, 0.0)
            if m is None:
                no_elev += 1
                continue  # elev 0, flat
            elev[i] = round(m)
            relief[i] = classify_relief(max(m, 0.0), sd)
            if relief[i] in (HILLS, MOUNTAINS) and is_valley_floor(samples_land[i]):
                relief[i] -= 1  # mostly flat lowland with a range at one edge
                valley_floor += 1
            if samples_land[i]:
                elev_max[i] = max(0, round(max(samples_land[i])))
        else:
            m, _ = mean_std(stats_all[i])
            if m is None:
                no_elev += 1
                elev[i] = -4000  # outside the elevation window: assume deep ocean
            elif water[i] != LAKE and below_sea[i]:
                elev[i] = round(below_sum[i] / below_sea[i])  # sea: mean depth of the samples under water
            else:
                elev[i] = min(round(m), 0)
            if water[i] == OCEAN:
                near_land = any(water[j] == LAND for j in grid.neighbours(i))
                water[i] = COAST if near_land or elev[i] > COAST_DEPTH_M else OCEAN
    print(f"    {no_elev} hexes without elevation samples; {valley_floor} valley-floor hexes eased one relief class")

    # --- land cover from MODIS IGBP (lat/lon raster, row 0 north) ----------------------------------
    cover = [0] * grid.size
    pct = {k: [0] * grid.size for k in PCT}
    if lc.get("unavailable"):
        # No land-cover raster: every Indonesian land hex is evergreen forest, shares unknown (null).
        for i in range(grid.size):
            if owner[i] >= 0:
                cover[i] = FALLBACK_COVER
                for k in PCT:
                    pct[k][i] = None
        print(f"    land cover unavailable ({lc.get('reason')}): Indonesian land hexes set to evergreen forest")
    else:
        rows, legend, step = lc["rows_data"], lc["legend"], lc["step_deg"]
        lon0, lat0, ncols, nrows = lc["lon0"], lc["lat0"], lc["cols"], lc["rows"]
        lattice = hex_lattice(HEX_RADIUS_KM, LANDCOVER_STEP_KM)
        no_cover = 0
        for i in range(grid.size):
            if owner[i] < 0:
                continue
            cx, cy = grid.center(*grid.col_row(i))
            counts: Counter = Counter()
            for ox, oy in lattice:
                lon, lat = proj.inverse(cx + ox, cy + oy)
                c, r = math.floor((lon - lon0) / step), math.floor((lat0 - lat) / step)
                if 0 <= c < ncols and 0 <= r < nrows:
                    counts[rows[r][c]] += 1
            counts = Counter({legend[ch]: n for ch, n in counts.items()})
            land = sum(n for cid, n in counts.items() if cid != 0)
            cover[i] = dominant_cover(counts, land)
            if not land:
                no_cover += 1
                continue
            for k, ids in PCT.items():
                pct[k][i] = round(100 * sum(counts[c] for c in ids) / land)
        print(f"    {len(lattice)} land-cover points per hex; {no_cover} Indonesian hexes without land-cover samples")
    ice = [i for i in range(grid.size) if owner[i] >= 0 and is_glacier(*proj.inverse(*grid.center(*grid.col_row(i))), elev_max[i])]
    for i in ice:
        cover[i] = ICE_ID
    print(f"    {len(ice)} Puncak Jaya glacier hexes (cover ice)")

    # --- rivers ----------------------------------------------------------------------------------
    # Lake centerlines are kept only where they cross land hexes (lakes narrower than half a hex), so rivers
    # don't stop in the middle of land; over water hexes they go.
    def on_land(pt):
        c = grid.cell_at(*pt)
        return c >= 0 and water[c] == LAND

    by_river: dict[tuple, list] = {}
    for r in ne["rivers"]:
        if r["rank"] > 8:
            continue
        line = [proj(lon, lat) for lon, lat in r["line"]]
        if (r.get("featurecla") or "").startswith("Lake Centerline"):
            parts = [run for p in clip_polyline(line, width, height) for run in land_runs(p, on_land)]
        else:
            parts = clip_polyline(line, width, height)
        by_river.setdefault((r["name"], r["rank"]), []).extend(parts)
    rivers = []
    for (name, rank), parts in by_river.items():
        for piece in join_lines(parts):
            if sum(math.dist(a, b) for a, b in zip(piece, piece[1:])) < 1.0:
                continue  # a corner clipped down to nothing
            pts = simplify(piece, 4.0)
            if len(pts) >= 2:
                rivers.append({"name": name, "rank": rank, "pts": [round(v, 1) for p in pts for v in p]})

    # --- summary: every province and kab/kota should own a hex -------------------------------------
    per_state = Counter(o for o in owner if o >= 0)
    per_county = Counter(k for k in county if k >= 0)
    print(f"    {sum(per_state.values())} Indonesian land hexes, {owner.count(FOREIGN)} foreign; hexes per province "
          f"{min(per_state.get(k, 0) for k in range(len(states)))}–{max(per_state.values(), default=0)}")
    no_hex = [f"{c['code']} {names[c['code']]}" for k, c in enumerate(counties) if not per_county[k]]
    assert not no_hex, f"kab/kota without a hex: {no_hex}"
    assert len(per_state) == len(states), f"provinces without a hex: {[s['code'] for k, s in enumerate(states) if not per_state[k]]}"

    igbp = {cid: sorted(c for c, v in IGBP_TO_COVER.items() if v == cid) for cid in range(12)}
    cover_table = [{"id": 0, "key": "none", "name": "Tidak ada", "rule": "Perairan, daratan negara lain, atau tidak ada piksel tutupan lahan."}] + [
        {"id": cid, "key": key, "name": name, "color": color, "igbp": igbp[cid], "rule": rule}
        for cid, key, name, color, rule in COVER
    ]
    tables = {
        "water": WATER_TABLE,
        "relief": RELIEF_TABLE,
        "cover": cover_table,
        "notes": {"water": WATER_NOTE, "relief": RELIEF_NOTE, "cover": COVER_NOTE},
    }
    states_out = [{"fips": s["code"], "abbr": PROVINCE_ABBR[s["code"]], "name": s["name"]} for s in states]
    write_web(
        "world.json",
        {
            "version": 2,
            "grid": grid.to_dict(),
            "width": round(width, 1),
            "height": round(height, 1),
            "margin": MARGIN_KM,
            "projection": proj.to_dict(),
            "owner": owner,
            "county": county,
            "elev": elev,
            "elev_max": elev_max,
            "water": water,
            "relief": relief,
            "cover": cover,
            "pct": pct,
            "island": island,
            "tables": tables,
            "states": states_out,
            "counties": [{"geoid": c["code"], "name": names[c["code"]]} for c in counties],
            "rivers": rivers,
        },
    )
    save_interim(
        "_world",
        {
            "grid": grid.to_dict(),
            "projection": proj.to_dict(),
            "owner": owner,
            "county": county,
            "county_samples": county_samples,
            "states": [s["code"] for s in states],
            "counties": [c["code"] for c in counties],
            "water": water,
            "cover": cover,
            "pct": pct,
        },
    )
