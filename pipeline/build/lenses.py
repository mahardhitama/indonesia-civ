"""Lenses = per-hex map overlays built from kab/kota data.

Each hex is sampled at 7 points (see world.py); a hex's value is the mean of the values of the kab/kota under those
samples (area-weighted: equal sample weight; samples with no kab/kota or no value are skipped, all skipped = null).
A kab/kota that never holds the most samples of any hex (small kota, island kabupaten) would vanish from every lens,
so the hexes it owns show its own value instead; so does a hex whose owner is not among its samples.

Each indicator uses, per kab/kota, its latest value; the lens year is the latest of those years, and the lens is
left out when fewer than 90 % of the 514 kab/kota have a value (the minimum wage is exempt). A lens whose values come
from more than one year says so in its `note`.
"""

from __future__ import annotations

import math
from collections import Counter

from ..core.store import load_interim, load_interim_payload, write_web
from .yields import economy, latest_years

REQUIRES = ["_world", "geoboundaries", "bps_api", "pdrb", "education", "wages"]
PRODUCES = ["lenses.json"]

MIN_COVERAGE = 0.9

GROUPS = [
    {"id": "penduduk", "name": "Penduduk"},
    {"id": "ekonomi", "name": "Ekonomi"},
    {"id": "pendidikan", "name": "Pendidikan"},
]

DOMAIN_NOTE = " Warna mencakup persentil ke-2 hingga ke-98 dari semua sel; nilai di luar itu digambar dengan warna ujung."
UMP_NOTE = ("Kab/kota tanpa UMK memakai UMP provinsinya; sel-selnya bertanda UMP. Upah minimum 2026 berlaku untuk "
            "pekerja baru, bukan rata-rata upah sebenarnya.")

INCOME = ["#3a1c0b", "#7a4413", "#b8781f", "#e3b23c", "#f6e27f", "#fffbe0"]
BLUE = ["#08203e", "#0f4c81", "#2a7fc1", "#5fa8e0", "#a6d1f2", "#eaf5ff"]
HEAT = ["#03051a", "#4c1d4b", "#a11a5b", "#e83f3f", "#f69c73", "#faebdd"]
VIRIDIS = ["#00224e", "#35456c", "#666970", "#948e77", "#c8b866", "#fee838"]
PURPLE = ["#1a0a2e", "#3f1d6b", "#6a3fa0", "#9a72c9", "#c9a9e6", "#f3e8ff"]
GREEN = ["#0b1f0f", "#14401c", "#1f6b2b", "#3a9443", "#7fc07a", "#d5efcd"]
TEAL = ["#0b2a2e", "#165a5c", "#2f8f83", "#7cc29a", "#d4ecb0", "#ffffe0"]

