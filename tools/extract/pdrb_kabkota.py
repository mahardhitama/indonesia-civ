"""Extract PDRB by business field per kab/kota from the BPS "Tinjauan Regional Berdasarkan PDRB
Kabupaten/Kota 2021–2025" books 1–5 (one table per kab/kota and price base: A..R,S,T,U + total,
miliar rupiah).

    uv run --group extract python tools/extract/pdrb_kabkota.py <year> <adhb|adhk> <pdf> [<pdf> ...]

Writes data/manual/pdrb/pdrb_<base>_<year>.csv (columns: code, A..RSTU, total) in rupiah MILLIONS
(the books publish billions with 2 decimals; x1000 is exact). Rows are keyed by BPS code via a
bps_regions name match. Empty cell = no data: a "–" in the book (it marks years a kab/kota is
tabled under another province, e.g. the Papua splits) or an unreadable cell. Unreadable cells are
reported here; fix them by hand and list them in the sidecar's `corrections`.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

import pdfplumber

ROOT = Path(__file__).resolve().parents[2]
COLS = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "MN", "O", "P", "Q", "RSTU"]
LETTER = {**{c: c for c in COLS if len(c) == 1}, "M,N": "MN", "R,S,T,U": "RSTU"}
ROW = re.compile(rf"^({'|'.join(re.escape(k) for k in sorted(LETTER, key=len, reverse=True))}) (.*)$")
TOTAL = "Produk Domestik Regional Bruto/Gross Regional Domestic Product "
# A cell: digits with '.' thousands and ',dd' decimals (kerning may insert spaces: "1 .145,74"), or a dash.
CELL = re.compile(r"\d[\d .]*?,\d\d(?!\d)|(?<!\S)(?:[–-]|~0|N/A)(?!\S)")
TITLE = re.compile(r"^Tabel \d+\.\d+ Produk Domestik Regional Bruto (Kab\.|Kabupaten|Kota) (.+?)\s*$")
YEARS = re.compile(r"^Lapangan Usaha/Industry((?:\s+\d{4}\**){5})\s*$")
DASH = None  # "–": no data for that year in this table
NA = ""  # "N/A" in the book: not available (written as empty, reported)
# Book spelling -> BPS code, for names that differ from bps_regions.
ALIASES = {
    ("kota", "padangsidempuan"): "1277",
    ("kab", "okuselatan"): "1608",
    ("kab", "okutimur"): "1609",
    ("kab", "kepseribu"): "3101",
    ("kab", "mahakamhulu"): "6411",
    ("kab", "kepsiautagulandangbiaro"): "7108",
    ("kab", "pangkajenekepulauan"): "7309",
    ("kab", "kepulauantanimbar"): "8101",  # renamed from Maluku Tenggara Barat (2019)
}


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def regions_index():
    regs = json.loads((ROOT / "data/interim/bps_regions.json").read_text())["data"]["regencies"]
    idx = {}
    for r in regs:
        kota = int(r["code"][2:]) >= 71
        name = r["name"][5:] if kota and r["name"].startswith("Kota ") else r["name"]
        idx[("kota" if kota else "kab", norm(name))] = r["code"]
    return idx | ALIASES


def cells(text: str) -> list:
    """Row text after the label -> list of millions strings (None for a dash)."""
    out = []
    for tok in CELL.findall(text):
        if tok in ("–", "-"):
            out.append(DASH)
        elif tok == "N/A":
            out.append(NA)
        elif tok == "~0":
            out.append("0")  # published "~0": below 0,005 billion
        else:
            v = Decimal(tok.replace(" ", "").replace(".", "").replace(",", ".")) * 1000
            out.append(format(v.normalize(), "f"))
    return out


def is_watermark(o) -> bool:
    return o["object_type"] == "char" and abs(o["matrix"][1]) > 0.01  # rotated "http://www.bps.go.id"


def tables(pdf_path):
    """Yield {"kind", "name", "base", "years", "cells": {col: [5 cells] | None}} per table."""
    with pdfplumber.open(pdf_path) as pdf:
        cur = None
        for page in pdf.pages:
            text = page.filter(lambda o: not is_watermark(o)).extract_text() or ""
            for line in text.splitlines():
                line = line.strip()
                if m := TITLE.match(line):
                    cur = {"kind": "kota" if m[1] == "Kota" else "kab", "name": m[2], "base": None, "years": None, "cells": {}}
                elif cur is None:
                    continue
                elif cur["base"] is None and "Harga Berlaku" in line:
                    cur["base"] = "adhb"
                elif cur["base"] is None and "Harga Konstan" in line:
                    cur["base"] = "adhk"
                elif m := YEARS.match(line):
                    cur["years"] = [int(y.strip("*")) for y in m[1].split()]
                elif line.startswith(TOTAL):
                    c = cells(line[len(TOTAL):])
                    cur["cells"]["total"] = c if len(c) == 5 else None
                    yield cur
                    cur = None
                elif (m := ROW.match(line)) and LETTER[m[1]] not in cur["cells"]:
                    c = cells(m[2])
                    cur["cells"][LETTER[m[1]]] = c if len(c) == 5 else None


def main(argv):
    year, base, pdfs = int(argv[0]), argv[1], argv[2:]
    if base not in ("adhb", "adhk") or not pdfs:
        sys.exit(__doc__)
    idx = regions_index()
    rows, problems = {}, []
    for pdf in pdfs:
        for t in tables(pdf):
            code = idx.get((t["kind"], norm(t["name"])))
            if code is None:
                problems.append(f"{Path(pdf).name}: no bps_regions match for {t['kind']} {t['name']!r}")
                continue
            if t["base"] != base:
                continue
            if not t["years"] or year not in t["years"]:
                problems.append(f"{code} {t['name']}: year {year} not in table header {t['years']}")
                continue
            i = t["years"].index(year)
            row = rows.setdefault(code, {})
            # A kab/kota can be tabled twice (old and new province after a split, years the other one
            # leaves as "–"): merge, a value never replaced by a dash, two different values an error.
            for c in COLS + ["total"]:
                if t["cells"].get(c) is None:
                    problems.append(f"{code} {t['name']}: {c} unreadable or missing")
                    continue
                v = t["cells"][c][i]
                if v == NA:
                    problems.append(f"{code} {t['name']}: {c} is N/A in the book")
                if v not in (DASH, NA):
                    if row.get(c) not in (None, v):
                        problems.append(f"{code} {t['name']}: {c} conflicting values {row[c]} / {v}")
                    row[c] = v
    missing = sorted(set(idx.values()) - set(rows))
    out = ROOT / "data/manual/pdrb" / f"pdrb_{base}_{year}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["code"] + COLS + ["total"])
        for code in sorted(rows):
            w.writerow([code] + [rows[code].get(c, "") for c in COLS + ["total"]])
    empty = [(code, c) for code, r in sorted(rows.items()) for c in COLS + ["total"] if c not in r]
    print(f"{out.relative_to(ROOT)}: {len(rows)} rows; missing {len(missing)} {missing}; empty cells {len(empty)} {empty}")
    for p in problems:
        print("  !", p)


if __name__ == "__main__":
    main(sys.argv[1:])
