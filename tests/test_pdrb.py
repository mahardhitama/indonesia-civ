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
                self.assertTrue(all(r["total"] is not None for r in rows.values()), f"{base} {year}")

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


if __name__ == "__main__":
    unittest.main()
