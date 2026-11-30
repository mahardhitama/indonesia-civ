"""Region registry (bps_regions) and the committed geoBoundaries name → BPS code crosswalk."""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.core import fetch
from pipeline.sources import region_crosswalk
from pipeline.sources.region_crosswalk import RegionCrosswalk

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "bps_regions.json").read_text())["data"]


class CrosswalkTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with mock.patch.object(region_crosswalk, "load_interim", lambda name: FIXTURE):
            cls.out = RegionCrosswalk().process()
        cls.xw = cls.out["by_shape_name"]

    def test_fixture_is_current_registry(self):
        self.assertEqual(len(FIXTURE["regencies"]), 514)
        self.assertEqual(len(FIXTURE["provinces"]), 38)

    def test_crosswalk_covers_all_514(self):
        codes = [c for c in self.xw.values() if c]
        self.assertEqual(len(self.xw), 519)
        self.assertEqual(sorted(codes), sorted(r["code"] for r in FIXTURE["regencies"]))

    def test_waduk_units_are_null(self):
        for n in ("Waduk Cirata", "Wadung Kedungombo", "Danau", "Danau Toba", "Hutan"):
            self.assertIsNone(self.xw[n], n)
        self.assertEqual(sum(c is None for c in self.xw.values()), 5)

    def test_kab_kota_collisions(self):
        xw = self.xw
        self.assertEqual(xw["Bandung"], "3204")
        self.assertEqual(xw["Kota Bandung"], "3273")
        self.assertEqual(xw["Kota Baru"], "6302")  # Kabupaten Kotabaru, Kalimantan Selatan
        self.assertEqual(xw["Bekasi"], "3216")
        self.assertEqual(xw["Kota Bekasi"], "3275")
        self.assertEqual(xw["Karang Asem"], "5107")
        self.assertEqual(xw["Mahakam Hulu"], "6411")

    def test_papua_old_codes(self):
        old = self.out["old_codes"]
        current = {r["code"] for r in FIXTURE["regencies"]}
        self.assertTrue(set(old.values()) <= current)
        self.assertTrue(all(o[:2] in ("91", "94") for o in old))
        moved = {r["code"] for r in FIXTURE["regencies"] if r["province"] in ("92", "95", "96", "97")}
        self.assertEqual(set(old.values()), moved)
        self.assertEqual(old["9171"], "9271")  # Kota Sorong → Papua Barat Daya
        self.assertEqual(old["9412"], "9601")  # Mimika → Papua Tengah

    def test_manual_manifest(self):
        src = RegionCrosswalk()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(fetch, "RAW", Path(tmp)):
            src.fetch()
            manifest = json.loads((Path(tmp) / src.id / "manifest.json").read_text())
            for f in src.files:
                body = (Path(tmp) / src.id / f).read_bytes()
                self.assertEqual(manifest[f]["sha256"], hashlib.sha256(body).hexdigest())
                self.assertEqual(manifest[f]["bytes"], len(body))
                self.assertEqual(manifest[f]["url"], src.meta(f)["url"])
                self.assertEqual(manifest[f]["retrieved"], src.meta(f)["retrieved"])


if __name__ == "__main__":
    unittest.main()
