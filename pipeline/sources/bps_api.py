"""BPS WebAPI indicators by kabupaten/kota (domain 0000): HDI, poverty, unemployment, schooling, population."""

import json
import re
from datetime import date

from ..core import env, fetch
from ..core.bps import BASE, BpsClient, parse_value
from ..core.source import Source, SourceInfo
from ..core.store import load_interim, load_interim_payload

DOMAIN = "list/model/{what}/lang/ind/domain/0000/var/{var}"
YEARS = 3
NATIONAL = 9999  # BPS row code of "INDONESIA"
# mode: "single" = one series (`pick` = turvar label, default the only one); "sum" = sum of all turvars except
# TOTAL, null unless every one is present; "fields" = one value per turvar, kept as a dict.
# ipm is var 2205 ("[Metode Baru] IPM (UHH Hasil Long Form SP2020)", 2020-2026), not the planned var 7 (old method,
# stops at 2013) nor var 413 (UHH before the SP2020 revision: national 2024 = 74.20, headline is 75.02).
INDICATORS = {
    "ipm": dict(var=2205, title="Hasil Long Form SP2020", unit="index", mode="single"),
    "poverty_pct": dict(var=621, title="Persentase Penduduk Miskin", unit="Persen", mode="single"),
    "tpt": dict(var=2824, title="Tingkat Pengangguran Terbuka", unit="Persen", mode="single", pick="Jumlah"),
    "workers_by_field": dict(var=2825, title="Lapangan Usaha", unit="Orang", mode="fields"),
    "population": dict(var=2790, title="Kelompok Umur", unit="Orang", mode="sum"),
    "rls": dict(var=415, title="Rata-rata Lama Sekolah", unit="Tahun", mode="single"),
    "hls": dict(var=417, title="Harapan Lama Sekolah", unit="Tahun", mode="single"),
}

# National rows the kab/kota table lacks, from BPS's own national table (never a sum of kab/kota or provinces).
# P0: var 621 has no "INDONESIA" row; var 184 "Persentase Penduduk Miskin (P0) Menurut Daerah", row Kota+Desa, March
# (the Susenas round of the kab/kota figures).
NATIONAL_ROWS = {"poverty_pct": dict(var=184, title="Persentase Penduduk Miskin (P0) Menurut Daerah", row="Kota+Desa",
                                     turtahun="Semester 1 (Maret)")}


def check_title(body, ind):
    label = " ".join(((body.get("var") or [{}])[0].get("label") or "").split())
    if ind["title"].lower() not in label.lower():
        raise RuntimeError(f"bps_api: var {ind['var']} title is {label!r}, expected it to contain {ind['title']!r}")
    return label


def _code(val, old_codes, regencies):
    """BPS row val → interim code: '00' national, 2-digit province, 4-digit kab/kota (old Papua codes remapped)."""
    if val == NATIONAL:
        return "00", False
    c = f"{val:04d}"
    if c.endswith("00"):
        return c[:2], False
    if c not in regencies and c in old_codes:
        return old_codes[c], True
    return c, False


def parse_var_table(body, ind, regions, old_codes):
    """One BPS var-table response → {"title", "unit", "years": {year: {code: value | None}}}.

    datacontent keys are vervar+var+turvar+tahun+turtahun, decoded with the response's own lists.
    """
    title = check_title(body, ind)
    regencies = {r["code"] for r in regions["regencies"]}
    provinces = {p["code"] for p in regions["provinces"]}
    var, tt = ind["var"], (body.get("turtahun") or [{"val": 0}])[0]["val"]
    turvar = body["turvar"]
    if ind["mode"] == "single":
        pick = [t for t in turvar if t["label"].strip() == ind["pick"]] if "pick" in ind else turvar
        if len(pick) != 1:
            raise RuntimeError(f"bps_api: var {var}: expected one turvar, got {[t['label'] for t in turvar]}")
    else:
        pick = [t for t in turvar if t["label"].strip().upper() != "TOTAL"]
    dc = body.get("datacontent") or {}
    years = {}
    for y in body["tahun"]:
        rows = years.setdefault(y["label"], {})
        for v in body["vervar"]:
            code, remapped = _code(v["val"], old_codes, regencies)
            if code not in regencies and code not in provinces and code != "00":
                continue  # not a current region (stale pre-2022 codes beyond the Papua remap)
            vals = [parse_value(dc.get(f"{v['val']}{var}{t['val']}{y['val']}{tt}")) for t in pick]
            if ind["mode"] == "single":
                val = vals[0]
            elif ind["mode"] == "sum":
                val = None if any(x is None for x in vals) else int(round(sum(vals)))
            else:
                val = None if all(x is None for x in vals) else {t["label"].strip(): None if x is None else int(x) for t, x in zip(pick, vals)}
            # Current code wins when both have values; a null never replaces a value, in either row order.
            if rows.get(code) is None if remapped else (val is not None or rows.get(code) is None):
                rows[code] = val
    return {"title": title, "unit": ind["unit"], "years": years}


def parse_national_row(body, nat):
    """One national var table → {year label: value | None} for the `row` / `turtahun` cell."""
    check_title(body, nat)
    row = next(v["val"] for v in body["vervar"] if v["label"].strip() == nat["row"])
    tt = next(t["val"] for t in body["turtahun"] if t["label"].strip() == nat["turtahun"])
    tv = body["turvar"][0]["val"]
    dc = body.get("datacontent") or {}
    return {y["label"]: parse_value(dc.get(f"{row}{nat['var']}{tv}{y['val']}{tt}")) for y in body["tahun"]}


