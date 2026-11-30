"""The source zip must be enough to rebuild the data without a key, and must never carry secrets or caches."""

import unittest

from pipeline.core.paths import ROOT
from pipeline.package import SOURCE_ITEMS, _files


class SourceZipTest(unittest.TestCase):
    def test_contents(self):
        rel = {f.relative_to(ROOT).as_posix() for f in _files(ROOT, SOURCE_ITEMS)}
        for need in ["data/interim/bps_api.json", "data/interim/pdrb.json", "data/interim/bps_regions.json",
                     "data/manual/pdrb/pdrb_adhb_2025.csv", "data/manual/region_crosswalk/region_crosswalk.csv",
                     "data/manual/wages/upah_minimum_2026.csv", "data/manual/education/internet.csv",
                     "tools/extract/pdrb_kabkota.py", "pipeline/__main__.py", "pyproject.toml"]:
            self.assertIn(need, rel)
        bad = [p for p in rel if p == ".env" or p.startswith(("reference/", "data/raw/", ".superpowers/", ".venv/"))
               or "__pycache__" in p]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
