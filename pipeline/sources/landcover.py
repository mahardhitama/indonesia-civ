"""MODIS MCD12Q1 IGBP land cover (2023), via NASA GIBS WMS, as an uncompressed GeoTIFF at ~2 km.

Searched for a global land-cover raster fetchable with the standard library (plain text or an
uncompressed/zlib GeoTIFF) at ~2 km over 94-142E, 12S-7N, under an open licence. What was tried:

* ESA WorldCover 10 m via Terrascope WCS (https://services.terrascope.be/wcs/v2): unreachable from
  this machine in two sessions (HTTP/2 INTERNAL_ERROR on GetCapabilities). Dropped.
* worldcover2021.esa.int and OpenLandMap/OpenGeoHub WCS (geoserver.opengeohub.org/landgisgeoserver/ows):
  TLS handshake fails ("tlsv1 alert protocol version", old LibreSSL). Dropped.
* Copernicus CGLS-LC100 v3.0.1 2019 (Zenodo 3939050): only global 1.7 GB 100 m GeoTIFFs, no subsetting
  service, no 2 km product. Dropped (a global download plus a decoder for the tiling is out of scope).
* NASA GIBS WMS (https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi), layer
  MODIS_Combined_L3_IGBP_Land_Cover_Type_Annual, format image/tiff: reachable, returns an uncompressed,
  planar (PlanarConfiguration 2) 8-bit RGB GeoTIFF of exactly the requested bbox and size. WORKS. The
  layer is rendered with the fixed IGBP colour table
  (https://gibs.earthdata.nasa.gov/colormaps/v1.3/MODIS_IGBP_Land_Cover_Type.xml), and the pixels
  returned are exact table colours (nearest neighbour), so colour -> IGBP class is lossless.

Chosen: the GIBS MODIS IGBP layer. Caveats: 500 m MODIS classes sampled to ~2 km, and no mangrove class
(mangroves fall under permanent wetland / evergreen broadleaf forest, depending on the pixel). GIBS also
draws a few white seam pixels in open sea (31 in a first probe, 4 in the final request); white equals the snow/ice colour, so white is
treated as no data (Indonesia has no ice resolvable at 500 m).

Licence: NASA EOSDIS open data policy; MODIS/Terra+Aqua Land Cover Type (MCD12Q1) v6.1,
doi:10.5067/MODIS/MCD12Q1.061.
"""

import struct

from ..core.source import Source, SourceInfo

YEAR = 2023
STEP = 0.018
COLS, ROWS = 2667, 1056
LON0, LAT0 = 94.0, 7.008  # west / north edge of pixel (0, 0); bbox = 94,-12,142.006,7.008
URL = (
    "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&VERSION=1.1.1&REQUEST=GetMap"
    "&LAYERS=MODIS_Combined_L3_IGBP_Land_Cover_Type_Annual&STYLES=&SRS=EPSG:4326"
    f"&BBOX={LON0},{LAT0 - ROWS * STEP:.3f},{LON0 + COLS * STEP:.3f},{LAT0}&WIDTH={COLS}&HEIGHT={ROWS}"
    f"&TIME={YEAR}-01-01&TRANSPARENT=FALSE&FORMAT=image/tiff"
)
FILE = f"modis_igbp_{YEAR}_idn_2km.tif"

# IGBP class -> usaciv cover id (0 none, 1 deciduous, 2 evergreen, 3 mixed, 4 scrub, 5 grassland,
# 6 pasture, 7 cropland, 8 wetland, 9 urban, 10 barren, 11 ice). Water is 0 (none).
IGBP_TO_COVER = {
    1: 2, 2: 2,        # evergreen needleleaf / broadleaf
    3: 1, 4: 1,        # deciduous needleleaf / broadleaf
    5: 3,              # mixed forest
    6: 4, 7: 4,        # closed / open shrubland
    8: 5, 9: 5, 10: 5,  # woody savanna, savanna, grassland
    11: 8,             # permanent wetland
    12: 7, 14: 7,      # cropland, cropland / natural vegetation mosaic
    13: 9,             # urban and built-up
    15: 11,            # snow and ice
    16: 10,            # barren
    17: 0,             # water
}
CLASSES = {
    1: "Evergreen needleleaf forest", 2: "Evergreen broadleaf forest", 3: "Deciduous needleleaf forest",
    4: "Deciduous broadleaf forest", 5: "Mixed forest", 6: "Closed shrubland", 7: "Open shrubland",
    8: "Woody savanna", 9: "Savanna", 10: "Grassland", 11: "Permanent wetland", 12: "Cropland",
    13: "Urban and built-up", 14: "Cropland / natural vegetation mosaic", 15: "Snow and ice", 16: "Barren",
    17: "Water",
}
# GIBS legend colour -> IGBP class.
COLORS = {
    (33, 138, 33): 1, (49, 204, 49): 2, (152, 204, 49): 3, (150, 250, 150): 4, (141, 186, 141): 5,
    (186, 141, 141): 6, (245, 222, 179): 7, (218, 235, 157): 8, (255, 213, 0): 9, (240, 185, 103): 10,
    (71, 131, 181): 11, (250, 239, 115): 12, (255, 0, 0): 13, (153, 147, 86): 14, (255, 255, 255): 15,
    (191, 191, 189): 16, (134, 202, 227): 17,
}
SEAM = (255, 255, 255)  # see module docstring
CHARS = "0123456789ab"  # one char per cover id
LOOKUP = {rgb: CHARS[IGBP_TO_COVER[c]] for rgb, c in COLORS.items() if rgb != SEAM}
LEGEND = {ch: i for i, ch in enumerate(CHARS)}