class BpsApi(Source):
    info = SourceInfo(
        id="bps_api",
        title="Indikator BPS WebAPI per kabupaten/kota",
        publisher="Badan Pusat Statistik (BPS)",
        homepage="https://webapi.bps.go.id/",
        license="Data terbuka BPS (wajib mencantumkan sumber)",
        description="Indeks Pembangunan Manusia, kemiskinan, tingkat pengangguran terbuka, pekerja menurut lapangan "
        "usaha, penduduk menurut kelompok umur, rata-rata dan harapan lama sekolah, per kabupaten/kota (ditambah baris "
        "provinsi dan nasional), 3 tahun terakhir dari setiap tabel BPS.",
        used_for=["Hasil kab/kota dan statistik panel"],
    )

    def _files(self, var):
        return sorted(self.raw_dir.glob(f"var{var}_th*.json"), key=lambda p: int(re.search(r"_th(\d+)", p.name)[1]))

    @staticmethod
    def _keep_committed():
        """The committed interim when there is no key (so the pipeline still runs for contributors)."""
        if env.get("BPS_API_KEY"):
            return None
        try:
            payload = load_interim_payload("bps_api")
        except FileNotFoundError:
            raise RuntimeError("bps_api: BPS_API_KEY is not set and data/interim/bps_api.json is missing") from None
        print("    NOTE: BPS_API_KEY not set; keeping the committed data/interim/bps_api.json")
        return payload

    def _list_years(self, client, var):
        ths, page = [], 1
        while True:
            d = client.get(DOMAIN.format(what="th", var=var) + f"/page/{page}")["data"]
            ths += [t["th_id"] for t in d[1]]
            if page >= d[0]["pages"]:
                return sorted(ths, reverse=True)
            page += 1

    def fetch(self, force=False, client=None):
        if client is None:
            if self._keep_committed():
                return
            client = None if self.offline else BpsClient(env.get("BPS_API_KEY"))
        for key, ind in INDICATORS.items():
            have = self._files(ind["var"])
            if self.offline:
                if len(have) < YEARS:
                    raise fetch.OfflineError(f"--offline: {self.id} var {ind['var']} ({key}) is not cached")
                continue
            got = 0
            for th in self._list_years(client, ind["var"]):
                if got == YEARS:
                    break
                name = f"var{ind['var']}_th{th}.json"
                if (self.raw_dir / name).exists() and not force:
                    got += 1
                    continue
                path = DOMAIN.format(what="data", var=ind["var"]) + f"/th/{th}"
                body = client.get(path)
                check_title(body, ind)
                if not body.get("datacontent"):
                    continue  # listed but unpublished year
                print(f"    ↓ {BASE}{path}/key/<KEY>/")
                fetch.record(self.id, name, json.dumps(body, ensure_ascii=False).encode(), f"{BASE}{path}/key/<KEY>/")
                got += 1
        for key, nat in NATIONAL_ROWS.items():  # the same years (th ids) as the kab/kota table
            if key not in INDICATORS:
                continue
            for f in self._files(INDICATORS[key]["var"])[-YEARS:]:
                name = f.name.replace(f"var{INDICATORS[key]['var']}_", f"var{nat['var']}_")
                if (self.raw_dir / name).exists() and not force:
                    continue
                if self.offline:
                    raise fetch.OfflineError(f"--offline: {self.id} {name} (national {key}) is not cached")
                th = re.search(r"_th(\d+)", name)[1]
                path = DOMAIN.format(what="data", var=nat["var"]) + f"/th/{th}"
                body = client.get(path)
                parse_national_row(body, nat)
                print(f"    ↓ {BASE}{path}/key/<KEY>/")
                fetch.record(self.id, name, json.dumps(body, ensure_ascii=False).encode(), f"{BASE}{path}/key/<KEY>/")

    def process(self):
        kept = self._keep_committed()
        if kept:
            return {**kept["data"], "vintage": kept["vintage"], "_files": kept.get("files", [])}
        regions = load_interim("bps_regions")
        old_codes = load_interim("region_crosswalk")["old_codes"]
        out, used, regencies = {}, [], {r["code"] for r in regions["regencies"]}
        for key, ind in INDICATORS.items():
            files = self._files(ind["var"])[-YEARS:]
            if not files:
                raise FileNotFoundError(f"bps_api: no raw tables for {key} (var {ind['var']}) – run fetch")
            years, title = {}, None
            for f in files:
                t = parse_var_table(json.loads(f.read_text(encoding="utf-8")), ind, regions, old_codes)
                title = t["title"]
                years.update(t["years"])
                used.append(f.name)
            if key in NATIONAL_ROWS:
                nat = NATIONAL_ROWS[key]
                for f in files:
                    nf = self.raw_dir / f.name.replace(f"var{ind['var']}_", f"var{nat['var']}_")
                    if not nf.exists():
                        raise FileNotFoundError(f"bps_api: no {nf.name} (national {key}) – run fetch")
                    for y, v in parse_national_row(json.loads(nf.read_text(encoding="utf-8")), nat).items():
                        if y in years and years[y].get("00") is None:
                            years[y]["00"] = v
                    used.append(nf.name)
            out[key] = {"var_id": ind["var"], "title": title, "unit": ind["unit"], "years": dict(sorted(years.items()))}
            cov = {y: sum(c in regencies and v is not None for c, v in rows.items()) for y, rows in out[key]["years"].items()}
            print(f"    {key:17} kab/kota with data (of {len(regencies)}): " + ", ".join(f"{y}: {n}" for y, n in cov.items()))
        retrieved = max((m["retrieved"] for m in fetch.read_manifest(self.id).values()), default=date.today().isoformat())
        return {"indicators": out, "vintage": f"BPS WebAPI, diambil {retrieved[:10]}", "_files": used}
