"""pipeline.check on a tiny synthetic Indonesian dataset (a 3×2 grid, 2 provinces, 2 kab/kota)."""

import copy
import json
import math
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline import check

YIELDS = {"food": 10, "production": 20, "gold": 3.5e9, "science": 5, "culture": None}
ECON = {"population": 1000, "gdp_population": 1000, "employed": 500, "yields": YIELDS, "jobs": {"pertanian": 10, "industri": None, "jasa": 5},
        "unemployment": 0.05, "gdp": 3.5e9, "gdp_year": 2025, "gdp_by_industry": {"pertanian": 10, "pertambangan": None},
        "growth": 0.031, "growth_years": [2024, 2025]}
# Null national figures (BPS publishes none) must pass: null, never a sum of provinces (growth_years stay set).
NATION = {**ECON, "employed": None, "yields": {k: None for k in YIELDS}, "jobs": None, "gdp": None,
          "gdp_by_industry": None, "growth": None}


def patch_counts(test, kabkota=2, provinces=2):
    """The tiny dataset has 2 kab/kota and 2 provinces, not 514 and 38."""
    for name, n in (("N_KABKOTA", kabkota), ("N_PROVINCES", provinces)):
        p = mock.patch.object(check, name, n)
        p.start()
        test.addCleanup(p.stop)


