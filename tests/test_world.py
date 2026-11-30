"""World builder on a synthetic two-island map (Jawa Timur, Kalimantan Barat) next to Malaysia."""

import unittest
from unittest import mock

from pipeline.build import world
from pipeline.core.geo import MapProjection
from pipeline.core.hexgrid import HexGrid


def square(lon0, lat0, lon1, lat1):
    return [[(lon0, lat0), (lon1, lat0), (lon1, lat1), (lon0, lat1), (lon0, lat0)]]


ISLANDS = {"3578": square(112.0, -8.0, 114.0, -6.5), "6101": square(109.5, -0.5, 111.5, 1.0)}
# Too small for any 4-of-7 majority: a kota inside the big kabupaten, and two islets ~1 km apart in the Java Sea.
# Madura-like island ~2 km across a strait from the Surabaya block: a second polygon of the same kab/kota (as Kota
# Surabaya's block is), on a different island.
MADURA = square(112.0, -6.48, 114.0, -6.0)
ISLANDS["3578"] = ISLANDS["3578"] + MADURA
TINY = {
    "3571": square(113.0, -7.3, 113.005, -7.295),
    "3528": square(112.5, -5.5, 112.505, -5.495),
    "3529": square(112.51, -5.5, 112.515, -5.495),
}
MALAYSIA = square(109.5, 1.6, 111.5, 2.6)


def inside(lon, lat, rings):
    return any(r[0][0] <= lon <= r[2][0] and r[0][1] <= lat <= r[2][1] for r in rings)


def interims():
    lat, lon, alt = [], [], []
    for i in range(-200, 100):
        for j in range(2160, 2340):
            la, lo = i * 0.05, j * 0.05
            on_land = any(inside(lo, la, r) for r in [*ISLANDS.values(), MALAYSIA])
            lat.append(la), lon.append(lo), alt.append(100 if on_land else -1000)
    return {
        "geoboundaries": {"regencies": [{"code": c, "shape_name": c, "area_km2": 1.0, "rings": r} for c, r in {**ISLANDS, **TINY}.items()]},
        "bps_regions": {
            "provinces": [{"code": "61", "name": "Kalimantan Barat"}, {"code": "35", "name": "Jawa Timur"}],
            "regencies": [
                {"code": "6101", "name": "Sambas", "province": "61", "kind": "kabupaten"},
                {"code": "3578", "name": "Kota Surabaya", "province": "35", "kind": "kota"},
                {"code": "3571", "name": "Kota Kediri", "province": "35", "kind": "kota"},
                {"code": "3528", "name": "Pamekasan", "province": "35", "kind": "kabupaten"},
                {"code": "3529", "name": "Sumenep", "province": "35", "kind": "kabupaten"},
            ],
        },
        "natural_earth": {"countries": [{"name": "Malaysia", "rings": MALAYSIA}], "lakes": [], "rivers": []},
        "etopo": {"lat": lat, "lon": lon, "alt": alt},
        "landcover": {"unavailable": True, "reason": "test"},
    }


class WorldBuildTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data, out = interims(), {}
        with mock.patch.object(world, "load_interim", data.__getitem__), \
                mock.patch.object(world, "write_web", out.__setitem__), \
                mock.patch.object(world, "save_interim", out.__setitem__):
            world.build()
        cls.w, cls.iw = out["world.json"], out["_world"]
        cls.grid = HexGrid(**cls.w["grid"])
        cls.proj = MapProjection.from_dict(cls.w["projection"])

    def cell(self, lon, lat):
        return self.grid.cell_at(*self.proj(lon, lat))

    def test_owner_from_regency_prefix(self):
        self.assertEqual([s["fips"] for s in self.w["states"]], ["35", "61"])
        self.assertEqual(self.w["states"][0], {"fips": "35", "abbr": "JATIM", "name": "Jawa Timur"})
        i = self.cell(112.5, -7.6)
        self.assertEqual(self.w["owner"][i], 0)
        self.assertEqual(self.w["counties"][self.w["county"][i]], {"geoid": "3578", "name": "Kota Surabaya"})
        self.assertEqual(self.w["owner"][self.cell(110.5, 0.25)], 1)
        self.assertEqual(self.iw["county_samples"][i], [self.w["county"][i]] * 7)

    def hexes(self, geoid):
        k = [c["geoid"] for c in self.w["counties"]].index(geoid)
        return [i for i, c in enumerate(self.w["county"]) if c == k]

    def test_fallback_tiny_kota_gets_one_hex(self):
        (i,) = self.hexes("3571")
        self.assertEqual(i, self.cell(113.0025, -7.2975))
        self.assertEqual((self.w["owner"][i], self.w["water"][i]), (0, 0))
        self.assertEqual(self.iw["county_samples"][i][0], self.w["county"][i])

    def test_fallback_shared_centroid_hex_distinct(self):
        (a,), (b,) = self.hexes("3528"), self.hexes("3529")
        self.assertEqual(self.cell(112.5025, -5.4975), self.cell(112.5125, -5.4975))  # same centroid hex
        self.assertEqual(a, self.cell(112.5025, -5.4975))  # first in code order keeps it
        self.assertNotEqual(a, b)
        self.assertIn(b, self.grid.neighbours(a))
        for i in (a, b):
            self.assertEqual((self.w["owner"][i], self.w["water"][i]), (0, 0))

    def test_foreign_land(self):
        i = self.cell(110.5, 2.1)
        self.assertEqual(self.w["owner"][i], -2)
        self.assertEqual(self.w["county"][i], -1)
        self.assertEqual(self.w["owner"][self.cell(111.0, -3.5)], -1)

    def test_landcover_fallback(self):
        i = self.cell(112.5, -7.6)
        self.assertEqual(self.w["cover"][i], 2)
        self.assertIsNone(self.w["pct"]["forest"][i])

    def test_projection_in_world_json(self):
        self.assertEqual(self.w["projection"]["kind"], "cea")
        self.assertEqual(self.w["projection"], self.iw["projection"])
        x, y = self.proj(109.5, 1.0)  # top-left of the kab/kota bbox sits at the margin
        self.assertAlmostEqual(x, world.MARGIN_KM, places=6)
        self.assertAlmostEqual(y, world.MARGIN_KM, places=6)


    def test_island_ids(self):
        isl = self.w["island"]
        self.assertEqual(len(isl), self.grid.size)
        java, madura = isl[self.cell(112.5, -7.6)], isl[self.cell(112.5, -6.2)]
        self.assertGreaterEqual(java, 0)
        self.assertGreaterEqual(madura, 0)
        self.assertNotEqual(java, madura)
        self.assertEqual(isl[self.cell(113.5, -7.0)], java)
        for i, (o, k) in enumerate(zip(self.w["owner"], isl)):
            self.assertEqual(k >= 0, o >= 0, i)  # Indonesian land always has an island, everything else -1
        # the narrow strait leaves Java and Madura hexes side by side: a strait edge
        edges = [(i, j) for i in self.hexes("3578") for j in self.grid.neighbours(i) if isl[j] == madura]
        self.assertTrue(edges)


    def test_strait_check(self):
        straits = [("Kalimantan / Jawa", ("6101",), ("3578",)), ("Madura by point", (112.5, -7.6), (112.5, -6.2))]
        self.assertEqual(world.strait_problems(self.w, straits), [])
        joined = {**self.w, "island": [0 if k >= 0 else -1 for k in self.w["island"]]}
        self.assertEqual(len(world.strait_problems(joined, straits)), 2)
        self.assertIn("no Indonesian land", world.strait_problems(self.w, [("x", ("9999",), ("3578",))])[0])


