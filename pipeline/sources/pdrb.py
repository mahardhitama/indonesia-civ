import json
from decimal import Decimal

from ..core import env, fetch
from ..core.bps import BASE, BpsClient, parse_value
from ..core.manual import ManualCsvSource
from ..core.source import SourceInfo
from ..core.store import load_interim, load_interim_payload

YEARS = [2024, 2025]
BASES = ("adhb", "adhk")
COLS = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "MN", "O", "P", "Q", "RSTU"]
# Province rows: BPS WebAPI domain 0000, "[Seri 2010] PDRB Triwulanan Atas Dasar Harga Berlaku/Konstan Menurut
# Lapangan Usaha di Provinsi Seluruh Indonesia" (Milyar Rupiah), annual column (turtahun "Tahunan").
PROVINCE_VARS = {"adhb": 2268, "adhk": 2267}
TITLE = "Menurut Lapangan Usaha di Provinsi"
ANNUAL = "Tahunan"
DOMAIN = "list/model/{what}/lang/ind/domain/0000/var/{var}"
# Turvar label prefix -> column; the API groups categories exactly as the books (M,N and R,S,T,U together).
TURVAR = {**{c: c for c in COLS if len(c) == 1}, "M,N": "MN", "R,S,T,U": "RSTU", "Produk Domestik Regional Bruto": "total"}


def parse_province_table(body, var):
    """One var 2267/2268 year table -> {province code: {col: rupiah | None}} (annual values only)."""
    label = body["var"][0]["label"]
    if TITLE.lower() not in label.lower():
        raise RuntimeError(f"pdrb: var {var} title is {label!r}, expected it to contain {TITLE!r}")
    th = body["tahun"][0]["val"]
    tt = next(t["val"] for t in body["turtahun"] if t["label"].strip() == ANNUAL)
    cols = {}
    for t in body["turvar"]:
        lab = t["label"].strip()
        key = lab if lab in TURVAR else lab.split(" ", 1)[0]
        if key not in TURVAR:
            raise RuntimeError(f"pdrb: var {var}: unexpected category {lab!r}")
        cols[TURVAR[key]] = t["val"]
    dc = body.get("datacontent") or {}
    out = {}
    for v in body["vervar"]:
        row = {}
        for c in COLS + ["total"]:
            x = parse_value(dc.get(f"{v['val']}{var}{cols[c]}{th}{tt}")) if c in cols else None
            row[c] = None if x is None else int(Decimal(str(x)) * 1_000_000_000)  # Milyar Rupiah -> rupiah
        out[f"{v['val']:02d}"] = row
    return out


class Pdrb(ManualCsvSource):
    info = SourceInfo(
        id="pdrb",
        title="PDRB menurut lapangan usaha per kabupaten/kota dan provinsi",
        publisher="Badan Pusat Statistik (BPS)",
        homepage="https://www.bps.go.id/",
        license="Data terbuka BPS (wajib mencantumkan sumber)",
        description="Produk domestik regional bruto menurut 17 kategori KBLI 2020 seperti dikelompokkan BPS (A..L, M+N, "
        "O, P, Q, R+S+T+U) beserta totalnya, atas dasar harga berlaku (ADHB) dan harga konstan 2010 (ADHK). "
        "Kabupaten/kota: buku BPS Tinjauan Regional Berdasarkan PDRB Kabupaten/Kota 2021–2025 (Buku 1–5), diekstrak "
        "ke CSV dengan tools/extract/pdrb_kabkota.py. Provinsi: BPS WebAPI var 2268 (ADHB) / 2267 (ADHK), tahunan. "
        "Di sana tidak ada baris nasional.",
        used_for=["Hasil kab/kota: pangan, produksi, emas, sains, budaya", "Total provinsi"],
    )
    files = [f"pdrb_{b}_{y}.csv" for y in YEARS for b in BASES]

    def _api_name(self, base, year):
        return f"var{PROVINCE_VARS[base]}_{year}.json"

    def fetch(self, force=False, client=None):
        super().fetch(force)
        todo = [(b, y) for b in BASES for y in YEARS if force or not (self.raw_dir / self._api_name(b, y)).exists()]
        if not todo or self.offline:
            return
        if client is None:
            key = env.get("BPS_API_KEY")
            if not key:
                print("    NOTE: BPS_API_KEY not set; province rows come from the committed data/interim/pdrb.json")
                return
            client = BpsClient(key)
        for base in sorted({b for b, _ in todo}):
            var = PROVINCE_VARS[base]
            ths = {t["th"]: t["th_id"] for t in client.get(DOMAIN.format(what="th", var=var))["data"][1]}
            for b, y in todo:
                if b != base:
                    continue
                path = DOMAIN.format(what="data", var=var) + f"/th/{ths[str(y)]}"
                body = client.get(path)
                parse_province_table(body, var)  # title and layout check before caching
                print(f"    ↓ {BASE}{path}/key/<KEY>/")
                fetch.record(self.id, self._api_name(b, y), json.dumps(body, ensure_ascii=False).encode(),
                             f"{BASE}{path}/key/<KEY>/")

    def _provinces(self, base, year, committed):
        f = self.raw_dir / self._api_name(base, year)
        if f.exists():
            return parse_province_table(json.loads(f.read_text(encoding="utf-8")), PROVINCE_VARS[base]), f.name
        if committed is None:
            raise FileNotFoundError(f"pdrb: no {f.name} and no committed data/interim/pdrb.json – run fetch with BPS_API_KEY")
        rows = committed["data"][base][str(year)]
        return {c: r for c, r in rows.items() if len(c) == 2 and c != "00"}, None

    def process(self):
        regions = load_interim("bps_regions")
        known = {r["code"] for r in regions["regencies"]}
        provinces = {p["code"] for p in regions["provinces"]}
        try:
            committed = load_interim_payload("pdrb")
        except FileNotFoundError:
            committed = None
        out, used = {"years": YEARS, **{b: {} for b in BASES}}, list(self.files)
        for y in YEARS:
            for b in BASES:
                file = f"pdrb_{b}_{y}.csv"
                # CSV is rupiah millions as published (converted from the books' billions); empty = no data.
                rows = {
                    r["code"]: {c: None if r[c].strip() == "" else int(Decimal(r[c]) * 1_000_000) for c in COLS + ["total"]}
                    for r in self.rows(file)
                }
                if set(rows) != known:
                    raise ValueError(f"pdrb: {file} codes not the 514 kab/kota (missing {sorted(known - set(rows))}, "
                                     f"unknown {sorted(set(rows) - known)})")
                prov, raw = self._provinces(b, y, committed)
                if set(prov) != provinces:
                    raise ValueError(f"pdrb: province rows {b} {y} not the 38 provinces: {sorted(set(prov) ^ provinces)}")
                used += [raw] if raw else []
                rows.update(prov)
                rows["00"] = {c: None for c in COLS + ["total"]}  # not published by var 2267/2268; never a sum
                out[b][str(y)] = rows
        return {**out, "vintage": "BPS, Tinjauan Regional Berdasarkan PDRB Kabupaten/Kota 2021–2025 dan WebAPI var "
                "2267/2268 (2024 angka sementara, 2025 angka sangat sementara)", "_files": used}
