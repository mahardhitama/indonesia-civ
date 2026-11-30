"""Minimum wage per kab/kota: the kab/kota UMK where one is decreed, else the provincial UMP (committed CSV)."""

from decimal import Decimal

from ..core.manual import ManualCsvSource
from ..core.source import SourceInfo
from ..core.store import load_interim

YEAR = 2026


def _rupiah(s):
    d = Decimal(s)
    return int(d) if d == int(d) else float(d)  # keep decreed cents (e.g. Rp2.446.880,68)


class Wages(ManualCsvSource):
    info = SourceInfo(
        id="wages",
        title=f"Minimum wages {YEAR} by kabupaten/kota",
        publisher="Governors' decrees (Keputusan Gubernur); Kementerian Ketenagakerjaan; BPS",
        homepage="https://jdih.kemnaker.go.id/",
        license="Public decrees / BPS open data (attribution)",
        description=f"Monthly minimum wage {YEAR}: the kabupaten/kota minimum wage (UMK) where the governor set one, "
        "otherwise the provincial minimum wage (UMP), labelled as such. Sources per province in the CSV sidecar.",
        used_for=["City panel: minimum wage"],
    )
    files = [f"upah_minimum_{YEAR}.csv"]

    def process(self):
        regencies = {r["code"] for r in load_interim("bps_regions")["regencies"]}
        rows = self.rows(self.files[0])
        codes = [r["code"] for r in rows]
        if len(codes) != len(set(codes)) or set(codes) != regencies:
            raise ValueError(f"wages: codes not the {len(regencies)} kab/kota (missing {sorted(regencies - set(codes))}, "
                             f"unknown {sorted(set(codes) - regencies)})")
        values = {}
        for r in rows:
            umk = r["umk"].strip()
            if not r["ump"].strip() or not r["decree"].strip():
                raise ValueError(f"wages: {r['code']} has no UMP or decree")
            values[r["code"]] = {"amount": _rupiah(umk or r["ump"]), "kind": "UMK" if umk else "UMP", "decree": r["decree"]}
        n = sum(v["kind"] == "UMK" for v in values.values())
        print(f"    wages {YEAR}: {len(values)}/{len(regencies)} kab/kota, {n} UMK, {len(values) - n} UMP fallback")
        return {"year": YEAR, "values": dict(sorted(values.items())), "vintage": f"Minimum wages {YEAR}", "_files": self.files}
