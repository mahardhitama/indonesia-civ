"""Build data/manual/education/{aps_16_18,melek_huruf,internet}.csv from BPS provincial WebAPI
tables (domain <prov>00). BPS publishes no national kab/kota series for these three indicators
(domain 0000 has only province rows, or the pre-2014 AMH series), so each province's own table is
used where one exists; provinces without a usable table stay empty (null, never filled).

    uv run python tools/extract/bps_province_tables.py

Tables are read from data/raw/bps_extra/d<dom>_var<var>_<year>.json and fetched with the
BPS_API_KEY from .env when missing. Output columns: code, year, value (percent, as published).
"melek_huruf" rows marked `complement` come from an "Angka Buta Huruf" table: value = 100 - ABH.
"""

from __future__ import annotations

import csv
import json
import re
import sys
import time
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pipeline.core.bps import parse_value  # noqa: E402

RAW = ROOT / "data/raw/bps_extra"
OUT = ROOT / "data/manual/education"

# (domain, var, year, turvar label or None for 'Tidak ada', transform)
SPEC = {
    "aps_16_18": [
        ("1300", 117, 2025, "16-18", None),
        ("1400", 406, 2025, "16-18", None),
        ("1500", 504, 2025, "16-18", None),
        ("1900", 580, 2025, None, None),
        ("2100", 495, 2023, "16-18", None),
        ("3100", 1272, 2024, "16-18 tahun", None),
        ("3300", 3612, 2025, "16-18", None),
        ("3400", 763, 2025, None, None),
        ("3600", 80, 2023, "16-18", None),
        ("5100", 438, 2025, "16-18 Tahun", None),
        ("6300", 90, 2025, "Laki-laki+Perempuan", None),
        ("6400", 920, 2025, "Jumlah", None),
        ("7100", 1874, 2024, "16-18", None),
        ("7300", 1886, 2022, "16-18", None),
        ("7400", 1104, 2024, "SMA (16–18)", None),
    ],
    "melek_huruf": [  # population aged 15+, Latin/Arabic/other script (Susenas)
        ("1100", 71, 2024, None, None),
        ("1300", 768, 2023, None, None),
        ("1500", 555, 2025, None, None),
        ("1600", 799, 2025, "Laki-Laki + Perempuan", "complement"),
        ("1800", 686, 2024, None, None),
        ("1900", 577, 2025, None, None),
        ("3100", 1065, 2022, None, "complement"),
        ("3200", 956, 2025, None, None),
        ("3300", 3656, 2025, "15 Tahun ke Atas Laki-laki + Perempuan", None),
        ("3400", 381, 2025, None, None),
        ("3600", 640, 2023, "15+", None),
        ("5100", 71, 2025, "Laki-Laki + Perempuan", None),
        ("6400", 1039, 2025, None, None),
        ("7300", 1858, 2025, "Laki-Laki+Perempuan", None),
        ("7400", 416, 2023, None, None),
    ],
    "internet": [  # population aged 5+ who accessed the internet in the last 3 months
        ("1300", 320, 2025, "Pernah Mengakses Internet", None),
        ("1600", 924, 2024, "Laki-Laki + Perempuan", None),
        ("3100", 1124, 2023, "Laki-laki + Perempuan", None),
        ("3300", 3630, 2025, "Jumlah", None),
        ("3400", 565, 2025, "Laki-laki + Perempuan", None),
        ("3600", 467, 2023, None, None),
        ("7100", 1507, 2024, None, None),
        ("7400", 750, 2024, None, None),
        ("7600", 588, 2023, None, None),
    ],
}
# Table spelling -> BPS code where bps_regions spells it differently.
ALIASES = {
    ("kota", "pangkalpinang"): "1971",
    ("kab", "tobasamosir"): "1206",
    ("kab", "toba"): "1206",
    ("kab", "kepulauanseribu"): "3101",
    ("kab", "kepseribu"): "3101",
    ("kab", "pangkajenekepulauan"): "7309",
    ("kab", "pangkep"): "7309",
    ("kab", "pasaman barat"): "1312",
    ("kab", "mahakamhulu"): "6411",
    ("kab", "kotabaru"): "6302",
    ("kab", "kepulauanmeranti"): "1410",
    ("kab", "sidrap"): "7314",
    ("kab", "kepulauantanimbar"): "8101",
    ("kab", "pasangkayu"): "7605",
    ("kab", "kepselayar"): "7301",  # renamed from Mamuju Utara (2017)  # renamed from Maluku Tenggara Barat (2019)
}