def dataset():
    """Grid 3×2: cells 0, 1 are province 0 / kab/kota 0, cells 3, 4 province 1 / kab/kota 1, cell 2 is ocean, cell 5 foreign."""
    owner = [0, 0, -1, 1, 1, -2]
    world = {
        "version": 2, "grid": {"radius": 25.0, "cols": 3, "rows": 2}, "width": 120.0, "height": 60.0, "margin": 0,
        "owner": owner, "county": [0, 0, -1, 1, 1, -1], "elev": [10, 20, -50, 30, 40, 100],
        "water": [0, 0, 1, 0, 0, 0], "relief": [0, 1, 0, 0, 2, 1], "cover": [1, 7, 0, 9, 5, 0],
        "pct": {k: [50 if k == "forest" and o >= 0 else 0 for o in owner] for k in check.PCT_KEYS},
        "tables": {
            "water": [{"id": i, "name": n} for i, n in enumerate(["Land", "Ocean", "Coast", "Lake"])],
            "relief": [{"id": i, "name": n} for i, n in enumerate(["Flat", "Hills", "Mountains", "Peaks"])],
            "cover": [{"id": 0, "key": "none", "name": "None"}]
            + [{"id": i, "key": k, "name": k, "color": "#123456"} for i, k in enumerate(check.COVER_KEYS) if i],
        },
        "states": [{"fips": "11", "abbr": "ACEH", "name": "Aceh"}, {"fips": "12", "abbr": "SUMUT", "name": "Sumatera Utara"}],
        "counties": [{"geoid": "1101", "name": "Simeulue"}, {"geoid": "1201", "name": "Nias"}],
        "rivers": [{"name": "Big", "rank": 1, "pts": [1.0, 1.0, 50.0, 30.0]}],
    }
    # Ranks: equal values keep population order; Small has the higher GDP per person (same GDP, fewer people).
    city_ranks = {"population": 1, "gdp": 1, "gdp_per_capita": 2, "growth": 1,
                  **{k: (None if v is None else 1) for k, v in YIELDS.items()}}
    alone = {k: (None if v is None else 1) for k, v in city_ranks.items()}  # one kab/kota per province
    cities = [
        {"id": "1101", "name": "Big", "full": "Kabupaten Big", "states": ["ACEH"], "metro": True, "capital": True, "province_capital": True,
         "x": 1.0, "y": 1.0, "cell": 0, **ECON, "footprint": [0, 1], "ranks": city_ranks, "ranks_province": alone,
         "peers": ["1201"]},
        {"id": "1201", "name": "Small", "full": "Kabupaten Small", "states": ["SUMUT"], "metro": False, "capital": False, "province_capital": True,
         "x": 40.0, "y": 40.0, "cell": 4, **ECON, "population": 10, "gdp_population": 10, "footprint": [3, 4],
         "ranks": {k: (None if v is None else (1 if k == "gdp_per_capita" else 2)) for k, v in city_ranks.items()},
         "ranks_province": alone, "peers": ["1101"]},
    ]
    # Two states, so ranks have an order to check. Yields: ACEH > SUMUT except culture (null in both).
    ranks = {k: (None if v is None else 1) for k, v in YIELDS.items()}
    small = {k: (None if v is None else v / 2) for k, v in YIELDS.items()}
    land = {k: (0.5 if k == "forest" else 0.0) for k in check.PCT_KEYS}
    energy = {"unit": "MW", "total": 100, "by_type": {"hydro": 100}, "sites": {"hydro": 1}, "note": "mapped sites only"}
    states = [{"fips": "11", "abbr": "ACEH", "name": "Aceh", **ECON, "ranks": ranks,
               "label": {"x": 10, "y": 10, "angle": 0, "size": 12}, "land": land, "energy": energy},
              {"fips": "12", "abbr": "SUMUT", "name": "Sumatera Utara", **ECON, "yields": small,
               "ranks": {k: (None if v is None else 2) for k, v in ranks.items()}, "land": None,
               "energy": {**energy, "total": 0, "by_type": {"hydro": 0}, "sites": {"hydro": 0}}}]
    nation = {"vintage": "BPS 2026", "year": 2025, "years": {"gdp": 2025}, "gdp_vintage": None, "nation": NATION,
              "industries": {"pertanian": "Pertanian"},
              "yields": [{"key": k, "icon": f"y-{k}", "emoji": "*", "label": k, "color": "#7fbf3f", "unit": "idr", "description": "d"}
                         for k in check.YIELD_KEYS]}
    lens = {"group": "penduduk", "icon": "l-people", "emoji": "*", "scale": "linear", "ramp": ["#000000", "#ffffff"],
            "higher_is": "neutral", "source": "bps_api", "description": "d"}
    lenses = {"vintage": "BPS 2026", "groups": [{"id": "penduduk", "name": "Penduduk"}],
              "lenses": [{**lens, "id": "density", "name": "Kepadatan", "unit": "jiwa / km²", "format": "float", "scale": "log",
                          "domain": [1, 2000], "values": [5.0, 5.0, None, 9.0, 9.0, None]},
                         {**lens, "id": "wage", "name": "Upah", "unit": "rupiah", "format": "idr", "domain": [1e6, 4e6],
                          "note": "UMP", "values": [3e6, 3e6, None, 2.5e6, 2.5e6, None],
                          "tags": [None, None, None, "UMP", "UMP", None]}]}
    sources = [{"id": "bps_api", "title": "BPS", "publisher": "BPS", "homepage": "h", "license": "l", "description": "d",
                "used_for": ["lenses"], "vintage": "2026",
                "files": [{"file": "a", "url": "https://webapi.bps.go.id/v1/api/list/key/<KEY>/", "retrieved": "t",
                           "sha256": "s", "bytes": 1}]}]
    resources = {"types": [{"id": "hydro", "name": "PLTA", "category": "energy", "emoji": "*", "icon": "r-h", "color": "#3fa7d6",
                            "unit": "MW", "description": "≥ 1 MW", "source": "bps_api"}],
                 "items": [{"type": "hydro", "name": "P", "x": 5.0, "y": 5.0, "cell": 0, "value": 100, "detail": "",
                            "state": "ACEH", "cbsa": "1101"}],
                 "summary": {"note": "mapped sites only", "national": {"hydro": {"count": 1, "value": 100, "unit": "MW"}},
                             "states": {"ACEH": {"hydro": {"count": 1, "value": 100, "unit": "MW"}}}}}
    return {"world.json": world, "cities.json": cities, "states.json": states, "nation.json": nation,
            "lenses.json": lenses, "sources.json": sources, "resources.json": resources}


