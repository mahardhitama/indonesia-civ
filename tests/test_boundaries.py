"""geoBoundaries ADM2 → coded regency rings and areas."""

import json
import unittest
from pathlib import Path
from unittest import mock

from pipeline.sources import geoboundaries
from pipeline.sources.geoboundaries import GeoBoundaries

FIXTURE = Path(__file__).parent / "fixtures" / "geoboundaries_adm2.json"
CROSSWALK = {"by_shape_name": {"Kota Surabaya": "3578", "Bandung": "3204", "Waduk Cirata": None}}


def run(by_name=None):
    xw = {"by_shape_name": by_name or CROSSWALK["by_shape_name"]}
    src = GeoBoundaries()
    with mock.patch.object(geoboundaries, "load_interim", lambda name: xw), \
         mock.patch.object(src, "_features", lambda: json.loads(FIXTURE.read_text())["features"]):
        return src.process()


class BoundariesTest(unittest.TestCase):
    def test_all_514_codes_have_rings(self):
        regs = run()["regencies"]
        self.assertEqual(sorted(r["code"] for r in regs), ["3204", "3578"])  # the waduk is dropped
        self.assertTrue(all(r["rings"] and r["shape_name"] for r in regs))

    def test_rings_are_lonlat(self):
        for r in run()["regencies"]:
            for ring in r["rings"]:
                for lon, lat in ring:
                    self.assertTrue(94 <= lon <= 142 and -12 <= lat <= 7, (lon, lat))

    def test_area_is_equal_area_minus_holes(self):
        by = {r["code"]: r["area_km2"] for r in run()["regencies"]}
        deg = 6371.0088 * 3.141592653589793 / 180  # km per degree at the equator
        self.assertAlmostEqual(by["3578"], deg * deg * 1.0, delta=deg * deg * 0.02)
        # Bandung: 2x1 deg shell minus 0.25x0.25 hole plus 0.5x0.5 island (all within ~8 deg of the equator)
        self.assertAlmostEqual(by["3204"], deg * deg * (2 - 0.0625 + 0.25), delta=deg * deg * 0.05)

    def test_unmapped_shape_or_missing_code_fails(self):
        with self.assertRaises(ValueError):
            run({"Kota Surabaya": "3578", "Waduk Cirata": None})  # Bandung unknown to the crosswalk
        with self.assertRaises(ValueError):
            run({"Kota Surabaya": "3578", "Bandung": "3204", "Waduk Cirata": None, "Ghost": "9999"})


if __name__ == "__main__":
    unittest.main()
