"""Extract kab/kota education tables from BPS provincial publications (PDF) into
data/manual/education/{aps_16_18,melek_huruf,internet}.csv.

    uv run --group extract python tools/extract/bps_publications.py

Inputs (downloaded with the BPS WebAPI `list/model/publication`, kept untracked):
    data/raw/bps_pubs/kesra_<dom>.pdf  Statistik Kesejahteraan Rakyat Provinsi <X> 2025 (Susenas Maret 2025)
    data/raw/bps_pubs/pend_<dom>.pdf   Statistik Pendidikan Provinsi <X> (latest edition)
each with a `<file>.json` (title, pub_id, rl_date) written at download time.

Per indicator, a province takes its publication table (INTERNET / PUB) when that yields kab/kota rows;
provinces with none fall back to the WebAPI tables of tools/extract/bps_province_tables.py. Output:
code, year, value (percent as printed), source. Empty value = no data (never filled).

PDF text carries a vertical watermark (the provincial site URL: lowercase letters, '.', '/', ':')
interleaved into rows; it is stripped from value cells before parsing ("98,4o0" -> 98,40). Every value
must lie in 0..100 and every row must map to exactly one bps_regions code of the province.
"""

from __future__ import annotations

import csv
import difflib
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/extract"))
sys.path.insert(0, str(ROOT))

import bps_province_tables as api  # noqa: E402

PUBS = ROOT / "data/raw/bps_pubs"
OUT = ROOT / "data/manual/education"
NUM = re.compile(r"(?<![\d,])(\d{1,3}(?:,\d+)?)(?![\d,])")
NULL = re.compile(r"(?<!\S)(?:NA|–|-|…|\.\.\.)(?!\S)")

# Internet: the Statistik Kesejahteraan Rakyat 2025 template (Susenas Maret 2025), same table in every
# province: "Persentase Penduduk Berumur 5 Tahun ke Atas yang Pernah Menggunakan Internet (Termasuk
# Facebook, ...) dalam 3 Bulan Terakhir Menurut Kabupaten/Kota dan Jenis Kelamin", column L+P (last).
INTERNET = ("kesra", r"Pernah Menggunakan Internet \(Termasuk Facebook.*Jenis Kelamin", -1, None)
# APS 16-18 and AMH 15+: Statistik Pendidikan Provinsi editions differ in layout, so each table is named
# here: (pub tag, title regex at the table's first line, column index, section-heading regex or None).
# "SE" tables are the sampling-error appendix: column 0 is the published estimate.
PUB = {
    "aps_16_18": {
        "11": ("pend", r"^Tabel 3 Angka Partisipasi Sekolah Menurut Kabupaten/Kota", 2, None),
        "15": ("pend", r"^Lampiran 8 Angka Partisipasi Sekolah \(APS\) 16.18 Tahun", 2, None),
        "32": ("pend", r"^Tabel 3\.13 Angka Partisipasi Sekolah \(APS\) Menurut Kabupaten/Kota", 2, None),
        "35": ("pend", r"^Lampiran 7 Angka Partisipasi Sekolah \(APS\) Menurut Kabupaten/Kota", 2, None),
        "52": ("pend", r"^APS 16-18 Tahun Selang Kepercayaan", 0, None),  # SE table
        "53": ("pend", r"^Tabel 5\.22 APS 16.18 Tahun Menurut Kabupaten/Kota", -1, None),  # 2021-2025: 2025
        "73": ("pend", r"^Lanjutan Tabel 6 APS 16.18", 2, None),
        "62": ("pend", r"^Lampiran 19 APS Menurut Kabupaten/Kota", 2, r"^Laki-[Ll]aki ?\+ ?Perempuan|^Jumlah|^Total"),
    },
    "melek_huruf": {
        "35": ("pend", r"^Lampiran 19 Angka Melek Huruf \(AMH\) Menurut Kabupaten/Kota", 2, None),
        "36": ("pend", r"^Tabel 5\.2 Angka Melek Huruf", 2, None),
        "52": ("pend", r"^AMH Selang Kepercayaan", 0, None),  # SE table, AMH 15+
        "81": ("pend", r"^Tabel 4\.6 Angka Melek Aksara Penduduk umur 15 Tahun ke Atas Menurut", 2, None),
        "62": ("pend", r"^Lampiran 30 Angka Melek Huruf \(AHM\) Menurut Kabupaten/Kota", 4, r"^Laki-[Ll]aki ?\+ ?Perempuan|^Jumlah|^Total"),
    },
}
# Cells the text layer garbles beyond the watermark rule, checked against the rendered page:
# (indicator, code) -> (value as printed, note). Listed in the sidecar `corrections`.
FIX = {
    ("aps_16_18", "7315"): (Decimal("75.45"), "Pinrang: text layer has a hidden extra glyph ('75,456'); page shows 75,45"),
    ("aps_16_18", "5318"): (Decimal("80.27"), "Nagekeo: watermark splits the 2021 cell ('h7 t 2,47'); 2025 column read as printed"),
    ("aps_16_18", "6209"): (Decimal("77.10"), "Katingan: watermark splits the 7-12 cell ('9 k 9,70'); 16-18 cell 77,10 checked on the rendered page"),
    ("melek_huruf", "3674"): (Decimal("99.47"), "Kota Tangerang Selatan: name wraps onto a second line ('Kota Tangerang' / 'Selatan'); 15+ cell 99,47"),
}

