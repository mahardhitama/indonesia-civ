from ..core.manual import ManualCsvSource
from ..core.source import SourceInfo
from ..core.store import load_interim

CROSSWALK = "region_crosswalk.csv"
PAPUA = "papua_codes.csv"


class RegionCrosswalk(ManualCsvSource):
    info = SourceInfo(
        id="region_crosswalk",
        title="geoBoundaries ADM2 name → BPS code crosswalk",
        publisher="Hand-built from geoBoundaries (IDN ADM2) and BPS",
        homepage="https://www.geoboundaries.org/",
        license="CC BY 3.0 IGO (names); BPS open data (codes)",
        description="Joins each geoBoundaries ADM2 shape (names only, no codes) to its current BPS kab/kota code; "
        "five lake/reservoir/forest units map to none. Also maps the pre-2022 Papua and Papua Barat codes to the "
        "codes after the Papua split.",
        used_for=["Joining boundaries to BPS data"],
    )
    files = [CROSSWALK, PAPUA]

    def process(self):
        by_name = {r["shape_name"]: r["code"] or None for r in self.rows(CROSSWALK)}
        old_codes = {r["old_code"]: r["code"] for r in self.rows(PAPUA)}
        # A wrong join silently swaps two regions' data downstream: insist on an exact 1:1 cover.
        known = {r["code"] for r in load_interim("bps_regions")["regencies"]}
        codes = [c for c in by_name.values() if c]
        if len(codes) != len(set(codes)) or set(codes) != known:
            raise ValueError(f"crosswalk: duplicate codes or not 1:1 with bps_regions "
                             f"(missing {sorted(known - set(codes))}, unknown {sorted(set(codes) - known)})")
        if not set(old_codes.values()) <= known:
            raise ValueError(f"papua_codes: unknown codes {sorted(set(old_codes.values()) - known)}")
        return {"_files": self.files, "by_shape_name": by_name, "old_codes": old_codes}
