"""Education indicators per kab/kota: school participation 16–18, literacy 15+, internet use 5+ (committed CSVs)."""

from collections import Counter
from decimal import Decimal

from ..core.manual import ManualCsvSource
from ..core.source import SourceInfo
from ..core.store import load_interim

# Keys are the CSV stems (ruling R3). Mean/expected years of schooling come from bps_api (vars 415/417).
KEYS = ["aps_16_18", "melek_huruf", "internet"]


class Education(ManualCsvSource):
    info = SourceInfo(
        id="education",
        title="Indikator pendidikan per kabupaten/kota",
        publisher="Badan Pusat Statistik (BPS), kantor provinsi",
        homepage="https://webapi.bps.go.id/",
        license="Data terbuka BPS (wajib mencantumkan sumber)",
        description="Angka partisipasi sekolah usia 16–18 (APS), angka melek huruf usia 15+ (AMH), dan persentase "
        "penduduk usia 5+ yang mengakses internet dalam 3 bulan terakhir, per kabupaten/kota, dari tabel Susenas "
        "terbitan BPS provinsi: Statistik Kesejahteraan Rakyat Provinsi 2025 dan Statistik Pendidikan Provinsi "
        "(tools/extract/bps_publications.py), selain itu dari domain provinsi WebAPI (tools/extract/bps_province_tables.py). "
        "Persen di CSV, pecahan di interim.",
        used_for=["Lensa akses internet; APS 16–18 dan melek huruf di panel kab/kota"],
    )
    files = [f"{k}.csv" for k in KEYS]

    def process(self):
        regions = load_interim("bps_regions")
        regencies = {r["code"] for r in regions["regencies"]}
        known = regencies | {p["code"] for p in regions["provinces"]} | {"00"}
        out = {}
        for key in KEYS:
            rows = self.rows(f"{key}.csv")
            unknown = sorted({r["code"] for r in rows} - known)
            if unknown:
                raise ValueError(f"education: {key}.csv has unknown codes {unknown}")
            values, years = dict.fromkeys(sorted(regencies)), {}
            for r in rows:
                v = r["value"].strip()
                values[r["code"]] = None if v == "" else float(Decimal(v) / 100)  # percent -> fraction, null stays null
                if v:
                    years[r["code"]] = int(r["year"])
            year = Counter(y for c, y in years.items() if c in regencies).most_common(1)[0][0]
            n = sum(values[c] is not None for c in regencies)
            print(f"    {key:12} kab/kota with data: {n}/{len(regencies)} ({n / len(regencies):.0%}), year {year}")
            out[key] = {"year": year, "unit": "fraction", "values": values,
                        # rows from another year than `year` (a province table lagging behind), by code
                        "other_years": {c: y for c, y in sorted(years.items()) if y != year},
                        "title": self.meta(f"{key}.csv")["title"]}
        return {"indicators": out, "vintage": "Tabel Susenas provinsi BPS", "_files": self.files}