# Tables whose text layer is unusable (letter-spaced glyphs), transcribed from the rendered page and
# checked against the de-spaced digits: (indicator, province) -> (pdf tag, page label, {code: value}).
MANUAL = {
    ("internet", "18"): ("kesra", "Tabel 7.4 (page 116)", {
        "1801": "84.28", "1802": "75.40", "1803": "84.04", "1804": "75.01", "1805": "77.44",
        "1806": "68.94", "1807": "78.34", "1808": "81.20", "1809": "81.07", "1810": "80.95",
        "1811": "82.65", "1812": "77.14", "1813": "67.65", "1871": "86.98", "1872": "87.51"}),
}


def text_of(pdf: Path) -> str:
    txt = pdf.with_suffix(".txt")
    if not txt.exists():
        import pdfplumber

        with pdfplumber.open(pdf) as p:
            txt.write_text("\n".join((pg.extract_text() or "") for pg in p.pages))
    return txt.read_text()


def values(rest: str) -> list[Decimal | None]:
    """Value cells of one row, watermark removed. ',' is the decimal mark; '.' only when no ',' is used."""
    if "," in rest:
        rest = re.sub(r"[a-z./:]", "", rest.replace("NA", "\0")).replace("\0", "NA")
    else:
        rest = re.sub(r"[a-z/:]", "", rest.replace("NA", "\0")).replace("\0", "NA").replace(".", ",")
    out = []
    for m in re.finditer(rf"{NUM.pattern}|{NULL.pattern}", rest):
        out.append(Decimal(m.group(1).replace(",", ".")) if m.group(1) else None)
    return out


class Names:
    def __init__(self, prov: str):
        regs = json.loads((ROOT / "data/interim/bps_regions.json").read_text())["data"]
        self.prov_name = api.norm(next(p["name"] for p in regs["provinces"] if p["code"] == prov))
        self.prov = prov
        self.by = {}  # (kind, norm name) -> code
        for r in regs["regencies"]:
            if r["province"] != prov:
                continue
            kota = int(r["code"][2:]) >= 71
            name = r["name"][5:] if kota and r["name"].startswith("Kota ") else r["name"]
            self.by[("kota" if kota else "kab", api.norm(name))] = r["code"]
        for (k, n), c in api.ALIASES.items():
            if c[:2] == prov:
                self.by[(k, n.replace(" ", ""))] = c
        self.codes = set(self.by.values())

    def match(self, label: str) -> list[str] | None:
        """Candidate codes (kab before kota for an unprefixed name), None for a province/total row,
        [] when the label is not a kab/kota of this province."""
        lab = label.strip()
        m = re.match(r"^(\d{1,4})\.?\s+(.*)$", lab)
        code_hint = None
        if m:  # "71 Kediri", "01. Pacitan", "2101. KARIMUN"
            n = m.group(1)
            code_hint, lab = (n if len(n) == 4 else f"{self.prov}{int(n):02d}"), m.group(2)
        n = api.norm(lab)
        if n in (self.prov_name, "provinsi" + self.prov_name, "indonesia") or n.startswith(("jumlah", "total")):
            return None
        km = re.match(r"^(kabupaten|kab\.?|kota\.?)\s+(.*)$", lab, flags=re.I)
        kinds = (["kota"] if km.group(1).lower().startswith("kota") else ["kab"]) if km else ["kab", "kota"]
        name = api.norm(km.group(2)) if km else n
        if not any((k, name) in self.by for k in kinds):  # watermark letters inside a name
            close = difflib.get_close_matches(name, [n2 for (k, n2) in self.by if k in kinds], n=1, cutoff=0.88)
            name = close[0] if close else name
        hits = [self.by[(k, name)] for k in kinds if (k, name) in self.by]
        if code_hint in hits:  # rows numbered by code ("71 Kediri"): the number decides kab vs kota
            return [code_hint]
        return hits  # unnumbered, or numbered 1..n (row number is not a code)


