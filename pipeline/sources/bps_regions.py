import json

from ..core import env, fetch
from ..core.bps import BASE, BpsClient
from ..core.source import Source, SourceInfo
from ..core.store import load_interim_payload

# The regions are the row labels (vervar) of a kab/kota table, not the `domain` endpoints: those still list
# the pre-2022 structure (34 provinces, old Papua codes), and kabbyprov answers with other provinces' lists.
PATH = "list/model/data/lang/ind/domain/0000/var/621/th/125"  # poverty P0 by kab/kota, 2025
FILE = "var621_th125.json"
PROVINCE_NAMES = {"19": "Kepulauan Bangka Belitung", "31": "DKI Jakarta", "34": "DI Yogyakarta"}


class BpsRegions(Source):
    info = SourceInfo(
        id="bps_regions",
        title="Kode provinsi dan kabupaten/kota BPS",
        publisher="Badan Pusat Statistik (BPS)",
        homepage="https://webapi.bps.go.id/",
        license="Data terbuka BPS (wajib mencantumkan sumber)",
        description="38 provinsi dan 514 kabupaten/kota dengan kode BPS terkini (setelah pemekaran Papua 2022), "
        "diambil dari label baris tabel BPS 621 (2025).",
        used_for=["Kode dan nama wilayah"],
    )

    @staticmethod
    def _keep_committed():
        """The committed interim when there is no key (so a fresh clone still builds), as in BpsApi."""
        if env.get("BPS_API_KEY"):
            return None
        try:
            payload = load_interim_payload("bps_regions")
        except FileNotFoundError:
            raise RuntimeError("bps_regions: BPS_API_KEY is not set and data/interim/bps_regions.json is missing") from None
        print("    NOTE: BPS_API_KEY not set; keeping the committed data/interim/bps_regions.json")
        return payload

    def fetch(self, force=False):
        if (self.raw_dir / FILE).exists() and not force:
            return
        if self._keep_committed():
            return
        if self.offline:
            raise fetch.OfflineError(f"--offline: {self.id}/{FILE} is not cached")
        body = BpsClient(env.get("BPS_API_KEY")).get(PATH)
        n = len(body.get("vervar", []))
        if n != 552:  # 38 provinces + 514 kab/kota
            raise RuntimeError(f"bps_regions: expected 552 row labels, got {n}")
        url = f"{BASE}{PATH}/key/<KEY>/"
        print(f"    ↓ {url}")
        fetch.record(self.id, FILE, json.dumps(body, ensure_ascii=False).encode(), url)

    def process(self):
        kept = self._keep_committed()
        if kept:
            return {**kept["data"], "vintage": kept["vintage"], "_files": kept.get("files", [])}
        vervar = json.loads((self.raw_dir / FILE).read_text(encoding="utf-8"))["vervar"]
        provinces, regencies = [], []
        for v in vervar:
            code = f"{v['val']:04d}"
            if code.endswith("00"):
                p = code[:2]
                name = v["label"].replace("<b>", "").replace("</b>", "").strip().title()
                provinces.append({"code": p, "name": PROVINCE_NAMES.get(p, name)})
            else:
                # Code, not name, decides the kind: 6302 is Kabupaten Kotabaru, labelled "Kota Baru".
                kind = "kota" if int(code[2:]) >= 71 else "kabupaten"
                regencies.append({"code": code, "name": v["label"].strip(), "province": code[:2], "kind": kind})
        assert len(provinces) == 38 and len(regencies) == 514, (len(provinces), len(regencies))
        assert {r["province"] for r in regencies} == {p["code"] for p in provinces}
        print(f"    {len(provinces)} provinces, {len(regencies)} kab/kota")
        return {"vintage": "BPS tabel 621 (2025), label baris", "_files": [FILE],
                "provinces": provinces, "regencies": regencies}
