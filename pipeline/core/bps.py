"""Throttled client for the BPS WebAPI (https://webapi.bps.go.id/v1/api/)."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

BASE = "https://webapi.bps.go.id/v1/api/"
NULLS = {"", "-", "…", "NA"}
MAX_429 = 6


class RateLimited(Exception):
    pass


def parse_value(s) -> float | None:
    """BPS cell → float. Indonesian format: '.' thousands, ',' decimal."""
    if s is None:
        return None
    if isinstance(s, (int, float)):
        return float(s)
    s = s.strip()
    if s in NULLS:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


class BpsClient:
    def __init__(self, key: str, sleep=time.sleep, urlopen=urllib.request.urlopen):
        self.key = key
        self.sleep = sleep
        self.urlopen = urlopen

    def redacted(self, url: str) -> str:
        return url.replace(self.key, "***")

    def get(self, path: str) -> dict:
        url = f"{BASE}{path.strip('/')}/key/{self.key}/"
        req = urllib.request.Request(url, headers={"User-Agent": "indonesia-civ"})
        for attempt in range(1, MAX_429 + 1):
            self.sleep(2)  # pacing
            try:
                with self.urlopen(req, timeout=60) as r:
                    return json.loads(r.read())
            except urllib.error.HTTPError as e:
                if e.code != 429:
                    raise
                if attempt < MAX_429:
                    self.sleep(20 * attempt)
        raise RateLimited(self.redacted(url))
