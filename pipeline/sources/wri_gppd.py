import csv
import io
import zipfile

from ..core.source import Source, SourceInfo

URL = "https://wri-dataportal-prod.s3.amazonaws.com/manual/global_power_plant_database_v_1_3.zip"
ZIP_FILE = "global_power_plant_database_v_1_3.zip"
CSV_MEMBER = "global_power_plant_database.csv"
MAX_CSV_BYTES = 100_000_000  # the real CSV is ~12 MB; anything far bigger is refused
# Known coordinate errors in GPPD v1.3: gppd_idnr -> (lat, lon) used instead. The kab/kota then follows from the polygons.
# Kamojang (PLTP Kamojang 1-3 and 4): GPPD gives -6.4239, 107.4553 (Kab. Karawang, lowland ~80 km off); the Kamojang
# geothermal field and plant lie on the Kab. Bandung / Kab. Garut border, about 7°08'S 107°47'E (PGE Area Kamojang,
# Kec. Ibun; e.g. Wikipedia "Kamojang Geothermal Field").
COORD_FIX = {"WRI1000764": (-7.141, 107.787), "WRI1000765": (-7.141, 107.787)}


class WriGppd(Source):
    info = SourceInfo(
        id="wri_gppd",
        title="Global Power Plant Database v1.3, Indonesia",
        publisher="World Resources Institute (WRI)",
        homepage="https://datasets.wri.org/dataset/globalpowerplantdatabase",
        license="CC BY 4.0",
        description="Basis data terbuka pembangkit listrik dunia (v1.3, Juni 2021); hanya baris berkode negara IDN "
        "yang dipakai: nama, bahan bakar utama, kapasitas MW, koordinat, pemilik, dan tahun operasi. Koordinat yang "
        "keliru dikoreksi: PLTP Kamojang (GPPD -6,42; 107,46, di Karawang) dipindah ke lapangan panas bumi Kamojang, "
        "sekitar -7,14; 107,79 (perbatasan Kab. Bandung dan Kab. Garut).",
        used_for=["Pembangkit listrik di peta (sumber daya)"],
    )

    def fetch(self, force=False):
        self.download(URL, ZIP_FILE, force=force, expect_binary=True)

    def process(self):
        # Untrusted download: only the one CSV member is read, with a size cap; nothing is extracted or run.
        with zipfile.ZipFile(self.raw_dir / ZIP_FILE) as z:
            if z.getinfo(CSV_MEMBER).file_size > MAX_CSV_BYTES:
                raise ValueError(f"wri_gppd: {CSV_MEMBER} is unexpectedly large")
            text = io.TextIOWrapper(z.open(CSV_MEMBER), encoding="utf-8", newline="")
            rows = [r for r in csv.DictReader(text) if r["country"] == "IDN"]
        plants, skipped = [], 0
        for r in rows:
            try:
                mw, lat, lon = float(r["capacity_mw"]), float(r["latitude"]), float(r["longitude"])
            except ValueError:
                skipped += 1
                continue
            lat, lon = COORD_FIX.get(r["gppd_idnr"], (lat, lon))
            year = r["commissioning_year"].strip()
            plants.append({"id": r["gppd_idnr"], "name": " ".join(r["name"].split()), "fuel": r["primary_fuel"].lower(),
                           "mw": mw, "lat": lat, "lon": lon, "owner": " ".join(r["owner"].split()),
                           "year": int(float(year)) if year else None})
        print(f"    {len(plants)} Indonesian plants ({skipped} without capacity or coordinates skipped)")
        return {"vintage": "WRI GPPD v1.3 (2021)", "_files": [ZIP_FILE], "plants": plants}