# id → metadata; `src` = (builder source, indicator key) read by build(); digits = decimals kept in cell values.
LENSES = [
    {"id": "density", "group": "penduduk", "name": "Kepadatan", "icon": "l-people", "emoji": "👥",
     "unit": "jiwa / km²", "format": "float", "scale": "log", "higher_is": "neutral", "ramp": ["#1b1035", "#4b2377", "#9a3b8a", "#e0645e", "#f9b24a", "#fff3a8"],
     "source": "bps_api", "digits": 2,
     "description": "Penduduk per km² luas kab/kota (BPS; luas dari batas geoBoundaries), dirata-rata dari kab/kota di setiap sel."},
    {"id": "pdrb_per_capita", "group": "ekonomi", "name": "PDRB per kapita", "icon": "l-income", "emoji": "💵",
     "unit": "rupiah per orang per tahun", "format": "idr", "scale": "log", "higher_is": "good", "ramp": INCOME,
     "source": "pdrb", "digits": 0,
     "description": "PDRB atas dasar harga berlaku dibagi jumlah penduduk kab/kota pada tahun yang sama (BPS). Kab/kota kaya tambang atau "
                    "industri tampak sangat tinggi karena nilai tambahnya tidak seluruhnya dinikmati penduduk setempat."},
    {"id": "growth", "group": "ekonomi", "name": "Pertumbuhan ekonomi", "icon": "l-growth", "emoji": "📈",
     "unit": "pertumbuhan PDRB riil per tahun", "format": "pct", "scale": "linear", "higher_is": "good", "ramp": BLUE,
     "source": "pdrb", "digits": 4,
     "description": "Pertumbuhan PDRB atas dasar harga konstan (ADHK) dari tahun sebelumnya (BPS)."},
    {"id": "poverty", "group": "ekonomi", "name": "Kemiskinan", "icon": "l-poverty", "emoji": "🥣",
     "unit": "persen penduduk miskin", "format": "pct", "scale": "linear", "higher_is": "bad", "ramp": HEAT,
     "source": "bps_api", "digits": 4,
     "description": "Persentase penduduk di bawah garis kemiskinan (BPS, Susenas)."},
    {"id": "tpt", "group": "ekonomi", "name": "Pengangguran", "icon": "l-unemployment", "emoji": "🧑‍💼",
     "unit": "tingkat pengangguran terbuka", "format": "pct", "scale": "linear", "higher_is": "bad", "ramp": HEAT,
     "source": "bps_api", "digits": 4,
     "description": "Tingkat Pengangguran Terbuka (TPT): penganggur sebagai persen angkatan kerja (BPS, Sakernas)."},
    {"id": "wage", "group": "ekonomi", "name": "Upah minimum", "icon": "l-wage", "emoji": "🪙",
     "unit": "rupiah per bulan", "format": "idr", "scale": "linear", "higher_is": "good", "ramp": INCOME,
     "source": "wages", "digits": 0,
     "description": "Upah Minimum Kabupaten/Kota (UMK) 2026; di kab/kota tanpa UMK berlaku Upah Minimum Provinsi (UMP)."},
    {"id": "ipm", "group": "pendidikan", "name": "IPM", "icon": "l-ipm", "emoji": "🧭",
     "unit": "indeks (0–100)", "format": "float", "scale": "linear", "higher_is": "good", "ramp": VIRIDIS,
     "source": "bps_api", "digits": 2,
     "description": "Indeks Pembangunan Manusia: gabungan umur panjang, pendidikan, dan standar hidup layak (BPS)."},
    {"id": "rls", "group": "pendidikan", "name": "Rata-rata lama sekolah", "icon": "l-rls", "emoji": "🏫",
     "unit": "tahun", "format": "years", "scale": "linear", "higher_is": "good", "ramp": PURPLE,
     "source": "bps_api", "digits": 2,
     "description": "Rata-rata lama sekolah penduduk usia 25 tahun ke atas (BPS)."},
    {"id": "hls", "group": "pendidikan", "name": "Harapan lama sekolah", "icon": "l-hls", "emoji": "🎓",
     "unit": "tahun", "format": "years", "scale": "linear", "higher_is": "good", "ramp": PURPLE,
     "source": "bps_api", "digits": 2,
     "description": "Harapan lama sekolah anak usia 7 tahun (BPS)."},
    {"id": "aps_16_18", "group": "pendidikan", "name": "Partisipasi sekolah 16–18", "icon": "l-aps", "emoji": "🧒",
     "unit": "persen usia 16–18 tahun yang bersekolah", "format": "pct", "scale": "linear", "higher_is": "good",
     "ramp": TEAL, "source": "education", "digits": 4,
     "description": "Angka Partisipasi Sekolah penduduk usia 16–18 tahun, usia SMA/SMK (BPS, Susenas)."},
    {"id": "literacy", "group": "pendidikan", "name": "Melek huruf", "icon": "l-literacy", "emoji": "📖",
     "unit": "persen penduduk 15 tahun ke atas", "format": "pct", "scale": "linear", "higher_is": "good",
     "ramp": TEAL, "source": "education", "digits": 4,
     "description": "Angka Melek Huruf penduduk usia 15 tahun ke atas (BPS, Susenas)."},
    {"id": "internet", "group": "pendidikan", "name": "Akses internet", "icon": "l-broadband", "emoji": "📶",
     "unit": "persen penduduk 5 tahun ke atas", "format": "pct", "scale": "linear", "higher_is": "good",
     "ramp": GREEN, "source": "education", "digits": 4,
     "description": "Persentase penduduk usia 5 tahun ke atas yang mengakses internet dalam 3 bulan terakhir (BPS, Susenas)."},
]
EDUCATION_KEY = {"aps_16_18": "aps_16_18", "literacy": "melek_huruf", "internet": "internet"}  # R3: melek_huruf → literacy


def nice(v: float, up: bool) -> float:
    """v rounded outward (up or down) to 2 significant digits."""
    if v == 0:
        return 0
    mag = 10 ** (math.floor(math.log10(abs(v))) - 1)
    return round((math.ceil if up else math.floor)(v / mag) * mag, 10)


def percentile_domain(values: list, log: bool) -> list[float] | None:
    """[2nd, 98th] percentile of the non-null hex values, rounded outward; positive values only on a log scale."""
    vals = sorted(v for v in values if v is not None and (v > 0 or not log))
    if not vals:
        return None
    lo, hi = vals[int(0.02 * (len(vals) - 1))], vals[int(0.98 * (len(vals) - 1))]
    lo, hi = nice(lo, False), nice(hi, True)
    return [lo, hi] if hi > lo else [lo, nice(vals[-1], True)]


def cell_kabs(world: dict, override: bool = True) -> list[list[int]]:
    """Per hex, the kab/kota indexes (one per sample) its value averages. With `override`, a hex whose owner kab/kota
    is not among its samples, or is the most common sample of no hex anywhere, is just [owner]."""
    cells = [[k for k in s if k >= 0] for s in world["county_samples"]]
    if not override:
        return cells
    main = set()
    for ks in cells:
        c = Counter(ks)
        main |= {k for k, n in c.items() if n == max(c.values())}
    return [[o] if o >= 0 and (o not in ks or o not in main) else ks for o, ks in zip(world["county"], cells)]


