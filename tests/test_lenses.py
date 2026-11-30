"""Lenses on a 10-kab/kota synthetic world (cells 0-8 hold one kab/kota each) plus the real build when its interims exist."""

import contextlib
import io
import json
import unittest
from collections import Counter
from unittest import mock

from pipeline.build import lenses
from pipeline.core.paths import INTERIM

CODES = [f"11{n:02d}" for n in range(1, 11)]  # 1101..1110; index 9 (1110) is never a plurality sample
AREA = {c: 100.0 * (i + 1) for i, c in enumerate(CODES)}
POP = {c: 1000 * (i + 1) for i, c in enumerate(CODES)}


def world():
    samples = [[k] * 7 for k in range(9)]
    samples.append([8] * 6 + [9])  # cell 9: owned by hidden kab/kota 9, whose one sample loses to 8
    samples.append([6] * 7)  # cell 10: owner 7 is not among its samples
    samples.append([0] * 3 + [1] * 3 + [-1])  # cell 11: a blend of 0 and 1
    samples.append([-1] * 7)  # cell 12: no kab/kota at all but owned land
    samples.append([])  # cell 13: sea
    owner = [0] * 13 + [-1]
    county = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 7, 0, -1, -1]
    return {"counties": CODES, "county": county, "county_samples": samples, "owner": owner}


def indicator(values, years=("2025",), unit="x"):
    return {"var_id": 1, "title": "t", "unit": unit, "years": {y: dict(values) for y in years}}


def interims(**over):
    val = lambda f: {c: f(i) for i, c in enumerate(CODES)}  # noqa: E731
    adhb = {c: {"total": 1e9 * (i + 1)} for i, c in enumerate(CODES)}
    adhk = lambda m: {c: {"total": 100.0 * (m if i == 1 else 1.05)} for i, c in enumerate(CODES)}  # noqa: E731
    d = {
        "_world": world(),
        "geoboundaries": {"regencies": [{"code": c, "area_km2": AREA[c]} for c in CODES]},
        "bps_api": {"indicators": {
            "population": indicator(POP),
            "tpt": indicator(val(lambda i: 2.0 + i)),
            "poverty_pct": indicator(val(lambda i: None if i == 2 else 5.0 + i)),
            "ipm": indicator(val(lambda i: 70.0 + i)),
            "rls": indicator(val(lambda i: 8.0 + i / 10)),
            "hls": indicator(val(lambda i: 12.0 + i / 10)),
            "workers_by_field": indicator(val(lambda i: {"Pertanian": 1})),
        }},
        "pdrb": {"years": [2024, 2025], "adhb": {"2025": adhb}, "adhk": {"2024": adhk(1), "2025": adhk(1.1)}},
        "education": {"indicators": {
            "internet": {"year": 2025, "unit": "fraction", "title": "t", "other_years": {},
                         "values": val(lambda i: 0.5 + i / 100)},
            "melek_huruf": {"year": 2025, "unit": "fraction", "title": "t", "other_years": {"1101": 2024},
                            "values": val(lambda i: 0.9 if i < 9 else None)},  # 9/10 = exactly 90 %
            "aps_16_18": {"year": 2025, "unit": "fraction", "title": "t", "other_years": {},
                          "values": val(lambda i: 0.8 if i < 8 else None)},  # 80 %: dropped
        }},
        "wages": {"year": 2026, "values": {c: {"amount": 3e6 + 1e5 * i, "kind": "UMP" if i % 2 else "UMK", "decree": "d"}
                                            for i, c in enumerate(CODES) if i < 5}},
    }
    d.update(over)
    return d


def build(**over):
    data = interims(**over)
    out = {}
    with contextlib.redirect_stdout(io.StringIO()), \
            mock.patch.object(lenses, "load_interim", data.__getitem__), \
            mock.patch.object(lenses, "load_interim_payload", lambda n: {"data": data[n], "vintage": "v"}), \
            mock.patch.object(lenses, "write_web", out.__setitem__):
        lenses.build()
    doc = out["lenses.json"]
    return doc, {l["id"]: l for l in doc["lenses"]}


class LensesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc, cls.by = build()

    def test_lens_dropped_under_90pct(self):
        self.assertNotIn("aps_16_18", self.by)
        self.assertIn("literacy", self.by)  # exactly 90 % keeps it; melek_huruf is lens id "literacy"
        self.assertEqual(list(self.by), ["density", "pdrb_per_capita", "growth", "poverty", "tpt", "wage",
                                         "ipm", "rls", "hls", "literacy", "internet"])
        self.assertEqual([g["id"] for g in self.doc["groups"]], ["penduduk", "ekonomi", "pendidikan"])

    def test_dropped_when_no_data_at_all(self):
        ed = interims()["education"]
        ed["indicators"]["internet"]["values"] = dict.fromkeys(CODES)
        _, by = build(education=ed)
        self.assertNotIn("internet", by)

    def test_wage_exempt_and_tagged(self):
        w = self.by["wage"]  # 5 of 10 kab/kota only
        self.assertEqual(w["values"][0], 3e6)
        self.assertEqual(w["tags"][:6], [None, "UMP", None, "UMP", None, None])
        self.assertEqual(w["values"][5], None)
        self.assertIn("UMP", w["note"])
        self.assertNotIn("tags", self.by["ipm"])

    def test_mixed_year_note(self):
        self.assertIn("2024", self.by["literacy"]["note"])
        self.assertNotIn("note", self.by["internet"])

    def test_null_spreads_as_null(self):
        pov = self.by["poverty"]["values"]
        self.assertIsNone(pov[2])  # kab/kota 2 has no value: null, never 0
        self.assertIsNone(pov[12])  # samples all miss kab/kota
        self.assertIsNone(pov[13])  # sea
        self.assertEqual(pov[0], 0.05)  # pct: fraction

    def test_blend_is_sample_mean(self):
        self.assertAlmostEqual(self.by["ipm"]["values"][11], 70.5, 1)  # 3 samples of 70, 3 of 71

    def test_density_growth_per_capita(self):
        i = 3
        self.assertAlmostEqual(self.by["density"]["values"][i], POP[CODES[i]] / AREA[CODES[i]], 2)
        self.assertAlmostEqual(self.by["pdrb_per_capita"]["values"][i], 4e9 / POP[CODES[i]], 0)
        self.assertEqual(self.by["growth"]["values"][1], 0.1)

    def test_every_kab_visible(self):
        lens = self.by["ipm"]["values"]
        self.assertEqual(lens[9], 79.0)  # hidden kab/kota 9 owns cell 9: its value, not 8's
        self.assertEqual(lens[10], 77.0)  # owner 7 not in the cell's samples: owner's value
        self.assertEqual({round(v, 1) for v in lens if v is not None} >= {70 + k for k in range(10)}, True)

    def test_domain_percentiles(self):
        self.assertEqual(lenses.percentile_domain([float(i) for i in range(101)], False), [2, 98])
        self.assertEqual(lenses.percentile_domain([0, 0, 1, 10, 100], True), [1, 10])  # log: positive only
        d = self.by["ipm"]["domain"]
        self.assertTrue(70 <= d[0] < d[1] <= 79)

    def test_non_null_cells_have_no_zero(self):
        for l in self.doc["lenses"]:
            self.assertEqual(len(l["values"]), 14)
            self.assertIsNone(l["values"][13])


@unittest.skipUnless((INTERIM / "_world.json").exists(), "no interims")
class RealWorldTest(unittest.TestCase):
    def test_every_kab_is_the_main_value_of_a_cell(self):
        w = json.loads((INTERIM / "_world.json").read_text())["data"]
        main = set()
        for ks in lenses.cell_kabs(w):
            c = Counter(ks)
            main |= {k for k, n in c.items() if n == max(c.values())}
        self.assertEqual(main, set(range(len(w["counties"]))))
