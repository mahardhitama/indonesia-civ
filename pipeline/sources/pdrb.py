from decimal import Decimal

from ..core.manual import ManualCsvSource
from ..core.source import SourceInfo
from ..core.store import load_interim

YEARS = [2024, 2025]
BASES = ("adhb", "adhk")
COLS = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "MN", "O", "P", "Q", "RSTU"]


class Pdrb(ManualCsvSource):
    info = SourceInfo(
        id="pdrb",
        title="PDRB (GRDP) by business field per kabupaten/kota",
        publisher="Badan Pusat Statistik (BPS)",
        homepage="https://www.bps.go.id/",
        license="BPS open data (attribution)",
        description="Gross regional domestic product per kabupaten/kota by the 17 KBLI 2020 categories as BPS groups "
        "them (A..L, M+N, O, P, Q, R+S+T+U) plus the total, at current (ADHB) and 2010 constant (ADHK) prices, "
        "from the BPS books Tinjauan Regional Berdasarkan PDRB Kabupaten/Kota 2021–2025 (Buku 1–5), extracted to "
        "committed CSVs with tools/extract/pdrb_kabkota.py.",
        used_for=["City yields: food, production, gold, science, culture"],
    )
    files = [f"pdrb_{b}_{y}.csv" for y in YEARS for b in BASES]

    def process(self):
        regions = load_interim("bps_regions")
        known = {r["code"] for r in regions["regencies"]}
        out = {"years": YEARS, **{b: {} for b in BASES}}
        for y in YEARS:
            for b in BASES:
                file = f"pdrb_{b}_{y}.csv"
                # CSV is rupiah millions as published (converted from the books' billions); empty = no data.
                rows = {
                    r["code"]: {c: None if r[c].strip() == "" else int(Decimal(r[c]) * 1_000_000) for c in COLS + ["total"]}
                    for r in self.rows(file)
                }
                kab = {c for c in rows if len(c) == 4}
                if kab != known or set(rows) - kab:
                    raise ValueError(f"pdrb: {file} codes not the 514 kab/kota (missing {sorted(known - kab)}, "
                                     f"unknown {sorted(set(rows) - known)})")
                out[b][str(y)] = rows
        return {**out, "vintage": "BPS, Tinjauan Regional Berdasarkan PDRB Kabupaten/Kota 2021–2025 (2024 preliminary, "
                "2025 very preliminary)", "_files": self.files}