PROVS: dict[str, str] = {}


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def regions():
    data = json.loads((ROOT / "data/interim/bps_regions.json").read_text())["data"]
    regs = data["regencies"]
    codes = {r["code"] for r in regs}
    PROVS.update({p["code"]: norm(p["name"]) for p in data["provinces"]})
    idx = {}
    for r in regs:
        kota = int(r["code"][2:]) >= 71
        name = r["name"][5:] if kota and r["name"].startswith("Kota ") else r["name"]
        idx[("kota" if kota else "kab", norm(name))] = r["code"]
    return codes, idx | ALIASES


def load(dom: str, var: int, year: int) -> dict:
    f = RAW / f"d{dom}_var{var}_{year}.json"
    latest = RAW / f"d{dom}_var{var}_latest.json"
    if not f.exists() and latest.exists() and json.loads(latest.read_text()).get("_year") == str(year):
        f = latest
    if not f.exists():
        from pipeline.core import env
        from pipeline.core.bps import BpsClient

        c = BpsClient(env.get("BPS_API_KEY"), sleep=lambda s: time.sleep(min(s, 1)))
        th = [t for t in c.get(f"list/model/th/lang/ind/domain/{dom}/var/{var}")["data"][1] if t["th"] == str(year)]
        d = c.get(f"list/model/data/lang/ind/domain/{dom}/var/{var}/th/{th[0]['th_id']}")
        RAW.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(d, ensure_ascii=False))
    return json.loads(f.read_text())


def match(label: str, val, prov: str, codes: set, idx: dict) -> str | None:
    """vervar -> 4-digit BPS code; None for province/total rows."""
    s = str(val)
    if len(s) >= 4 and s[:2] == prov and s[:4] in codes:
        return s[:4]
    lab = re.sub(r"^\d{4}\s+", "", re.sub(r"<[^>]+>", "", label).strip())
    lab = re.sub(r"\s+(provinsi|propinsi|prov\.)\s.*$", "", lab, flags=re.I)
    low = lab.lower()
    if low.startswith(("provinsi", "propinsi", "prov.")) or "jumlah" in low or "total" in low or norm(lab) in (PROVS[prov], "indonesia"):
        return None
    m = re.match(r"^(kabupaten|kab\.?|kota)\s+(.*)$", lab, flags=re.I)
    if m:
        kinds = ["kota" if m.group(1).lower() == "kota" else "kab"]
        name = m.group(2)
    else:
        kinds, name = ["kab", "kota"], lab
    hits = {idx[(k, norm(name))] for k in kinds if (k, norm(name)) in idx}
    hits = {c for c in hits if c[:2] == prov}
    if len(hits) == 1:
        return hits.pop()
    if not hits and norm(name) in {norm(x) for x in ("Indonesia",)} | {""}:
        return None
    raise ValueError(f"{prov}: cannot match {label!r} ({sorted(hits)})")


def extract(dom, var, year, turvar, transform, codes, idx):
    d = load(dom, var, year)
    prov = dom[:2]
    tvs = d["turvar"]
    if turvar is None:
        assert len(tvs) == 1, (dom, var, tvs)
        tv = tvs[0]
    else:
        tv = next(t for t in tvs if t["label"].strip() == turvar)
    th = next(t for t in d["tahun"] if t["label"] == str(year))
    tt = d["turtahun"][0]["val"]
    out = {}
    for v in d["vervar"]:
        code = match(v["label"], v["val"], prov, codes, idx)
        if code is None:
            continue
        x = (d.get("datacontent") or {}).get(f"{v['val']}{var}{tv['val']}{th['val']}{tt}")
        x = parse_value(x) if isinstance(x, str) else x
        if x is None:
            continue
        x = Decimal(str(x))
        if transform == "complement":
            x = Decimal(100) - x
        assert 0 <= x <= 100, (dom, var, v["label"], x)
        assert code not in out, (dom, var, code)
        out[code] = x
    return out


def main():
    codes, idx = regions()
    OUT.mkdir(parents=True, exist_ok=True)
    for key, spec in SPEC.items():
        rows = {}
        for dom, var, year, turvar, transform in spec:
            got = extract(dom, var, year, turvar, transform, codes, idx)
            n = sum(1 for c in codes if c[:2] == dom[:2])
            print(f"{key:12} {dom} var {var:<5} {year}: {len(got)}/{n}")
            for c, x in got.items():
                rows[c] = (year, x)
        with open(OUT / f"{key}.csv", "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["code", "year", "value"])
            for c in sorted(codes):
                y, x = rows.get(c, ("", ""))
                w.writerow([c, y, x])
        print(f"{key:12} total {len(rows)}/{len(codes)}")


if __name__ == "__main__":
    main()
