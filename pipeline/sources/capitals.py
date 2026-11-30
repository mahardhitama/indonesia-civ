"""Province capitals: the kab/kota holding each province's official capital (committed CSV)."""

from ..core.manual import ManualCsvSource
from ..core.source import SourceInfo
from ..core.store import load_interim

FILE = "ibukota_provinsi.csv"


class Capitals(ManualCsvSource):
    info = SourceInfo(
        id="capitals",
        title="Ibu kota provinsi",
        publisher="Disusun manual dari undang-undang pembentukan provinsi dan Wikipedia",
        homepage="https://id.wikipedia.org/wiki/Daftar_ibu_kota_provinsi_di_Indonesia",
        license="Wikipedia CC BY-SA 4.0; undang-undang (domain publik)",
        description="Satu kabupaten/kota per provinsi (38): wilayah yang memuat ibu kota provinsi resmi, mis. "
        "Banjarbaru (UU 8/2022), Tanjung Selor di Kabupaten Bulungan, Sofifi di Kota Tidore Kepulauan, Wamena di "
        "Kabupaten Jayawijaya. DKI Jakarta tidak punya ibu kota de jure; dipakai Jakarta Pusat.",
        used_for=["Penanda ibu kota provinsi di peta dan panel kab/kota"],
    )
    files = [FILE]

    def process(self):
        regions = load_interim("bps_regions")
        provinces = {p["code"] for p in regions["provinces"]}
        regencies = {r["code"] for r in regions["regencies"]}
        rows = self.rows(FILE)
        out = {r["province_code"]: r["kabkota_code"] for r in rows}
        bad = [r["kabkota_code"] for r in rows
               if r["kabkota_code"] not in regencies or r["kabkota_code"][:2] != r["province_code"]]
        if len(rows) != len(out) or set(out) != provinces or bad:
            raise ValueError(f"capitals: need exactly one row per province, each a kab/kota of that province "
                             f"(rows {len(rows)}, missing {sorted(provinces - set(out))}, "
                             f"unknown {sorted(set(out) - provinces)}, bad codes {bad})")
        return {"_files": self.files, "capitals": out}
