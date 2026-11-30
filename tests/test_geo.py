import math
import unittest

from pipeline.core.geo import CylindricalEqualArea, MapProjection


class GeoTests(unittest.TestCase):
    def test_cea_roundtrip(self):
        p = CylindricalEqualArea()
        for lon, lat in [(95.3, 5.5), (141.0, -9.1), (106.8, -6.2)]:
            x, y = p(lon, lat)
            lo, la = p.inverse(x, y)
            self.assertAlmostEqual(lo, lon, 6)
            self.assertAlmostEqual(la, lat, 6)

    def test_cea_equal_area(self):
        p = CylindricalEqualArea()
        a = lambda lat: abs((p(119, lat + 1)[1] - p(119, lat)[1]) * (p(119, lat)[0] - p(118, lat)[0]))
        self.assertAlmostEqual(a(-10.5) / a(-0.5), math.cos(math.radians(-10)) / math.cos(0), 3)

    def test_map_projection_roundtrip(self):
        mp = MapProjection(-3000.0, 700.0, 20.0)
        x, y = mp(106.8, -6.2)
        lo, la = mp.inverse(x, y)
        self.assertAlmostEqual(lo, 106.8, 6)
        self.assertAlmostEqual(la, -6.2, 6)
        self.assertEqual(mp.to_dict(), {"min_x": -3000.0, "max_y": 700.0, "margin": 20.0, "kind": "cea", "lon0": 118.0})

    def test_from_dict_roundtrip(self):
        p = MapProjection(-3000.0, 700.0, 20.0)
        q = MapProjection.from_dict(p.to_dict())
        self.assertEqual(q(106.8, -6.2), p(106.8, -6.2))
        with self.assertRaises(AssertionError):
            MapProjection.from_dict({**p.to_dict(), "kind": "albers"})


if __name__ == "__main__":
    unittest.main()
