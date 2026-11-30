"""Province capitals (committed CSV in data/manual/capitals)."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.sources import capitals
from pipeline.sources.capitals import Capitals

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "bps_regions.json").read_text())["data"]


def run(manual_dir=None):
    with mock.patch.object(capitals, "load_interim", lambda name: FIXTURE):
        if manual_dir is None:
            return Capitals().process()
        with mock.patch.object(Capitals, "manual_dir", manual_dir):
            return Capitals().process()


def edited(edit):
    """process() on a copy of the CSV with `edit(lines)` applied."""
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        for f in Capitals.files:
            shutil.copy(Capitals().manual_dir / f, d / f)
        f = d / Capitals.files[0]
        lines = f.read_text().splitlines()
        f.write_text("\n".join(edit(lines)) + "\n")
        return run(d)


class CapitalsTest(unittest.TestCase):
    def test_one_per_province(self):
        out = run()["capitals"]
        self.assertEqual(sorted(out), sorted(p["code"] for p in FIXTURE["provinces"]))
        self.assertEqual(len(set(out.values())), 38)
        self.assertEqual((out["31"], out["63"], out["65"], out["82"], out["97"]), ("3173", "6372", "6502", "8272", "9702"))

    def test_missing_province_fails(self):
        with self.assertRaises(ValueError):
            edited(lambda ls: [l for l in ls if not l.startswith("97,")])

    def test_duplicate_province_fails(self):
        with self.assertRaises(ValueError):
            edited(lambda ls: ls + ["35,Jawa Timur,3571,Kota Kediri,x"])

    def test_unknown_code_fails(self):
        with self.assertRaises(ValueError):
            edited(lambda ls: [l.replace("3578,Kota Surabaya", "3599,Kota Surabaya") for l in ls])

    def test_wrong_province_prefix_fails(self):
        with self.assertRaises(ValueError):
            edited(lambda ls: [l.replace("3578,Kota Surabaya", "3273,Kota Surabaya") for l in ls])


if __name__ == "__main__":
    unittest.main()
