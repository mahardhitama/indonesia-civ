"""PDRB by business field per kab/kota (committed CSVs extracted from the BPS Tinjauan Regional books)."""

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.sources import pdrb
from pipeline.sources.pdrb import COLS, Pdrb

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "bps_regions.json").read_text())["data"]


def process(manual_dir=None):
    src = Pdrb()
    with mock.patch.object(pdrb, "load_interim", lambda name: FIXTURE):
        if manual_dir is None:
            return src.process()
        with mock.patch.object(Pdrb, "manual_dir", manual_dir):
            return src.process()


class PdrbTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = process()

    def test_sectors_sum_to_total(self):
        # null = "–" in the book (no activity recorded, or tabled under another province): left out of the sum.
        self.assertEqual(len(self.out["years"]), 2)
        # Cells the book prints as "N/A" (listed in the sidecar) only bound the sum from above.
        bad = []
        for base in ("adhb", "adhk"):
            for year in self.out["years"]:
                na = {r["code"] for r in Pdrb().meta(f"pdrb_{base}_{year}.csv")["not_available"]}
                for code, row in self.out[base][str(year)].items():
                    if code == "00":
                        continue  # national PDB includes product taxes less subsidies: categories are ~96 % of it
                    s = sum(row[c] for c in COLS if row[c] is not None)
                    if code in na and s <= row["total"]:
                        continue
                    if abs(s - row["total"]) / row["total"] > 0.005:
                        bad.append(f"{base} {year} {code}: sum {s:.4g} vs total {row['total']:.4g}")
        self.assertEqual(bad, [])

    def test_all_514_present(self):
        codes = sorted(r["code"] for r in FIXTURE["regencies"])
        for base in ("adhb", "adhk"):
            for year in self.out["years"]:
                rows = self.out[base][str(year)]
                self.assertEqual(sorted(c for c in rows if len(c) == 4), codes, f"{base} {year}")
                self.assertTrue(all(r["total"] is not None for c, r in rows.items() if len(c) == 4), f"{base} {year}")

    def test_units_rupiah(self):
        total = self.out["adhb"]["2024"]["3578"]["total"]  # Kota Surabaya
        self.assertTrue(5e14 < total < 9e14, total)

    def test_empty_cell_is_null(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for f in Pdrb.files:
                with open(Pdrb().manual_dir / f, newline="", encoding="utf-8") as src:
                    rows = list(csv.reader(src))
                (d / f).write_text("\n".join(",".join(r) for r in rows) + "\n", encoding="utf-8")
                (d / f"{f}.meta.json").write_bytes((Pdrb().manual_dir / f"{f}.meta.json").read_bytes())
            f = d / "pdrb_adhb_2024.csv"
            lines = f.read_text().splitlines()
            i = next(i for i, l in enumerate(lines) if l.startswith("3578,"))
            cells = lines[i].split(",")
            cells[1] = ""  # A
            lines[i] = ",".join(cells)
            f.write_text("\n".join(lines) + "\n")
            out = process(d)
        self.assertIsNone(out["adhb"]["2024"]["3578"]["A"])
        self.assertIsNotNone(out["adhb"]["2024"]["3578"]["total"])

    def test_provinces_from_api(self):
        provs = sorted(p["code"] for p in FIXTURE["provinces"])
        for base in ("adhb", "adhk"):
            for year in self.out["years"]:
                rows = self.out[base][str(year)]
                self.assertEqual(sorted(c for c in rows if len(c) == 2 and c != "00"), provs, f"{base} {year}")
                self.assertIsNotNone(rows["35"]["total"], f"{base} {year}")
                # National = BPS's own PDB (var 65), never a sum of provinces.
                nat = rows["00"]["total"]
                self.assertTrue(1.2e16 < nat < 2.6e16, f"{base} {year} {nat}")
                self.assertNotEqual(nat, sum(r["total"] for c, r in rows.items() if len(c) == 2 and c != "00"))
        jatim = self.out["adhb"]["2024"]["35"]["total"]
        self.assertTrue(2.9e15 < jatim < 3.4e15, jatim)
        kab = sum(r["total"] for c, r in self.out["adhb"]["2024"].items() if c[:2] == "35" and len(c) == 4)
        print(f"\n    Jawa Timur ADHB 2024: province {jatim:.6e}, sum of kab/kota {kab:.6e}, gap {(kab - jatim) / jatim:+.4%}")

    def test_provinces_offline_from_committed_interim(self):
        committed = {"data": self.out}
        with tempfile.TemporaryDirectory() as d, mock.patch.object(Pdrb, "raw_dir", Path(d)), \
                mock.patch.object(pdrb, "load_interim_payload", lambda name: committed):
            out = process()
        self.assertEqual(out["adhb"]["2024"]["35"], self.out["adhb"]["2024"]["35"])

    def test_parse_national_table(self):
        cats = [(11000 + 1000 * i, f"<b>{l}. Sektor</b>") for i, l in enumerate(["A", "B", "C", "D", "E", "F", "G", "H", "I",
                "J", "K", "L", "M,N", "O", "P", "Q", "R,S,T,U"])]
        vervar = [{"val": v, "label": l} for v, l in cats + [(11010, "1. Sub"), (99001, "<b>A. NILAI TAMBAH BRUTO</b>"),
                                                             (99003, "<b>C.  PRODUK DOMESTIK BRUTO</b>")]]
        body = {"var": [{"val": 65, "label": "[Seri 2010] PDB Menurut Lapangan Usaha Seri 2010"}], "vervar": vervar,
                "turvar": [{"val": 237, "label": "Harga Konstan 2010"}, {"val": 238, "label": "Harga Berlaku"}],
                "tahun": [{"val": 125, "label": "2025"}], "turtahun": [{"val": 31, "label": "Triwulan I"}, {"val": 35, "label": "Tahunan"}],
                "datacontent": {"110006523812535": 3.5, "110006523812531": 1.0, "990036523812535": 24.0,
                                "990016523812535": 23.0, "990036523712535": 13.5}}
        rows = pdrb.parse_national_table(body)
        self.assertEqual(rows["adhb"]["A"], 3_500_000_000)  # Tahunan, not Triwulan I
        self.assertEqual(rows["adhb"]["total"], 24_000_000_000)  # PDB row, not NTB
        self.assertEqual(rows["adhk"]["total"], 13_500_000_000)
        self.assertIsNone(rows["adhb"]["B"])

    def test_parse_province_table(self):
        body = {"var": [{"val": 2268, "label": "PDRB ... Menurut Lapangan Usaha di Provinsi", "unit": "Milyar Rupiah"}],
                "vervar": [{"val": 35, "label": "Jawa Timur"}], "tahun": [{"val": 124, "label": "2024"}],
                "turvar": [{"val": 2005, "label": "A Pertanian"}, {"val": 2022, "label": "Produk Domestik Regional Bruto"}],
                "turtahun": [{"val": 35, "label": "Tahunan"}],
                "datacontent": {"352268200512435": 1.5, "352268202212435": "-"}}  # vervar var turvar tahun turtahun
        rows = pdrb.parse_province_table(body, 2268)
        self.assertEqual(rows["35"]["A"], 1_500_000_000)
        self.assertIsNone(rows["35"]["total"])
        self.assertIsNone(rows["35"]["B"])


if __name__ == "__main__":
    unittest.main()
