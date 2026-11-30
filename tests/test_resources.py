"""Power-plant resources: thresholds, placement on the hex grid, province summary; and the WRI GPPD parser."""

import contextlib
import csv
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from pipeline.build import resources
from pipeline.core.geo import MapProjection
from pipeline.core.hexgrid import HexGrid
from pipeline.sources import wri_gppd

PROJ = MapProjection(min_x=-2000.0, max_y=1000.0, margin=100.0)
GRID = HexGrid(radius=15.0, cols=20, rows=20)
# cells: 0..4 of row 5 are Jawa Timur ("35"), 5..9 are Kalimantan Barat ("61"); the rest is sea.
ROW5 = 5 * GRID.cols
OWNER = [-1] * GRID.size
COUNTY = [-1] * GRID.size
for k in range(10):
    OWNER[ROW5 + k] = 0 if k < 5 else 1
    COUNTY[ROW5 + k] = 0 if k < 5 else 1
WORLD = {"projection": PROJ.to_dict(), "grid": GRID.to_dict(), "owner": OWNER, "county": COUNTY,
         "states": ["35", "61"], "counties": ["3578", "6101"]}


def box(lon0, lat0, lon1, lat1):
    return [(lon0, lat0), (lon1, lat0), (lon1, lat1), (lon0, lat1), (lon0, lat0)]


def _outlines():
    """Kab/kota outlines: 3578 covers hexes 0-4 of row 5 (and the neighbouring row 4's edge strip) with a hole that
    is 3579, an enclave inside hex 1; 6101 covers hexes 5-9. Each is 0.1 degrees (about 11 km) tall around row 5."""
    (l0, lat), (l4, _), (l5, _), (l9, _) = at(ROW5), at(ROW5 + 4), at(ROW5 + 5), at(ROW5 + 9)
    mid = (l4 + l5) / 2
    ex, ey = at(ROW5 + 1, dx=8.0)  # 8 km east of hex 1's centre: still inside hex 1, an enclave of 3578's outline
    hole = box(ex - 0.01, ey - 0.01, ex + 0.01, ey + 0.01)
    return [{"code": "3578", "rings": [box(l0 - 0.2, lat - 0.1, mid, lat + 0.1), hole]},
            {"code": "3579", "rings": [hole]},
            {"code": "6101", "rings": [box(mid, lat - 0.1, l9 + 0.2, lat + 0.1)]}]


def at(cell, dx=0.0):
    """lon/lat of a cell's centre (shifted dx km east)."""
    x, y = GRID.center(*GRID.col_row(cell))
    return PROJ.inverse(x + dx, y)


def plant(fuel, mw, cell, name=None, dx=0.0, **kw):
    lon, lat = at(cell, dx)
    return {"id": f"{fuel}{mw}{cell}", "name": name or f"{fuel} {mw}", "fuel": fuel, "mw": mw, "lat": lat, "lon": lon,
            "owner": "PLN", "year": None, **kw}


def run(plants):
    out = {}
    data = {"_world": WORLD, "wri_gppd": {"plants": plants}, "geoboundaries": {"regencies": _outlines()}}
    with contextlib.redirect_stdout(io.StringIO()), \
            mock.patch.object(resources, "load_interim", data.__getitem__), \
            mock.patch.object(resources, "write_web", lambda n, d: out.__setitem__(n, d)):
        resources.build()
    return out["resources.json"]


def kinds(doc):
    return sorted((i["type"], i["value"]) for i in doc["items"])


class ThresholdTest(unittest.TestCase):
    def test_thresholds(self):
        c = ROW5
        plants = [
            plant("coal", 499, c), plant("coal", 500, c + 1),
            plant("gas", 499, c + 2), plant("gas", 500, c + 3),
            plant("hydro", 99, c + 4), plant("hydro", 100, c + 5),
            plant("geothermal", 49, c + 6), plant("geothermal", 50, c + 7),
            plant("oil", 5000, c + 8),  # no such type
        ]
        self.assertEqual(kinds(run(plants)), [("coal_plant", 500), ("gas_plant", 500), ("geothermal", 50), ("hydro", 100)])

    def test_clusters_sum_per_hex(self):
        c = ROW5
        plants = [plant("solar", 30, c), plant("solar", 25, c, dx=2.0), plant("solar", 30, c + 1),
                  plant("wind", 20, c + 2), plant("wind", 30, c + 2, dx=-2.0), plant("wind", 49, c + 3)]
        self.assertEqual(kinds(run(plants)), [("solar", 55), ("wind", 50)])

    def test_units_of_one_complex_add_up(self):
        c = ROW5
        doc = run([plant("coal", 300, c, name="PLTU X"), plant("coal", 300, c, name="PLTU X expansion")])
        self.assertEqual(kinds(doc), [("coal_plant", 600)])
        self.assertEqual(doc["items"][0]["name"], "PLTU X (+1)")

    def test_only_present_types_listed(self):
        doc = run([plant("hydro", 150, ROW5)])
        self.assertEqual([t["id"] for t in doc["types"]], ["hydro"])
        self.assertTrue(all(t["category"] == "energy" and t["unit"] == "MW" for t in doc["types"]))