class RingIslandsTest(unittest.TestCase):
    def test_rings_sharing_a_vertex_are_one_island(self):
        a = square(0, 0, 1, 1)[0]
        b = square(1, 0, 2, 1)[0]  # shares an edge with a
        c = square(3, 0, 4, 1)[0]  # apart
        d = square(4, 1, 5, 2)[0]  # touches c at one corner
        self.assertEqual(world.ring_islands([a, c, b, d]), [0, 1, 0, 1])

    def test_hole_rings_join_their_outer_ring(self):
        outer = square(0, 0, 10, 10)[0]
        hole = square(4, 4, 6, 6)[0]  # an enclaved kota's hole: shares no vertex with the outer ring
        kota = list(reversed(hole))  # the kota itself, same vertices as the hole
        islet = square(20, 0, 21, 1)[0]
        self.assertEqual(world.ring_islands([outer, hole, kota, islet]), [0, 0, 0, 1])

    def test_gap_fill_never_bridges_two_islands(self):
        self.assertTrue(world.fills_gap([0, 0, 0, 0], [3, 3, 3, -1]))
        self.assertFalse(world.fills_gap([0, 0, 0, 0], [3, 3, 4, 4]))  # a strait between two islands stays water
        self.assertFalse(world.fills_gap([0, 0, 0], [3, 3, 3]))  # fewer than 4 land neighbours
        self.assertTrue(world.fills_gap([0, -2], [3, -1]))  # Indonesian/foreign border sliver


class GridSizeTest(unittest.TestCase):
    def test_grid_size(self):
        # Indonesia's extent: Sabang/Weh (95.0 E, 6.1 N) to Merauke (141.0 E) and Rote/Ndana (11.0 S)
        _, width, height = world.fit_projection(square(95.0, -11.0, 141.0, 6.1))
        grid = HexGrid.covering(width, height, world.HEX_RADIUS_KM)
        self.assertEqual(world.HEX_RADIUS_KM, 15.0)
        self.assertTrue(18_000 <= grid.size <= 26_000, (grid.cols, grid.rows))

    def test_ice_rule(self):
        self.assertTrue(world.is_glacier(137.16, -4.08, 4447))  # Puncak Jaya
        self.assertFalse(world.is_glacier(137.16, -4.08, 4300))
        self.assertFalse(world.is_glacier(110.0, -7.0, 4500))


class CoverNamesTest(unittest.TestCase):
    """Land-cover display names follow the Kemenhut classes; ids and keys are fixed by docs/DATA_CONTRACTS.md."""

    def test_names(self):
        names = {key: name for _, key, name, _, _ in world.COVER}
        self.assertEqual([c[0] for c in world.COVER], list(range(1, 12)))
        self.assertEqual({names[k] for k in ("forest_deciduous", "forest_evergreen", "forest_mixed")}, {"Hutan"})
        self.assertEqual(
            [names[k] for k in ("scrub", "grassland", "cropland", "wetland", "urban", "barren", "ice")],
            ["Semak belukar", "Savana/padang rumput", "Pertanian", "Rawa", "Permukiman", "Tanah terbuka", "Es & salju"],
        )
        self.assertIn("tidak dipakai", names["pasture"])

    def test_notes_say_kemenhut_not_klhk(self):
        text = world.COVER_NOTE + " ".join(c[2] + c[4] for c in world.COVER)
        self.assertIn("Kemenhut", world.COVER_NOTE.split("\n\n")[0])
        self.assertNotIn("KLHK", text)
        self.assertIn("perkebunan", world.COVER[0][4])


if __name__ == "__main__":
    unittest.main()
