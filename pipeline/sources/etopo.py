import csv

from ..core.source import Source, SourceInfo

# ETOPO1 (1 arc-minute) via NOAA ERDDAP, sampled every 3rd point (~5.6 km, about 20 samples per 15 km hex,
# like usaciv's 5th point per 25 km hex). The window covers the whole hex grid including its 200 km margin:
# the grid's corner hexes, MapProjection.inverse'd, span 93.08-143.23 E and 13.02 S-8.03 N, rounded outward
# (the world builder asserts the grid still fits). etopo180 latitude is ascending, so the request goes south to north.
STRIDE = 3
LAT, LON = (-14, 9), (93, 144)
URL = (
    "https://coastwatch.pfeg.noaa.gov/erddap/griddap/etopo180.csv"
    f"?altitude%5B({LAT[0]}):{STRIDE}:({LAT[1]})%5D%5B({LON[0]}):{STRIDE}:({LON[1]})%5D"
)
FILE = f"etopo_lat{LAT[0]}_{LAT[1]}_lon{LON[0]}_{LON[1]}_stride{STRIDE}.csv"


class Etopo(Source):
    info = SourceInfo(
        id="etopo",
        title="Model relief global ETOPO1",
        publisher="NOAA National Centers for Environmental Information (lewat ERDDAP)",
        homepage="https://www.ncei.noaa.gov/products/etopo-global-relief-model",
        license="Domain publik (karya Pemerintah A.S.)",
        description="Ketinggian daratan dan kedalaman laut, sampel tiap ~5,6 km. Relief tiap heksagon (datar, bukit, "
        "pegunungan, puncak) berasal dari rata-rata dan kekasaran (simpangan baku) sampel daratan di dalamnya.",
        used_for=["Relief (bukit, pegunungan)", "Bayangan bukit", "Kedalaman laut"],
    )

    def fetch(self, force=False):
        self.download(URL, FILE, force=force)

    def process(self):
        lat, lon, alt = [], [], []
        with open(self.raw_dir / FILE, newline="") as f:
            rows = csv.reader(f)
            next(rows), next(rows)  # header + units
            for la, lo, al in rows:
                if al == "NaN":
                    continue
                lat.append(round(float(la), 4))
                lon.append(round(float(lo), 4))
                alt.append(int(float(al)))
        return {
            "vintage": "ETOPO1, 1 menit busur, sampel tiap ~5,6 km",
            "_files": [FILE],
            "lat": lat,
            "lon": lon,
            "alt": alt,
        }
