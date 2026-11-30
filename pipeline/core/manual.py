"""Sources backed by committed, hand-built CSVs in data/manual/<id>/.

Each CSV has a `<file>.meta.json` sidecar: title, publisher, url, table, year, retrieved,
license, corrections ([{row, column, from, to, reason}]). fetch() copies the CSVs into
data/raw/<id>/ with a manifest entry (url and retrieved from the sidecar), so they are
cited like any download.
"""

from __future__ import annotations

import csv
import json

from . import fetch
from .paths import MANUAL
from .source import Source


class ManualCsvSource(Source):
    files: list[str] = []

    @property
    def manual_dir(self):
        return MANUAL / self.id

    def meta(self, file: str) -> dict:
        return json.loads((self.manual_dir / f"{file}.meta.json").read_text(encoding="utf-8"))

    def rows(self, file: str) -> list[dict[str, str]]:
        with open(self.manual_dir / file, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def fetch(self, force: bool = False) -> None:
        for file in self.files:
            m = self.meta(file)
            fetch.record(self.id, file, (self.manual_dir / file).read_bytes(), m["url"], m["retrieved"])
