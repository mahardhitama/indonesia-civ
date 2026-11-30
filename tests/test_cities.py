"""Cities (kab/kota), provinces and nation on the synthetic world of test_world plus a far islet."""

import contextlib
import copy
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.build import cities, states, world
from pipeline.build.yields import economy, pdrb_yields
from tests.test_world import interims as world_interims, square

FAR = "3526"  # an islet ~400 km north of Java: more than 6 rings from any land


def row(total, **fields):
    letters = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "MN", "O", "P", "Q", "RSTU"]
    return {**{l: fields.get(l, 10.0) for l in letters}, "total": total}


def build_all():
    data = world_interims()
    data["geoboundaries"]["regencies"].append({"code": FAR, "shape_name": FAR, "area_km2": 1.0,
                                               "rings": square(113.0, -3.0, 113.005, -2.995)})
    data["bps_regions"]["regencies"].append({"code": FAR, "name": "Bangkalan", "province": "35", "kind": "kabupaten"})
    out = {}
    with contextlib.redirect_stdout(io.StringIO()), \
            mock.patch.object(world, "load_interim", data.__getitem__), \
            mock.patch.object(world, "write_web", out.__setitem__), \
            mock.patch.object(world, "save_interim", out.__setitem__):
        world.build()
    w = copy.deepcopy(out["_world"])
    # Simulate a regency with no land hex at all: its fallback hex goes back to sea.
    k = w["counties"].index(FAR)
    for i, c in enumerate(w["county"]):
        if c == k:
            w["owner"][i], w["county"][i], w["county_samples"][i] = -1, -1, []

    codes = [r["code"] for r in data["bps_regions"]["regencies"]]
    pops = {"3578": 3000, "6101": 2000, "3571": 1500, "3528": 900, "3529": 800, FAR: 700}
    adhb = {c: row(1000.0) for c in codes}
    adhb["3578"] = row(2000.0, B=None, C=300.0, F=200.0)  # a "-" field under a published total
    adhb["3529"] = row(None)  # no PDRB published
    del adhb[FAR]  # no row at all
    adhb |= {"35": row(9000.0), "61": row(4000.0), "00": row(None, **{l: None for l in ["A"]})}
    adhk24 = {c: {"total": 100.0} for c in [*codes, "35", "61"]}
    adhk25 = {c: {"total": 105.0} for c in [*codes, "35", "61"]}
    adhk25["3578"] = {"total": 110.0}
    pdrb = {"years": [2024, 2025], "adhb": {"2025": adhb}, "adhk": {"2024": adhk24, "2025": adhk25}}

    def ind(vals):
        return {"years": {"2025": vals}}

    workers = {c: {"Pertanian": 1, "Industri Pengolahan": 2, "Jasa": 3} for c in codes}
    workers["6101"] = None
    bps = {"indicators": {
        "population": ind({**pops, "35": 50000, "61": 6000, "00": 280000}),
        "tpt": ind({**{c: 5.0 for c in codes}, "35": 4.0, "61": 3.0, "00": 4.85}),
        "workers_by_field": ind({**workers, "35": {"Pertanian": 10, "Industri Pengolahan": 20, "Jasa": 30}, "00": None}),
    }}
    bps["indicators"]["ipm"] = {"years": {"2024": {"3578": 80.0, "00": 75.0}, "2025": {"3578": 82.5, "6101": None}}}
    education = {"indicators": {
        "aps_16_18": {"year": 2025, "values": {"3578": 0.8}, "other_years": {"3578": 2023}},
        "melek_huruf": {"year": 2025, "values": {}, "other_years": {}},
        "internet": {"year": 2025, "values": {"3578": 0.9}, "other_years": {}},
    }}
    wages = {"year": 2026, "values": {"3578": {"amount": 5000000, "kind": "UMK"}}}
    capitals = {"capitals": {"35": "3578", "61": "6171"}}
    interim = {**data, "_world": w, "pdrb": pdrb, "bps_api": bps, "education": education, "wages": wages,
               "capitals": capitals}
    payloads = {k: {"data": v, "vintage": f"{k} vintage"} for k, v in interim.items()}
    web = {}
    for mod in (cities, states):
        with contextlib.redirect_stdout(io.StringIO()), tempfile.TemporaryDirectory() as empty, \
                mock.patch.object(states, "WEB_DATA", Path(empty)), \
                mock.patch.object(mod, "load_interim", interim.__getitem__), \
                mock.patch.object(mod, "load_interim_payload", payloads.__getitem__), \
                mock.patch.object(mod, "write_web", web.__setitem__):
            mod.build()
    return w, web


class CitiesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w, web = build_all()
        cls.cities = web["cities.json"]
        cls.by_id = {c["id"]: c for c in cls.cities}
        cls.states, cls.nation = web["states.json"], web["nation.json"]

    def test_every_city_unique_cell(self):
        cells = [c["cell"] for c in self.cities]
        self.assertEqual(len(cells), 6)
        self.assertEqual(len(set(cells)), 6)
        for c in self.cities:
            self.assertIn(c["cell"], c["footprint"])
            self.assertEqual(c["footprint"], sorted(c["footprint"]))

    def test_tiny_island_gets_cell_and_footprint(self):
        far = self.by_id[FAR]
        self.assertGreaterEqual(far["cell"], 0)
        self.assertEqual(self.w["owner"][far["cell"]], -1)  # no land within 6 rings: banner over the sea
        self.assertEqual(far["footprint"], [far["cell"]])
        islet = self.by_id["3528"]  # owns its fallback hex
        self.assertGreaterEqual(self.w["owner"][islet["cell"]], 0)

    def test_growth_same_years_all_rows(self):
        rows = [*self.cities, *self.states, self.nation["nation"]]
        self.assertEqual({tuple(r["growth_years"]) for r in rows}, {(2024, 2025)})
        self.assertEqual(self.by_id["3578"]["growth"], 0.1)
        self.assertEqual(self.by_id["6101"]["growth"], 0.05)
        self.assertIsNone(self.nation["nation"]["growth"])  # no national PDRB: never summed

    def test_missing_pdrb_is_null_not_zero(self):
        for code in ("3529", FAR):
            c = self.by_id[code]
            self.assertIsNone(c["gdp"])
            self.assertEqual(c["yields"], dict.fromkeys(["food", "production", "gold", "science", "culture"]))
            self.assertIsNone(c["ranks"]["gdp"])
            self.assertIsNone(c["ranks_province"]["production"])
        self.assertEqual(sorted(c["ranks"]["gdp"] for c in self.cities if c["gdp"] is not None), [1, 2, 3, 4])
        self.assertIsNone(self.by_id["6101"]["jobs"])
        self.assertIsNone(self.nation["nation"]["gdp"])
        self.assertIsNone(self.nation["nation"]["jobs"])
        self.assertEqual(self.nation["nation"]["population"], 280000)

    def test_yield_sums(self):
        s = self.by_id["3578"]
        self.assertEqual(s["yields"]["production"], 0 + 300.0 + 200.0)  # B "-" counts as 0 under a total
        self.assertEqual(s["yields"]["gold"], 2000.0)
        self.assertEqual(s["yields"]["science"], 20.0)
        self.assertIsNone(s["gdp_by_industry"]["pertambangan"])
        self.assertEqual(pdrb_yields({"A": 5, "B": 1, "C": None, "F": 2, "total": None})["production"], None)
        self.assertEqual(self.states[0]["yields"]["production"], 30.0)  # official province row, not a sum

    def test_short_name_disambiguation(self):
        regs = [{"code": "3204", "name": "Bandung", "province": "32", "kind": "kabupaten"},
                {"code": "3273", "name": "Kota Bandung", "province": "32", "kind": "kota"},
                {"code": "3501", "name": "Pacitan", "province": "35", "kind": "kabupaten"}]
        names = cities.short_names(regs)
        self.assertEqual(names["3204"], "Bandung")  # "Kota Bandung" is a different short name
        self.assertEqual(names["3273"], "Kota Bandung")
        regs.append({"code": "3599", "name": "Bandung", "province": "35", "kind": "kabupaten"})
        names = cities.short_names(regs)
        self.assertEqual((names["3204"], names["3599"], names["3273"]), ("Bandung (JABAR)", "Bandung (JATIM)", "Kota Bandung"))

    def test_row_fields(self):
        s = self.by_id["3578"]
        self.assertEqual((s["name"], s["full"], s["states"], s["metro"], s["capital"]),
                         ("Kota Surabaya", "Kota Surabaya", ["JATIM"], True, False))
        self.assertEqual(self.by_id["6101"]["full"], "Kabupaten Sambas")
        self.assertIs(s["province_capital"], True)
        self.assertIs(self.by_id["6101"]["province_capital"], False)
        for key in ("median_rent", "home_value", "rent_burden", "median_income"):
            self.assertNotIn(key, s)
        self.assertEqual(s["unemployment"], 0.05)
        self.assertEqual(s["employed"], 6)
        self.assertEqual(s["ranks"]["population"], 1)
        self.assertEqual(self.by_id["3571"]["ranks_province"]["population"], 2)  # 2nd in Jawa Timur
        self.assertEqual(self.by_id["6101"]["ranks_province"]["population"], 1)
        self.assertEqual(len(s["peers"]), 5)
        self.assertEqual([c["population"] for c in self.cities], sorted((c["population"] for c in self.cities), reverse=True))

    def test_social(self):
        s = self.by_id["3578"]["social"]
        self.assertEqual(s["ipm"], {"value": 82.5, "year": 2025})
        self.assertEqual(s["aps_16_18"], {"value": 0.8, "year": 2023})  # its own older year
        self.assertIsNone(s["literacy"])  # no data stays null, never 0
        self.assertIsNone(s["rls"])
        self.assertEqual(s["wage"], {"value": 5000000, "year": 2026, "kind": "UMK"})
        self.assertIsNone(self.by_id["6101"]["social"]["ipm"])
        self.assertIsNone(self.by_id["6101"]["social"]["wage"])

    def test_states_and_nation(self):
        self.assertEqual([s["fips"] for s in self.states], ["35", "61"])
        jatim = self.states[0]
        self.assertEqual((jatim["abbr"], jatim["name"], jatim["population"], jatim["gdp"]), ("JATIM", "Jawa Timur", 50000, 9000.0))
        self.assertEqual(jatim["ranks"]["gold"], 1)
        self.assertIsNotNone(jatim["label"])
        self.assertNotIn("energy", jatim)
        self.assertEqual(self.nation["yields"][0]["unit"], "idr")
        self.assertEqual(self.nation["year"], 2025)
        # National panel rows by year, so a kab/kota is compared in its own year; absent years stay absent.
        self.assertEqual(self.nation["nation"]["social"]["ipm"], {"2024": 75.0})
        self.assertEqual(self.nation["nation"]["social"]["poverty"], {})

    def test_per_capita_uses_population_of_the_gdp_year(self):
        pdrb = {"years": [2024, 2025], "adhb": {"2025": {"3578": row(2000.0), "3571": row(2000.0)}}, "adhk": {}}
        ind = {"population": {"years": {"2025": {"3578": 1000, "3571": None}, "2026": {"3578": 4000, "3571": 10}}},
               "tpt": {"years": {}}, "workers_by_field": {"years": {}}}
        years = {"gdp": 2025, "population": 2026, "unemployment": 2025, "jobs": 2025}
        rows = [{"id": c, **economy(c, pdrb, ind, years)} for c in ("3578", "3571")]
        self.assertEqual((rows[0]["population"], rows[0]["gdp_population"]), (4000, 1000))
        self.assertIsNone(rows[1]["gdp_population"])  # no population in the PDRB year: no per-capita, not 2026's
        cities.add_ranks(rows)
        self.assertEqual(rows[0]["ranks"]["gdp_per_capita"], 1)
        self.assertIsNone(rows[1]["ranks"]["gdp_per_capita"])


if __name__ == "__main__":
    unittest.main()
