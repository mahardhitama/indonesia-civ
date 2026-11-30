"""The game-concept → real-data mapping, in one place.

Every yield is a slice of PDRB (BPS, rupiah, current prices) by business field (KBLI 2020 letters), so all five are
complete for every kab/kota and province. Each yield is defined once here and exported to the browser, so the UI and
the Almanac describe exactly what was computed.
"""

from __future__ import annotations

# PDRB business fields: readable key → (BPS letter(s), Indonesian label).
GDP_FIELDS = {
    "pertanian": ("A", "Pertanian, Kehutanan, dan Perikanan"),
    "pertambangan": ("B", "Pertambangan dan Penggalian"),
    "industri": ("C", "Industri Pengolahan"),
    "listrik_gas": ("D", "Pengadaan Listrik dan Gas"),
    "air_limbah": ("E", "Pengadaan Air, Pengelolaan Sampah, Limbah dan Daur Ulang"),
    "konstruksi": ("F", "Konstruksi"),
    "perdagangan": ("G", "Perdagangan Besar dan Eceran; Reparasi Mobil dan Sepeda Motor"),
    "transportasi": ("H", "Transportasi dan Pergudangan"),
    "akomodasi": ("I", "Penyediaan Akomodasi dan Makan Minum"),
    "informasi": ("J", "Informasi dan Komunikasi"),
    "keuangan": ("K", "Jasa Keuangan dan Asuransi"),
    "real_estat": ("L", "Real Estat"),
    "jasa_perusahaan": ("MN", "Jasa Perusahaan"),
    "pemerintahan": ("O", "Administrasi Pemerintahan, Pertahanan dan Jaminan Sosial Wajib"),
    "pendidikan": ("P", "Jasa Pendidikan"),
    "kesehatan": ("Q", "Jasa Kesehatan dan Kegiatan Sosial"),
    "jasa_lainnya": ("RSTU", "Jasa Lainnya"),
}
GDP_INDUSTRIES = {k: label for k, (_, label) in GDP_FIELDS.items()}
GDP_LETTERS = {k: letter for k, (letter, _) in GDP_FIELDS.items()}

# BPS var 2825 (workers 15+ by field, Sakernas August): the three fields BPS publishes per kab/kota.
JOB_FIELDS = {"pertanian": "Pertanian", "industri": "Industri Pengolahan", "jasa": "Jasa"}

PDRB_NOTE = "PDRB atas dasar harga berlaku (ADHB), rupiah per tahun, menurut lapangan usaha (BPS)."
YIELDS = [
    {"key": "food", "icon": "y-food", "emoji": "🌾", "label": "Pangan", "color": "#7fbf3f", "unit": "idr",
     "letters": ["A"], "industries": ["pertanian"],
     "description": f"Lapangan usaha A: pertanian, kehutanan, dan perikanan. {PDRB_NOTE}"},
    {"key": "production", "icon": "y-production", "emoji": "⚙️", "label": "Produksi", "color": "#d9823b",
     "unit": "idr", "letters": ["B", "C", "F"], "industries": ["pertambangan", "industri", "konstruksi"],
     "description": f"Lapangan usaha B + C + F: pertambangan dan penggalian, industri pengolahan, konstruksi. {PDRB_NOTE}"},
    {"key": "gold", "icon": "y-gold", "emoji": "💰", "label": "Emas", "color": "#f2c94c", "unit": "idr",
     "letters": [], "industries": [],
     "description": f"PDRB total, semua lapangan usaha (A–U). {PDRB_NOTE}"},
    {"key": "science", "icon": "y-science", "emoji": "🔬", "label": "Sains", "color": "#4fa3e0", "unit": "idr",
     "letters": ["J", "MN"], "industries": ["informasi", "jasa_perusahaan"],
     "description": f"Lapangan usaha J + M,N: informasi dan komunikasi, jasa perusahaan. {PDRB_NOTE}"},
    {"key": "culture", "icon": "y-culture", "emoji": "🎭", "label": "Budaya", "color": "#b07ce0", "unit": "idr",
     "letters": ["RSTU"], "industries": ["jasa_lainnya"],
     "description": f"Lapangan usaha R,S,T,U: jasa lainnya (termasuk kesenian dan rekreasi). {PDRB_NOTE}"},
]


def pdrb_yields(row: dict | None) -> dict:
    """{yield key: rupiah|None} from one PDRB row {letter: rupiah|None, "total": ...}.

    A "-" (null) field counts as 0 only when the row's total is published (BPS's dashes add up to the total);
    without a total every yield is null."""
    total = (row or {}).get("total")
    if total is None:
        return {y["key"]: None for y in YIELDS}
    return {y["key"]: (sum(row.get(l) or 0 for l in y["letters"]) if y["letters"] else total) for y in YIELDS}


def growth(adhk: dict, years: list[int], code: str) -> float | None:
    """Real PDRB growth (ADHK total) between years[-2] and years[-1], a fraction; None if either is missing."""
    a = (adhk.get(str(years[-2]), {}).get(code) or {}).get("total")
    b = (adhk.get(str(years[-1]), {}).get(code) or {}).get("total")
    return round(b / a - 1, 4) if a and b is not None else None


def economy(code: str, pdrb: dict, ind: dict, years: dict) -> dict:
    """The economic profile of one region code (kab/kota 4-digit, province 2-digit, nation "00") from its own BPS rows
    only (never sums of other rows). `years`: {"gdp", "population", "unemployment", "jobs"} → year used."""
    def val(name, year):
        return ind[name]["years"].get(str(year), {}).get(code)

    row = pdrb["adhb"].get(str(years["gdp"]), {}).get(code)
    gdp = (row or {}).get("total")
    workers = val("workers_by_field", years["jobs"])
    jobs = {k: workers.get(f) for k, f in JOB_FIELDS.items()} if workers else None
    tpt = val("tpt", years["unemployment"])
    return {
        "population": val("population", years["population"]),
        # Population in the PDRB year, the only denominator for per-capita PDRB (never another year's population).
        "gdp_population": val("population", years["gdp"]),
        "employed": sum(jobs.values()) if jobs and None not in jobs.values() else None,
        "yields": pdrb_yields(row),
        "jobs": jobs,
        "unemployment": round(tpt / 100, 4) if tpt is not None else None,
        "gdp": gdp,
        "gdp_year": years["gdp"],
        "gdp_by_industry": {k: row.get(l) for k, l in GDP_LETTERS.items()} if gdp is not None else None,
        "growth": growth(pdrb["adhk"], pdrb["years"], code),
        "growth_years": pdrb["years"][-2:],
    }


def latest_years(pdrb: dict, ind: dict) -> dict:
    """The year each field uses: PDRB's latest; for indicators the latest year with any kab/kota value."""
    def latest(name):
        ys = ind[name]["years"]
        return max(int(y) for y, v in ys.items() if any(x is not None for c, x in v.items() if len(c) == 4))

    return {"gdp": pdrb["years"][-1], "population": latest("population"), "unemployment": latest("tpt"),
            "jobs": latest("workers_by_field")}