def latest(per_code: dict[str, dict[int, float | None]], codes: list[str], scale: float = 1):
    """{code: (year, value)} from each code's latest non-null value in {year: value}."""
    out = {}
    for c in codes:
        ys = [(y, v) for y, v in per_code.get(c, {}).items() if v is not None]
        if ys:
            y, v = max(ys)
            out[c] = (y, v * scale)
    return out


def spread(cells, plain, kvals: dict[int, float], digits: int) -> list:
    """Mean of the kab/kota values over each hex's samples (the plain samples when the owner has no value)."""
    out = []
    for ks, ps in zip(cells, plain):
        vals = [kvals[k] for k in ks if k in kvals] or [kvals[k] for k in ps if k in kvals]
        out.append(round(sum(vals) / len(vals), digits) if vals else None)
    return out


def build() -> None:
    world = load_interim("_world")
    codes = world["counties"]
    area = {r["code"]: r["area_km2"] for r in load_interim("geoboundaries")["regencies"]}
    bps_payload, pdrb = load_interim_payload("bps_api"), load_interim("pdrb")
    ind = bps_payload["data"]["indicators"]
    education = load_interim("education")["indicators"]
    wages = load_interim("wages")
    years = latest_years(pdrb, ind)
    eco = {c: economy(c, pdrb, ind, years) for c in codes}
    k_all = set(codes)
    series = {  # lens id → {code: (year, value)}
        "density": {c: (years["population"], eco[c]["population"] / area[c]) for c in codes
                    if eco[c]["population"] is not None and area.get(c)},
        "pdrb_per_capita": {c: (years["gdp"], eco[c]["gdp"] / eco[c]["gdp_population"]) for c in codes
                            if eco[c]["gdp"] is not None and eco[c]["gdp_population"]},
        "growth": {c: (pdrb["years"][-1], eco[c]["growth"]) for c in codes if eco[c]["growth"] is not None},
    }
    for lid, key, scale in [("poverty", "poverty_pct", 0.01), ("tpt", "tpt", 0.01), ("ipm", "ipm", 1),
                            ("rls", "rls", 1), ("hls", "hls", 1)]:
        series[lid] = latest({c: {int(y): v.get(c) for y, v in ind[key]["years"].items()} for c in codes}, codes, scale)
    for lid, key in EDUCATION_KEY.items():
        e = education[key]
        series[lid] = {c: (e["other_years"].get(c, e["year"]), v) for c, v in e["values"].items() if v is not None}
    series["wage"] = {c: (wages["year"], w["amount"]) for c, w in wages["values"].items() if c in k_all}

    cells, plain = cell_kabs(world), cell_kabs(world, override=False)
    k_of = {c: k for k, c in enumerate(codes)}
    lenses = []
    for meta in LENSES:
        lid, ser = meta["id"], series[meta["id"]]
        cover = sum(c in ser for c in codes) / len(codes)
        if cover < MIN_COVERAGE and lid != "wage":
            print(f"    {lid}: omitted, {cover:.0%} of kab/kota have a value")
            continue
        year = max(y for y, _ in ser.values())
        older = sorted({y for y, _ in ser.values() if y != year})
        lens = {**{k: v for k, v in meta.items() if k != "digits"}}
        lens["values"] = spread(cells, plain, {k_of[c]: v for c, (_, v) in ser.items()}, meta["digits"])
        if older:
            n = sum(y != year for y, _ in ser.values())
            lens["note"] = f"Data tahun {year}; {n} kab/kota memakai data tahun sebelumnya ({', '.join(map(str, older))})."
        if lid == "wage":
            have = {k_of[c] for c in ser}
            ump = {k_of[c] for c in ser if wages["values"][c]["kind"] == "UMP"}
            lens["note"] = UMP_NOTE
            lens["tags"] = []
            for ks, ps in zip(cells, plain):  # UMP when most of the hex's samples are kab/kota on the UMP
                use = [k for k in ks if k in have] or [k for k in ps if k in have]
                lens["tags"].append("UMP" if 2 * sum(k in ump for k in use) > len(use) else None)
        lens["domain"] = percentile_domain(lens["values"], lens["scale"] == "log")
        lens["description"] += f" Data tahun {year}." + DOMAIN_NOTE
        lenses.append(lens)
        print(f"    {lid}: {cover:.0%} coverage, year {year}, domain {lens['domain']}"
              f"{', ' + str(len(older)) + ' older year(s)' if older else ''}")

    groups = [g for g in GROUPS if any(l["group"] == g["id"] for l in lenses)]
    write_web("lenses.json", {"vintage": bps_payload["vintage"], "groups": groups, "lenses": lenses})