def _read_tiff_rgb(b):
    """(cols, rows, R, G, B planes) of an uncompressed 8-bit RGB TIFF, planar or interleaved."""
    if b[:4] not in (b"II*\x00", b"MM\x00*"):
        raise ValueError("landcover: not a TIFF (GIBS error page?)")
    bo = "<" if b[:2] == b"II" else ">"
    (ifd,) = struct.unpack(bo + "I", b[4:8])
    (n,) = struct.unpack(bo + "H", b[ifd:ifd + 2])
    tags = {}
    for i in range(n):
        tag, typ, cnt, val = struct.unpack(bo + "HHII", b[ifd + 2 + i * 12:ifd + 14 + i * 12])
        size = {3: 2, 4: 4}.get(typ, 1) * cnt
        if size > 4:  # value is an offset
            fmt = {3: "H", 4: "I"}.get(typ)
            tags[tag] = struct.unpack(f"{bo}{cnt}{fmt}", b[val:val + size]) if fmt else None
        else:
            tags[tag] = ((val & 0xFFFF if bo == "<" else val >> 16) if typ == 3 else val,)
    if tags.get(259) != (1,) or tags.get(277) != (3,) or tags.get(258) != (8, 8, 8):
        raise ValueError("landcover: expected an uncompressed 8-bit RGB TIFF")
    cols, rows = tags[256][0], tags[257][0]
    raw = b"".join(b[o:o + c] for o, c in zip(tags[273], tags[279]))
    npx = cols * rows
    if len(raw) != 3 * npx:
        raise ValueError("landcover: TIFF strip sizes do not match its dimensions")
    if tags.get(284, (1,)) == (2,):
        return cols, rows, raw[:npx], raw[npx:2 * npx], raw[2 * npx:]
    return cols, rows, raw[0::3], raw[1::3], raw[2::3]


class Landcover(Source):
    info = SourceInfo(
        id="landcover",
        title=f"Tutupan lahan MODIS MCD12Q1 IGBP {YEAR} (NASA GIBS)",
        publisher="NASA EOSDIS GIBS / MODIS Land Cover Type (MCD12Q1 v6.1)",
        homepage="https://gibs.earthdata.nasa.gov/",
        license="Data terbuka NASA (kebijakan data EOSDIS); doi:10.5067/MODIS/MCD12Q1.061",
        description=f"Kelas tutupan lahan MODIS IGBP ({YEAR}, 500 m) yang digambar layanan peta GIBS ke grid "
        "lintang/bujur ~2 km di atas Indonesia, lalu dibaca kembali dari warna legendanya. Gambar medan tiap heksagon "
        "(hutan, lahan pertanian, rawa, perkotaan...) berasal dari kelas yang disampel di dalamnya. Tidak ada kelas mangrove.",
        used_for=["Tutupan lahan heksagon (bioma)"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force, expect_binary=True)

    def process(self):
        cols, rows, r, g, b = _read_tiff_rgb((self.raw_dir / FILE).read_bytes())
        out, unmapped = [], 0
        for y in range(rows):
            s = y * cols
            row = []
            for rgb in zip(r[s:s + cols], g[s:s + cols], b[s:s + cols]):
                ch = LOOKUP.get(rgb)
                if ch is None:
                    unmapped += 1
                    ch = "0"
                row.append(ch)
            out.append("".join(row))
        if unmapped:
            print(f"    {unmapped} pixels not in the IGBP colour table treated as none")
        return {
            "vintage": f"MODIS MCD12Q1 {YEAR}, ~2 km melalui GIBS", "_files": [FILE], "step_deg": STEP,
            "lon0": LON0, "lat0": LAT0, "cols": cols, "rows": rows, "rows_data": out, "legend": LEGEND,
            "classes": CLASSES, "unmapped_pixels": unmapped,
        }
