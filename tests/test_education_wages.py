"""Education indicators and minimum wages per kab/kota (committed CSVs in data/manual/education, data/manual/wages)."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.sources import education, wages
from pipeline.sources.education import Education
from pipeline.sources.wages import Wages

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "bps_regions.json").read_text())["data"]
CODES = {r["code"] for r in FIXTURE["regencies"]}


def run(cls, module, manual_dir=None):
    src = cls()
    with mock.patch.object(module, "load_interim", lambda name: FIXTURE):
        if manual_dir is None:
            return src.process()
        with mock.patch.object(cls, "manual_dir", manual_dir):
            return src.process()


def copy_manual(cls, d):
    for f in cls.files:
        shutil.copy(cls().manual_dir / f, d / f)
        shutil.copy(cls().manual_dir / f"{f}.meta.json", d / f"{f}.meta.json")


class EducationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run(Education, education)

    def test_keys(self):
        self.assertEqual(sorted(self.out["indicators"]), ["aps_16_18", "internet", "melek_huruf"])

    def test_percent_to_fraction(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            copy_manual(Education, d)
            f = d / "aps_16_18.csv"
            lines = [l for l in f.read_text().splitlines() if not l.startswith("3578,")]
            lines.append("3578,2024,95.1")
            f.write_text("\n".join(lines) + "\n")
            out = run(Education, education, d)
        self.assertAlmostEqual(out["indicators"]["aps_16_18"]["values"]["3578"], 0.951)

    def test_empty_is_null(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            copy_manual(Education, d)
            f = d / "internet.csv"
            lines = [l for l in f.read_text().splitlines() if not l.startswith("3578,")]
            lines.append("3578,,")
            f.write_text("\n".join(lines) + "\n")
            out = run(Education, education, d)
        self.assertIsNone(out["indicators"]["internet"]["values"]["3578"])

    def test_ranges(self):
        # RLS/HLS come from bps_api (Task 6); everything here is a fraction.
        for key, ind in self.out["indicators"].items():
            self.assertEqual(ind["unit"], "fraction", key)
            self.assertIsInstance(ind["year"], int, key)
            for code, v in ind["values"].items():
                self.assertTrue(v is None or 0 <= v <= 1, f"{key} {code} {v}")

    def test_all_kabkota_keys(self):
        for key, ind in self.out["indicators"].items():
            self.assertEqual({c for c in ind["values"] if len(c) == 4}, CODES, key)

    def test_same_name_pairs_differ(self):
        # Kabupaten vs Kota of the same name are different rows (Bandung 3204/3273, Bekasi 3216/3275).
        lit = self.out["indicators"]["melek_huruf"]["values"]
        for a, b in (("3204", "3273"), ("3216", "3275")):
            if lit[a] is not None and lit[b] is not None:
                self.assertNotEqual(lit[a], lit[b], (a, b))


class WagesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = run(Wages, wages)

    def test_wages_complete(self):
        vals = self.out["values"]
        self.assertEqual({c for c in vals if len(c) == 4}, CODES)
        self.assertEqual(len([c for c in vals if len(c) == 4]), 514)
        for c, v in vals.items():
            self.assertIn(v["kind"], ("UMK", "UMP"), c)
            self.assertTrue(1_500_000 < v["amount"] < 7_000_000, (c, v))
            self.assertTrue(v["decree"], c)

    def test_year(self):
        self.assertEqual(self.out["year"], 2026)

    def test_known_values(self):
        vals = self.out["values"]
        self.assertEqual(vals["3578"], {"amount": 5288796, "kind": "UMK", "decree": vals["3578"]["decree"]})  # Surabaya
        self.assertEqual(vals["3275"]["amount"], 5999443)  # Kota Bekasi
        self.assertEqual(vals["3216"]["amount"], 5938885)  # Kabupaten Bekasi
        self.assertEqual(vals["3171"]["kind"], "UMP")  # Jakarta: no UMK
        self.assertEqual(vals["3171"]["amount"], 5729876)

    def test_wage_falls_back_to_ump(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            copy_manual(Wages, d)
            f = d / Wages.files[0]
            lines = f.read_text().splitlines()
            i = next(i for i, l in enumerate(lines) if l.startswith("3578,"))
            cells = lines[i].split(",")
            cells[1] = ""  # umk
            lines[i] = ",".join(cells)
            f.write_text("\n".join(lines) + "\n")
            out = run(Wages, wages, d)
        v = out["values"]["3578"]
        self.assertEqual(v["kind"], "UMP")
        self.assertEqual(v["amount"], 2446880.68)  # UMP Jawa Timur 2026, Rp2.446.880,68 as decreed



class PublicationCellsTest(unittest.TestCase):
    """tools/extract/bps_publications.py: value cells with the PDF watermark interleaved."""

    def test_watermark_stripped(self):
        import sys

        sys.path.insert(0, str(Path(__file__).parents[1] / "tools" / "extract"))
        from bps_publications import values

        D = __import__("decimal").Decimal
        self.assertEqual(values("98,4o0 o9.6,82 100m,00"), [D("98.40"), D("96.82"), D("100.00")])
        self.assertEqual(values("7/2/,79 NA – 65,1.5"), [D("72.79"), None, None, D("65.15")])
        self.assertEqual(values("i 70,41"), [D("70.41")])


if __name__ == "__main__":
    unittest.main()
