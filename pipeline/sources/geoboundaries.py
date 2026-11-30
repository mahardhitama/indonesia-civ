import json

from ..core.geo import CylindricalEqualArea, geojson_rings, load_geojson
from ..core.source import Source, SourceInfo
from ..core.store import load_interim

API = "https://www.geoboundaries.org/api/current/gbOpen/IDN/ADM2/"
API_FILE = "api.json"
GEOJSON_FILE = "geoBoundaries-IDN-ADM2_simplified.geojson"
PROJ = CylindricalEqualArea(lon0=118.0, lat_ts=0.0)


def _ring_km2(ring):
    """Shoelace area of a lon/lat ring in the equal-area projection."""
    pts = [PROJ(x, y) for x, y, *_ in ring]
    return abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]))) / 2


def _area_km2(geom):
    polys = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    # First ring of each polygon is the outer boundary, the rest are holes.
    return sum(_ring_km2(p[0]) - sum(_ring_km2(h) for h in p[1:]) for p in polys)


class GeoBoundaries(Source):
    info = SourceInfo(
        id="geoboundaries",
        title="geoBoundaries Indonesia ADM2 (kabupaten/kota), simplified",
        publisher="geoBoundaries (William & Mary geoLab); source BPS/WFP/OCHA, 2020",
        homepage="https://www.geoboundaries.org/",
        license="CC BY 3.0 IGO",
        description="Kabupaten/kota outlines (simplified geometry, shape names only) from geoBoundaries gbOpen, "
        "joined to BPS codes through region_crosswalk; also each regency's land area, computed in the "
        "equal-area projection.",
        used_for=["Regency outlines", "Regency area (density)"],
    )

    def fetch(self, force=False):
        api = json.loads(self.download(API, API_FILE, force=force).read_text(encoding="utf-8"))
        self.download(api["simplifiedGeometryGeoJSON"], GEOJSON_FILE, force=force)

    def _features(self):
        return load_geojson(self.raw_dir / GEOJSON_FILE)

    def process(self):
        by_name = load_interim("region_crosswalk")["by_shape_name"]
        regencies, dropped, seen = [], 0, set()
        for f in self._features():
            name = f["properties"]["shapeName"]
            if name not in by_name:
                raise ValueError(f"geoboundaries: shape {name!r} is not in region_crosswalk")
            seen.add(name)
            code = by_name[name]
            if code is None:
                dropped += 1
                continue
            geom = f["geometry"]
            regencies.append({"code": code, "shape_name": name, "area_km2": round(_area_km2(geom), 3),
                              "rings": geojson_rings(geom)})
        if seen != set(by_name) or len({r["code"] for r in regencies}) != len(regencies):
            raise ValueError(f"geoboundaries: shapes and crosswalk disagree (missing {sorted(set(by_name) - seen)})")
        print(f"    {len(regencies)} regencies, {dropped} non-regency shapes dropped")
        regencies.sort(key=lambda r: r["code"])
        return {"vintage": "geoBoundaries gbOpen IDN ADM2 (BPS/WFP/OCHA 2020)", "_files": [GEOJSON_FILE],
                "regencies": regencies}