def table(text: str, title_rx: str, names: Names, section: str | None) -> dict[str, list]:
    """Rows {code: values} of the best-matching occurrence of the table (TOC entries yield no rows)."""
    best = {}
    lines = text.splitlines()
    for i in range(len(lines)):
        head = " ".join(lines[i : i + 3]).strip()
        if not re.search(title_rx, head) or ("Sampling Error" in head and "Sampling" not in title_rx):
            continue
        rows, on = {}, section is None
        body = lines[i + 1 : i + 400]
        for j, ln in enumerate(body):
            if not on:
                on = bool(re.match(section, ln.strip()))
                continue
            pre = re.match(r"^\s*\d{1,4}\.?\s+(?=[A-Za-z])", ln)  # row number "01." / "71" / "2101."
            pre = pre.end() if pre else 0
            m = re.compile(rf"{NUM.pattern}|{NULL.pattern}").search(ln, pre)
            d = re.compile(r"(?<![\w,])\d").search(ln, pre)  # a value with watermark inside ("84,k40")
            if d and (not m or d.start() < m.start()):
                m = d
            if not m and re.search(r"[A-Za-z]{3}", ln) and names.match(re.sub(r"[/:]", "", ln)):
                m = re.search(r"$", ln)  # name alone on its line, values on the next ("Kabupaten Boalemo")
            if not m or not re.search(r"[A-Za-z]{3}", ln[: m.start()].replace(" ", "")):  # "B A T A M"
                continue
            cands = names.match(re.sub(r"[/:]", "", ln[: m.start()]))
            if cands is None:  # province row closes the table
                if rows:
                    break
                continue
            if not cands:
                continue
            free = [c for c in cands if c not in rows]
            if not free:
                break
            cells = ln[m.start() :]
            for nxt in body[j + 1 : j + 6]:  # a row the watermark split over lines: "05. TAKALAR 74,85 66,31" / "i 70,41"
                if re.search(r"[A-Za-z]{3}", nxt) or not re.fullmatch(r"[\d,a-z./: –-]*", nxt.strip()):
                    break
                cells += " " + nxt
            rows[free[0]] = values(cells)
            if not rows[free[0]]:
                del rows[free[0]]
        if rows:  # every row must have the table's column count; a short/long row is garbled -> dropped, reported
            width = max(set(map(len, rows.values())), key=list(map(len, rows.values())).count)
            for c in [c for c, v in rows.items() if len(v) != width]:
                print(f"WARN {title_rx[:40]!r} {c}: {len(rows[c])} cells, table has {width}: dropped")
                del rows[c]
        if len(rows) > len(best):
            best = rows
    return best


def main():
    regs = json.loads((ROOT / "data/interim/bps_regions.json").read_text())["data"]
    provs = sorted({r["province"] for r in regs["regencies"]})
    all_codes = sorted(r["code"] for r in regs["regencies"])
    codes_api, idx_api = api.regions()
    for key in ("aps_16_18", "melek_huruf", "internet"):
        rows, src = {}, {}
        for prov in provs:
            names = Names(prov)
            spec = INTERNET if key == "internet" else PUB[key].get(prov)
            pdf = PUBS / f"{spec[0]}_{prov}00.pdf" if spec else None
            note = "-"
            if pdf and pdf.exists():
                tag, rx, col, section = spec
                meta = json.loads(pdf.with_suffix(".pdf.json").read_text())
                year = int(re.findall(r"20\d\d", meta["title"])[-1])
                got = {}
                found = table(text_of(pdf), rx, names, section)
                if (key, prov) in MANUAL:
                    found = {c: [Decimal(v)] for c, v in MANUAL[(key, prov)][2].items()}
                found.update({c: [] for (k, c) in FIX if k == key and c[:2] == prov and c not in found})
                for code, row in found.items():
                    v = row[col] if -len(row) <= col < len(row) else None
                    if (key, code) in FIX:
                        v = FIX[(key, code)][0]
                    if v is not None:
                        assert 0 <= v <= 100, (key, prov, code, row)
                        if v.as_tuple().exponent < -2:  # more than 2 decimals: garbled cell, add to FIX
                            print(f"WARN {key} {code} {v} {row}")
                        got[code] = v
                for c, v in got.items():
                    rows[c], src[c] = (year, v), f"{meta['title']} (BPS publication {meta['pub_id']})"
                note = f"{meta['title']}: {len(got)}/{len(names.codes)}"
            if not any(c[:2] == prov for c in rows):  # no publication table: WebAPI table, if any
                for dom, var, year, tv, tr in api.SPEC[key]:
                    if dom[:2] == prov:
                        got = api.extract(dom, var, year, tv, tr, codes_api, idx_api)
                        for c, v in got.items():
                            rows[c], src[c] = (year, v), f"BPS WebAPI domain {dom} var {var}"
                        note = f"WebAPI {dom}/{var} {year}: {len(got)}/{len(names.codes)}"
            print(f"{key:12} {prov} {note}")
        with open(OUT / f"{key}.csv", "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["code", "year", "value", "source"])
            for c in all_codes:
                y, v = rows.get(c, ("", ""))
                w.writerow([c, y, v, src.get(c, "")])
        print(f"{key:12} total {len(rows)}/{len(all_codes)}")


if __name__ == "__main__":
    main()
