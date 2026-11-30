import json

from ..core import env, fetch
from ..core.bps import BASE, BpsClient
from ..core.source import Source, SourceInfo

# The regions are the row labels (vervar) of a kab/kota table, not the `domain` endpoints: those still list
# the pre-2022 structure (34 provinces, old Papua codes), and kabbyprov answers with other provinces' lists.
PATH = "list/model/data/lang/ind/domain/0000/var/621/th/125"  # poverty P0 by kab/kota, 2025
FILE = "var621_th125.json"
PROVINCE_NAMES = {"19": "Kepulauan Bangka Belitung", "31": "DKI Jakarta", "34": "DI Yogyakarta"}


class BpsRegions(Source):
    info = SourceInfo(
        id="bps_regions",
        title="BPS province and regency (kabupaten/kota) codes",
        publisher="Badan Pusat Statistik (BPS)",
        homepage="https://webapi.bps.go.id/",
        license="BPS open data (attribution)",
        description="The 38 provinces and 514 kabupaten/kota with their current BPS codes (after the 2022 Papua "
        "split), taken from the row labels of BPS table 621 (2025).",
        used_for=["Region codes and names"],
    )

    def fetch(self, force=False):
        if (self.raw_dir / FILE).exists() and not force:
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
        return {"vintage": "BPS table 621 (2025) row labels", "_files": [FILE],
                "provinces": provinces, "regencies": regencies}
