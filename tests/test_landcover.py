"""MODIS IGBP land cover (GIBS GeoTIFF) -> usaciv cover ids."""

import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.sources import landcover
from pipeline.sources.landcover import COLORS, IGBP_TO_COVER, Landcover


def planar_tiff(cols, rows, pixels):
    """Uncompressed 8-bit RGB GeoTIFF-style file, planar config 2 (as GIBS serves), one row per strip."""
    planes = [bytes(p[c] for row in pixels for p in row) for c in range(3)]
    data = b"".join(planes)
    n = rows * 3
    ifd_at = 8
    entries = 11
    after_ifd = ifd_at + 2 + entries * 12 + 4
    bps_at, offs_at, cnts_at = after_ifd, after_ifd + 6, after_ifd + 6 + 4 * n
    data_at = cnts_at + 2 * n

    def e(tag, typ, cnt, val):
        return struct.pack("<HHII", tag, typ, cnt, val)

    ifd = [e(256, 3, 1, cols), e(257, 3, 1, rows), e(258, 3, 3, bps_at), e(259, 3, 1, 1), e(262, 3, 1, 2),
           e(273, 4, n, offs_at), e(277, 3, 1, 3), e(278, 3, 1, 1), e(279, 3, n, cnts_at), e(284, 3, 1, 2),
           e(339, 3, 1, 1)]
    out = b"II*\x00" + struct.pack("<I", ifd_at) + struct.pack("<H", entries) + b"".join(ifd) + b"\0\0\0\0"
    out += struct.pack("<3H", 8, 8, 8)
    out += struct.pack(f"<{n}I", *[data_at + i * cols for i in range(n)])
    out += struct.pack(f"<{n}H", *[cols] * n)
    return out + data


class LandcoverTest(unittest.TestCase):
    def test_class_mapping(self):
        igbp = {1: 2, 2: 2,          # evergreen forests
                12: 7,               # cropland
                13: 9,               # built-up
                11: 8,               # permanent wetland (incl. mangrove)
                16: 10,              # barren
                15: 11,              # snow / ice
                17: 0}               # water
        for k, v in igbp.items():
            self.assertEqual(IGBP_TO_COVER[k], v, k)
        self.assertEqual(IGBP_TO_COVER[4], 1)  # deciduous broadleaf
        self.assertEqual(IGBP_TO_COVER[5], 3)  # mixed
        self.assertTrue(set(IGBP_TO_COVER.values()) <= set(range(12)))
        self.assertEqual(set(COLORS.values()), set(IGBP_TO_COVER))

    def test_process_reads_planar_tiff_into_row_strings(self):
        ebf, crop, sea, odd = COLORS_BY[2], COLORS_BY[12], COLORS_BY[17], (1, 2, 3)
        tiff = planar_tiff(3, 2, [[ebf, crop, sea], [sea, odd, (255, 255, 255)]])
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / landcover.FILE).write_bytes(tiff)
            with mock.patch.object(Landcover, "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)):
                out = Landcover().process()
        self.assertEqual(out["rows_data"], ["270", "000"])
        self.assertEqual((out["cols"], out["rows"]), (3, 2))
        self.assertEqual(out["legend"]["2"], 2)
        self.assertEqual(out["unmapped_pixels"], 2)

    def test_rejects_non_tiff(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / landcover.FILE).write_bytes(b"<html>nope</html>")
            with mock.patch.object(Landcover, "raw_dir", new_callable=mock.PropertyMock, return_value=Path(d)):
                with self.assertRaises(ValueError):
                    Landcover().process()


COLORS_BY = {v: k for k, v in COLORS.items()}

if __name__ == "__main__":
    unittest.main()