class PlacementTest(unittest.TestCase):
    def test_item_has_province_and_regency(self):
        doc = run([plant("hydro", 150, ROW5 + 1), plant("gas", 900, ROW5 + 7, name="Gas Kalbar")])
        by = {i["type"]: i for i in doc["items"]}
        self.assertEqual((by["hydro"]["state"], by["hydro"]["cbsa"], by["hydro"]["cell"]), ("JATIM", "3578", ROW5 + 1))
        self.assertEqual((by["gas_plant"]["state"], by["gas_plant"]["cbsa"]), ("KALBAR", "6101"))
        for i in doc["items"]:
            self.assertEqual(GRID.cell_at(i["x"], i["y"]), i["cell"])

    def test_regency_is_the_plants_own_not_the_hex_centres(self):
        # Hex ROW5+1 belongs to 3578 (world.county), but this plant stands in the 3579 enclave inside it.
        lon, lat = at(ROW5 + 1, dx=8.0)
        p = {**plant("hydro", 150, ROW5 + 1), "lon": lon, "lat": lat}
        (it,) = run([p])["items"]
        self.assertEqual((it["cell"], it["cbsa"], it["state"]), (ROW5 + 1, "3579", "JATIM"))
        self.assertEqual(WORLD["counties"][WORLD["county"][it["cell"]]], "3578")  # what the old hex-centre rule gave

    def test_state_follows_the_plants_regency(self):
        # Inside 6101's outline (Kalimantan Barat) but in a hex Jawa Timur owns: the plant's own province wins.
        lon, lat = at(ROW5 + 5, dx=-12.0)  # west edge of hex 5, past the 3578/6101 border (mid-hex 4/5)
        p = {**plant("gas", 800, ROW5 + 4), "lon": lon, "lat": lat}
        saved = list(OWNER)
        try:
            OWNER[ROW5 + 5] = 0
            (it,) = run([p])["items"]
        finally:
            OWNER[:] = saved
        self.assertEqual((it["cbsa"], it["state"]), ("6101", "KALBAR"))

    def test_sea_plant_snaps_to_near_land_or_drops(self):
        near = ROW5 - GRID.cols  # a sea hex above land, touching Jawa Timur hexes
        far = 15 * GRID.cols + 3
        doc = run([plant("hydro", 150, near), plant("hydro", 200, far)])
        self.assertEqual(kinds(doc), [("hydro", 150)])
        self.assertGreaterEqual(doc["items"][0]["cell"], ROW5)
        self.assertEqual(OWNER[doc["items"][0]["cell"]], 0)
        self.assertEqual(doc["items"][0]["cbsa"], "3578")  # outside every outline: nearest one, within 30 km

    def test_summary_by_province(self):
        doc = run([plant("hydro", 150, ROW5), plant("hydro", 120, ROW5 + 1), plant("hydro", 300, ROW5 + 6),
                   plant("gas", 700, ROW5 + 2)])
        s = doc["summary"]
        self.assertEqual(s["national"]["hydro"], {"count": 3, "value": 570, "unit": "MW"})
        self.assertEqual(s["states"]["JATIM"]["hydro"]["value"], 270)
        self.assertEqual(s["states"]["JATIM"]["gas_plant"]["count"], 1)
        self.assertEqual(s["states"]["KALBAR"], {"hydro": {"count": 1, "value": 300, "unit": "MW"}})
        self.assertIn("note", s)


class StatesEnergyTest(unittest.TestCase):
    def test_energy_by_province_with_default_row(self):
        import json
        from pipeline.build import states
        doc = run([plant("hydro", 150, ROW5), plant("gas", 700, ROW5 + 6)])
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "resources.json").write_text(json.dumps(doc))
            with mock.patch.object(states, "WEB_DATA", Path(d)):
                e = states.energy_by_state()
        self.assertEqual((e["JATIM"]["total"], e["JATIM"]["by_type"]["hydro"]), (150, 150))
        self.assertEqual(e["KALBAR"]["sites"], {"hydro": 0, "gas_plant": 1})
        self.assertEqual(e[""]["total"], 0)
        self.assertIn("MW", e["JATIM"]["note"])


class GppdSourceTest(unittest.TestCase):
    @staticmethod
    def process(rows):
        head = ["country", "name", "gppd_idnr", "capacity_mw", "latitude", "longitude", "primary_fuel", "commissioning_year", "owner"]
        buf = io.StringIO()
        csv.writer(buf).writerows([head, *rows])
        with tempfile.TemporaryDirectory() as d:
            raw = Path(d)
            with zipfile.ZipFile(raw / wri_gppd.ZIP_FILE, "w") as z:
                z.writestr(wri_gppd.CSV_MEMBER, buf.getvalue())
            with mock.patch.object(wri_gppd.WriGppd, "raw_dir", raw), contextlib.redirect_stdout(io.StringIO()):
                return wri_gppd.WriGppd().process()

    def test_process_keeps_indonesia_only(self):
        out = self.process([["IDN", "PLTU  Suralaya", "W1", "3400.0", "-5.89", "106.03", "Coal", "1984.0", "PLN"],
                            ["IDN", "Odd", "W2", "", "-5.0", "106.0", "Hydro", "", ""],
                            ["MYS", "Bakun", "W3", "2400", "2.0", "114.0", "Hydro", "", ""]])
        self.assertEqual(len(out["plants"]), 1)  # the no-capacity row is dropped, Malaysia is not Indonesia
        p = out["plants"][0]
        self.assertEqual((p["name"], p["fuel"], p["mw"], p["year"]), ("PLTU Suralaya", "coal", 3400.0, 1984))
        self.assertEqual(out["_files"], [wri_gppd.ZIP_FILE])

    def test_kamojang_coordinates_corrected(self):
        out = self.process([["IDN", "Kamojang 1 2 3", "WRI1000764", "140", "-6.4239", "107.4553", "Geothermal", "", "PLN"]])
        p = out["plants"][0]
        self.assertAlmostEqual(p["lat"], -7.141, places=2)  # GPPD's -6.42 is in Kab. Karawang
        self.assertAlmostEqual(p["lon"], 107.787, places=2)


if __name__ == "__main__":
    unittest.main()
