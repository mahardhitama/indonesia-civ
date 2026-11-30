"""BPS API indicators: decoding var tables, null handling, Papua remap, fetch + no-key behaviour."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pipeline.core import fetch
from pipeline.sources import bps_api
from pipeline.sources.bps_api import INDICATORS, BpsApi, parse_var_table

FIX = Path(__file__).parent / "fixtures"
BODY = json.loads((FIX / "bps_var_621.json").read_text())
REGIONS = json.loads((FIX / "bps_regions.json").read_text())["data"]
OLD = {"9171": "9271"}
# var 184 shape: rows Kota / Desa / Kota+Desa, one turvar, semesters as turtahun.
NAT_BODY = {"var": [{"val": 184, "label": "Persentase Penduduk Miskin (P0) Menurut Daerah"}],
            "vervar": [{"val": 1, "label": "Kota"}, {"val": 3, "label": "Kota+Desa"}],
            "turvar": [{"val": "0", "label": "Tidak ada"}], "tahun": [{"val": 125, "label": "2025"}],
            "turtahun": [{"val": 61, "label": "Semester 1 (Maret)"}, {"val": 62, "label": "Semester 2 (September)"}],
            "datacontent": {"1184012561": 6.73, "3184012561": 8.47, "3184012562": 8.25}}


def parse(body=BODY, key="poverty_pct"):
    return parse_var_table(body, INDICATORS[key], REGIONS, OLD)


class ParseTest(unittest.TestCase):
    def test_parse_var_table(self):
        out = parse()
        self.assertEqual(out["years"]["2024"]["3578"], 4.12)
        self.assertEqual(out["unit"], "Persen")
        self.assertEqual(out["years"]["2024"]["35"], 3.5)  # province row, 2-digit code
        self.assertEqual(out["years"]["2024"]["00"], 9.03)  # national row

    def test_dash_is_null(self):
        self.assertIsNone(parse()["years"]["2024"]["3571"])

    def test_old_papua_code_remapped(self):
        y = parse()["years"]["2024"]
        self.assertEqual(y["9271"], 10.35)
        self.assertNotIn("9171", y)

    def test_remap_never_overwrites_current_code(self):
        b = copy.deepcopy(BODY)
        b["vervar"].append({"val": 9271, "label": "Kota Sorong"})
        b["datacontent"]["927162101240"] = 11.0
        self.assertEqual(parse(b)["years"]["2024"]["9271"], 11.0)

    def test_remap_keeps_old_value_when_current_row_is_null_or_missing(self):
        for current in ("-", None):  # current row after the old one in vervar
            b = copy.deepcopy(BODY)
            b["vervar"].append({"val": 9271, "label": "Kota Sorong"})
            if current:
                b["datacontent"]["927162101240"] = current
            self.assertEqual(parse(b)["years"]["2024"]["9271"], 10.35)

    def test_national_row_is_kota_desa_march(self):
        self.assertEqual(bps_api.parse_national_row(NAT_BODY, bps_api.NATIONAL_ROWS["poverty_pct"]), {"2025": 8.47})

    def test_title_mismatch_raises(self):
        b = copy.deepcopy(BODY)
        b["var"][0]["label"] = "Something Else Entirely"
        with self.assertRaisesRegex(RuntimeError, "title"):
            parse(b)

    def _table(self, var, labels, cells, unit=None):
        """Body for 3578 with one turvar per label; cells = {turvar index: value}."""
        tv = [{"val": 10 + i, "label": l} for i, l in enumerate(labels)]
        return {"var": [{"val": var, "label": "Jumlah Penduduk menurut Kabupaten/Kota dan Kelompok Umur", "unit": unit}],
                "turvar": tv, "vervar": [{"val": 3578, "label": "Kota Surabaya"}], "tahun": [{"val": 126, "label": "2026"}],
                "turtahun": [{"val": 0}], "datacontent": {f"3578{var}{10 + i}1260": v for i, v in cells.items()}}

    def test_population_sums_all_groups_else_null(self):
        labels = ["TOTAL", "0-4", "5-9"]
        full = self._table(2790, labels, {0: 30, 1: 10, 2: 20})
        self.assertEqual(parse(full, "population")["years"]["2026"]["3578"], 30)
        part = self._table(2790, labels, {0: 30, 1: 10})
        self.assertIsNone(parse(part, "population")["years"]["2026"]["3578"])
        dash = self._table(2790, labels, {0: 30, 1: 10, 2: "-"})
        self.assertIsNone(parse(dash, "population")["years"]["2026"]["3578"])

    def test_tpt_picks_total_both_sexes(self):
        b = self._table(2824, ["Laki-Laki", "Perempuan", "Jumlah "], {0: 4.0, 1: 7.0, 2: 5.5})
        b["var"][0]["label"] = "Tingkat Pengangguran Terbuka menurut Jenis Kelamin dan Kabupaten/Kota "
        self.assertEqual(parse(b, "tpt")["years"]["2026"]["3578"], 5.5)


def fake_client(tables):
    """tables: {var: {th: body}}; years listed newest first, 2 per page."""
    class C:
        calls = []

        def get(self, path):
            C.calls.append(path)
            p = path.split("/")
            var = int(p[p.index("var") + 1])
            if "/th/lang" in path or path.startswith("list/model/th/"):
                ths = sorted(tables[var], reverse=True)
                page = int(p[p.index("page") + 1])
                chunk = ths[(page - 1) * 2: page * 2]
                return {"data": [{"page": page, "pages": -(-len(ths) // 2)}, [{"th_id": t} for t in chunk]]}
            return tables[var][int(p[p.index("th") + 1])]
    return C()


class FetchTest(unittest.TestCase):
    def test_latest_three_non_empty_years_recorded_without_key(self):
        empty = {**BODY, "datacontent": {}}
        tables = {621: {120: BODY, 121: BODY, 122: BODY, 123: BODY, 124: empty},
                  184: {th: NAT_BODY for th in (120, 121, 122, 123, 124)}}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(fetch, "RAW", Path(tmp)), \
                mock.patch.object(BpsApi, "raw_dir", Path(tmp) / "bps_api"), \
                mock.patch.dict(INDICATORS, {"poverty_pct": INDICATORS["poverty_pct"]}, clear=True):
            src = BpsApi()
            src.fetch(client=fake_client(tables))
            got = sorted(p.name for p in (Path(tmp) / "bps_api").glob("var621_th*.json"))
            self.assertEqual(got, ["var621_th121.json", "var621_th122.json", "var621_th123.json"])
            nat = sorted(p.name for p in (Path(tmp) / "bps_api").glob("var184_th*.json"))
            self.assertEqual(nat, ["var184_th121.json", "var184_th122.json", "var184_th123.json"])  # same years
            self.assertIn("<KEY>", json.dumps(json.loads((Path(tmp) / "bps_api/manifest.json").read_text())))


class NoKeyTest(unittest.TestCase):
    def test_no_key_keeps_committed(self):
        payload = {"data": {"indicators": {"x": {}}}, "vintage": "BPS WebAPI, retrieved 2026-01-01", "files": ["a.json"]}
        with mock.patch.object(bps_api.env, "get", return_value=None), \
                mock.patch.object(bps_api, "load_interim_payload", return_value=payload), \
                mock.patch.object(bps_api, "BpsClient") as cl:
            src = BpsApi()
            src.fetch()
            out = src.process()
        cl.assert_not_called()
        self.assertEqual(out["indicators"], {"x": {}})
        self.assertEqual(out["vintage"], "BPS WebAPI, retrieved 2026-01-01")

    def test_no_key_no_interim_fails(self):
        with mock.patch.object(bps_api.env, "get", return_value=None), \
                mock.patch.object(bps_api, "load_interim_payload", side_effect=FileNotFoundError):
            with self.assertRaisesRegex(RuntimeError, "BPS_API_KEY"):
                BpsApi().fetch()


if __name__ == "__main__":
    unittest.main()