class CheckTest(unittest.TestCase):
    def setUp(self):
        patch_counts(self)

    def run_check(self, web):
        with tempfile.TemporaryDirectory() as tmp:
            wd = Path(tmp)
            for name, doc in web.items():
                if doc is not None:
                    (wd / name).write_text(json.dumps(doc))
            return check.run(wd, quiet=True, builder_checks_=[])

    def levels(self, rep, level):
        return [m for lv, m in rep.lines if lv == level]

    def test_clean_dataset_passes(self):
        rep = self.run_check(dataset())
        self.assertEqual(self.levels(rep, "FAIL"), [])
        self.assertEqual(self.levels(rep, "WARN"), [])

    def test_missing_optional_is_a_note(self):
        web = dataset()
        web["resources.json"] = None
        for s in web["states.json"]:
            s["energy"] = None  # what states.py writes when resources.json is not built
        rep = self.run_check(web)
        self.assertFalse(rep.failed)
        self.assertIn("resources.json", " | ".join(self.levels(rep, "NOTE")))

    def test_stale_counties_file_is_ignored(self):
        web = dataset()
        web["counties.json"] = {"vintage": "ACS 2024 5-year", "fields": [], "columns": [], "rows": [["01001"]]}
        self.assertFalse(self.run_check(web).failed)

    def test_real_counts_are_required(self):
        """514 kab/kota and 38 provinces; the tiny dataset has 2 and 2."""
        with mock.patch.object(check, "N_KABKOTA", 514), mock.patch.object(check, "N_PROVINCES", 38):
            fails = " | ".join(self.levels(self.run_check(dataset()), "FAIL"))
        for text in ("cities.json: expected 514", "states.json: expected 38", "world.json: expected 38 states"):
            self.assertIn(text, fails)
        self.assertIn("514 counties", fails)

    def test_missing_required_fails(self):
        web = dataset()
        web["states.json"] = None
        self.assertTrue(self.run_check(web).failed)

    def test_v1_world_fails(self):
        web = dataset()
        del web["world.json"]["version"]
        self.assertTrue(any("version" in m for m in self.levels(self.run_check(web), "FAIL")))

    def test_contract_violations(self):
        def lens(w, i=0):
            return w["lenses.json"]["lenses"][i]

        cases = {
            "lens value on water": lambda w: lens(w)["values"].__setitem__(2, 5.0),
            "lens wrong length": lambda w: lens(w)["values"].pop(),
            "owner out of range": lambda w: w["world.json"]["owner"].__setitem__(0, 7),
            "relief on water": lambda w: w["world.json"]["relief"].__setitem__(2, 2),
            "pct over 100": lambda w: w["world.json"]["pct"]["crop"].__setitem__(0, 90),
            "pct on foreign cell": lambda w: w["world.json"]["pct"]["forest"].__setitem__(5, 30),
            "water above sea level": lambda w: w["world.json"]["elev"].__setitem__(2, 500),
            "river rank not int": lambda w: w["world.json"]["rivers"][0].__setitem__("rank", "x"),
            "cities unsorted": lambda w: w["cities.json"].reverse(),
            "duplicate city id": lambda w: w["cities.json"][1].__setitem__("id", "1101"),
            "null city id": lambda w: w["cities.json"][1].__setitem__("id", None),
            "five-digit city id": lambda w: w["cities.json"][0].__setitem__("id", "11010"),
            "city id not a world kab/kota": lambda w: w["cities.json"][0].__setitem__("id", "1102"),
            "city id outside its province": lambda w: w["cities.json"][0].__setitem__("states", ["SUMUT"]),
            "duplicate city cell": lambda w: (w["cities.json"][1].__setitem__("cell", 0),
                                              w["cities.json"][1].__setitem__("footprint", [0, 3, 4])),
            "bad yield key": lambda w: w["cities.json"][0].__setitem__("yields", {"food": 1}),
            "unemployment as percent": lambda w: w["states.json"][0].__setitem__("unemployment", 5.0),
            "state order": lambda w: w["states.json"].reverse(),
            "state missing econ fields": lambda w: [w["states.json"][0].pop(k) for k in ("gdp", "unemployment", "gdp_by_industry")],
            "gdp_by_industry not numbers": lambda w: w["states.json"][0]["gdp_by_industry"].__setitem__("pertanian", "x"),
            "rank too big": lambda w: w["states.json"][0]["ranks"].__setitem__("food", 9),
            "ranks missing yield keys": lambda w: w["states.json"][0].__setitem__("ranks", {"food": 1}),
            "ranks not a permutation": lambda w: w["states.json"][1]["ranks"].__setitem__("food", 1),
            "ranks against yield order": lambda w: (w["states.json"][0]["ranks"].__setitem__("gold", 2),
                                                   w["states.json"][1]["ranks"].__setitem__("gold", 1)),
            "rank on null yield": lambda w: w["states.json"][0]["ranks"].__setitem__("culture", 1),
            "string population": lambda w: w["nation.json"]["nation"].__setitem__("population", "1000"),
            "nation missing econ fields": lambda w: [w["nation.json"]["nation"].pop(k) for k in ("population", "gdp", "unemployment")],
            "nation yield in usd": lambda w: w["nation.json"]["yields"][0].__setitem__("unit", "usd"),
            "nation yield workers": lambda w: w["nation.json"]["yields"][1].__setitem__("unit", "workers"),
            "unknown lens format": lambda w: lens(w).__setitem__("format", "usd"),
            "pct lens as percent": lambda w: w["lenses.json"]["lenses"].append(
                {**lens(w), "id": "share", "format": "pct", "values": [50.0, 20.0, None, 10.0, 5.0, None]}),
            "pct lens below -100%": lambda w: w["lenses.json"]["lenses"].append(
                {**lens(w), "id": "share", "format": "pct", "values": [-1.5, 0.2, None, 0.1, 0.05, None]}),
            "wage lens without tags": lambda w: lens(w, 1).pop("tags"),
            "wage tags wrong length": lambda w: lens(w, 1)["tags"].pop(),
            "wage tag on null cell": lambda w: lens(w, 1)["tags"].__setitem__(2, "UMP"),
            "wage tag unknown": lambda w: lens(w, 1)["tags"].__setitem__(0, "UMR"),
            "city in unknown state": lambda w: w["cities.json"][0].__setitem__("states", ["ZZ"]),
            "metro not a bool": lambda w: w["cities.json"][0].__setitem__("metro", "yes"),
            "capital not a bool": lambda w: w["cities.json"][1].__setitem__("capital", 0),
            "province_capital not a bool": lambda w: w["cities.json"][1].__setitem__("province_capital", 1),
            "province without a capital": lambda w: w["cities.json"][1].__setitem__("province_capital", False),
            "province_capital missing": lambda w: w["cities.json"][1].pop("province_capital"),
            "growth over 100%": lambda w: w["cities.json"][0].__setitem__("growth", 1.5),
            "growth as percent": lambda w: w["states.json"][0].__setitem__("growth", 3.1),
            "growth_years reversed": lambda w: w["cities.json"][0].__setitem__("growth_years", [2025, 2024]),
            "growth without years": lambda w: w["cities.json"][0].__setitem__("growth_years", None),
            "city missing growth": lambda w: w["cities.json"][1].pop("growth"),
            "state growth null within a window": lambda w: w["states.json"][0].__setitem__("growth", None),
            "growth window ends before nation year": lambda w: [
                o.__setitem__("growth_years", [2020, 2021])
                for o in (*w["cities.json"], *w["states.json"], w["nation.json"]["nation"])],
            "growth windows differ": lambda w: w["cities.json"][1].__setitem__("growth_years", [2023, 2025]),
            # City view
            "footprint without own cell": lambda w: w["cities.json"][0].__setitem__("footprint", [1]),
            "footprint unsorted": lambda w: w["cities.json"][0].__setitem__("footprint", [1, 0]),
            "footprint on water": lambda w: w["cities.json"][0].__setitem__("footprint", [0, 1, 2]),
            "footprint in another kab/kota": lambda w: w["cities.json"][0].__setitem__("footprint", [0, 1, 3]),
            "footprint misses an own hex": lambda w: w["cities.json"][0].__setitem__("footprint", [0]),
            "city missing footprint": lambda w: w["cities.json"][0].pop("footprint"),
            "peer is self": lambda w: w["cities.json"][0].__setitem__("peers", ["1101"]),
            "unknown peer": lambda w: w["cities.json"][0].__setitem__("peers", ["9999"]),
            "city ranks missing key": lambda w: w["cities.json"][0]["ranks"].pop("gdp_per_capita"),
            "city ranks against value": lambda w: (w["cities.json"][0]["ranks"].__setitem__("gdp_per_capita", 1),
                                                   w["cities.json"][1]["ranks"].__setitem__("gdp_per_capita", 2)),
            "city rank on null yield": lambda w: w["cities.json"][0]["ranks"].__setitem__("culture", 1),
            "province ranks missing": lambda w: w["cities.json"][0].pop("ranks_province"),
            "province ranks not 1..N": lambda w: w["cities.json"][0]["ranks_province"].__setitem__("population", 2),
            # every kab/kota and province owns a hex
            "kab/kota without a hex": lambda w: [w["world.json"]["county"].__setitem__(i, 0) for i in (3, 4)],
            "province without a hex": lambda w: [w["world.json"]["owner"].__setitem__(i, 0) for i in (3, 4)],
            "land without a kab/kota": lambda w: w["world.json"]["county"].__setitem__(1, -1),
            "kab/kota on water": lambda w: w["world.json"]["county"].__setitem__(2, 0),
            # states land / energy
            "land as percent": lambda w: w["states.json"][0]["land"].__setitem__("forest", 50),
            "land missing key": lambda w: w["states.json"][0]["land"].pop("crop"),
            "energy total wrong": lambda w: w["states.json"][0]["energy"].__setitem__("total", 999),
            "energy without note": lambda w: w["states.json"][0]["energy"].pop("note"),
            "energy sites disagree": lambda w: w["states.json"][0]["energy"]["sites"].__setitem__("hydro", 0),
            # resources
            "bad resource type": lambda w: w["resources.json"]["items"][0].__setitem__("type", "unicorn"),
            "resource unknown state": lambda w: w["resources.json"]["items"][0].__setitem__("state", "ZZ"),
            "resource unknown kab/kota": lambda w: w["resources.json"]["items"][0].__setitem__("cbsa", "9999"),
            "resource missing kab/kota": lambda w: w["resources.json"]["items"][0].pop("cbsa"),
            "summary missing": lambda w: w["resources.json"].pop("summary"),
            "summary count off": lambda w: w["resources.json"]["summary"]["national"]["hydro"].__setitem__("count", 2),
            "summary value off": lambda w: w["resources.json"]["summary"]["states"]["ACEH"]["hydro"].__setitem__("value", 5),
            "summary missing state": lambda w: w["resources.json"]["summary"].__setitem__("states", {}),
            # sources
            "sources without sha": lambda w: w["sources.json"][0]["files"][0].pop("sha256"),
            "raw API key in a source url": lambda w: w["sources.json"][0]["files"][0].__setitem__(
                "url", "https://webapi.bps.go.id/v1/api/list/key/0123456789abcdef0123456789abcdef/"),
            "raw API key query in any file": lambda w: w["resources.json"]["items"][0].__setitem__(
                "detail", "https://x.test/?key=0123456789abcdef0123456789abcdef"),
        }
        for label, mutate in cases.items():
            web = copy.deepcopy(dataset())
            mutate(web)
            with self.subTest(label):
                self.assertTrue(self.run_check(web).failed, label)

    def test_null_nation_figures_are_fine(self):
        """R2: the nation (and a province) has official totals only, else null; growth_years stay set."""
        web = dataset()
        self.assertIsNone(web["nation.json"]["nation"]["growth"])
        self.assertIsNone(web["nation.json"]["nation"]["gdp"])
        rep = self.run_check(web)
        self.assertFalse(rep.failed)
        self.assertTrue(any(m.startswith("growth: one window 2024→2025") for m in self.levels(rep, "PASS")))

    def test_null_city_growth_is_fine(self):
        web = dataset()
        web["cities.json"][1] = {**web["cities.json"][1], "growth": None}
        web["cities.json"][1]["ranks"] = {**web["cities.json"][1]["ranks"], "growth": None}
        web["cities.json"][1]["ranks_province"] = {**web["cities.json"][1]["ranks_province"], "growth": None}
        rep = self.run_check(web)
        self.assertFalse(rep.failed)
        self.assertTrue(any("cities growth 2024→2025: 1 of 2" in m for m in self.levels(rep, "NOTE")))

    def test_negative_growth_lens_and_idr_format_are_fine(self):
        web = dataset()
        web["lenses.json"]["lenses"].append(
            {**web["lenses.json"]["lenses"][0], "id": "growth", "format": "pct", "values": [-0.26, 0.05, None, 0.0, 0.03, None]})
        web["cities.json"][0]["growth"] = -0.26
        web["cities.json"][0]["ranks"]["growth"], web["cities.json"][1]["ranks"]["growth"] = 2, 1
        self.assertFalse(self.run_check(web).failed)

    def test_growth_windows_must_match_across_cities(self):
        web = dataset()
        web["cities.json"][1]["growth_years"] = [2023, 2025]
        self.assertTrue(any("growth_years differ" in m for m in self.levels(self.run_check(web), "FAIL")))

    def test_zero_energy_means_no_mapped_site(self):
        web = dataset()
        self.assertEqual(web["states.json"][1]["energy"]["total"], 0)
        self.assertFalse(self.run_check(web).failed)

    def test_oil_summary_value_is_null(self):
        web = dataset()
        res = web["resources.json"]
        res["types"].append({**res["types"][0], "id": "oil", "unit": "km² play area"})
        res["items"].append({**res["items"][0], "type": "oil", "value": 5000})
        res["summary"]["national"]["oil"] = {"count": 1, "value": None, "unit": "km² play area"}
        res["summary"]["states"]["ACEH"]["oil"] = {"count": 1, "value": None, "unit": "km² play area"}
        self.assertFalse(self.run_check(web).failed)
        res["summary"]["national"]["oil"]["value"] = 5000
        self.assertTrue(self.run_check(web).failed)

    def test_placeholder_key_is_not_a_raw_key(self):
        web = dataset()
        web["sources.json"][0]["files"][0]["url"] = "https://webapi.bps.go.id/api/?key=<KEY>&x=1"
        self.assertFalse(self.run_check(web).failed)

    def test_quality_warnings(self):
        web = dataset()
        web["world.json"]["rivers"].append({"name": "Lost", "rank": 5, "pts": [-500.0, -500.0, -400.0, -450.0]})
        web["cities.json"][0]["yields"] = {**YIELDS, "food": 0}
        web["cities.json"][0]["ranks"] = {**web["cities.json"][0]["ranks"], "food": 2}
        web["cities.json"][1]["ranks"] = {**web["cities.json"][1]["ranks"], "food": 1}
        web["cities.json"][0]["growth"] = 0.6  # plausible-looking but past ±25%
        rep = self.run_check(web)
        warns = " | ".join(self.levels(rep, "WARN"))
        self.assertFalse(rep.failed)
        for text in ("outside the map", "exactly 0", "growth beyond"):
            self.assertIn(text, warns)

    def test_pdrb_fields_vs_total(self):
        web = dataset()
        web["cities.json"][0]["gdp_by_industry"] = {"pertanian": 3.6e9}  # above the total: an extraction slip
        web["states.json"][0]["gdp_by_industry"] = {"pertanian": 3.5e9, "pertambangan": None}  # exact
        rep = self.run_check(web)
        self.assertFalse(rep.failed)
        self.assertIn("cities PDRB fields sum above the total", " | ".join(self.levels(rep, "WARN")))
        self.assertIn("cities PDRB fields sum below the total", " | ".join(self.levels(rep, "NOTE")))  # the other city

    def test_city_on_water_and_null_lens_share(self):
        web = dataset()
        web["cities.json"][1]["cell"] = 2
        web["cities.json"][1]["footprint"] = [2, 3, 4]
        web["lenses.json"]["lenses"][0]["values"][3] = None
        rep = self.run_check(web)
        warns = " | ".join(self.levels(rep, "WARN"))
        self.assertIn("non-land cells: 1", warns)
        self.assertIn("lens density: 25.0%", warns)


if __name__ == "__main__":
    unittest.main()
