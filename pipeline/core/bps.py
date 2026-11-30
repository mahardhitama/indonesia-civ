"""Throttled client for the BPS WebAPI (https://webapi.bps.go.id/v1/api/)."""

from __future__ import annotations

import json
import math
import re
import time
import urllib.error
import urllib.request

BASE = "https://webapi.bps.go.id/v1/api/"
NULLS = {"", "-", "…", "NA"}
MAX_429 = 6


THOUSANDS = re.compile(r"^-?\d{1,3}(\.\d{3}){2,}$")  # "1.234.567"; a single dot ("1.234") is a decimal


class RateLimited(Exception):
    pass


class BpsError(Exception):
    """Request failure; message never contains the API key."""


def parse_value(s) -> float | None:
    """BPS cell → float. ',' is the decimal mark; '.' is thousands when ',' is also present
    or when two or more dot groups appear ("1.234.567"); a lone "1.234" is a decimal point.
    Null tokens, nan and inf give None."""
    if s is None:
        return None
    if not isinstance(s, str):
        v = float(s)
    else:
        s = s.strip()
        if s in NULLS:
            return None
        if "," in s or THOUSANDS.match(s):
            s = s.replace(".", "").replace(",", ".")
        try:
            v = float(s)
        except ValueError:
            return None
    return v if math.isfinite(v) else None


class BpsClient:
    def __init__(self, key: str, sleep=time.sleep, urlopen=urllib.request.urlopen):
        if not key:
            raise ValueError("BPS key is empty")
        self.key = key
        self.sleep = sleep
        self.urlopen = urlopen

    def redacted(self, url: str) -> str:
        return url.replace(self.key, "<KEY>")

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
                    raise BpsError(f"HTTP {e.code} for {self.redacted(url)}") from None
                if attempt < MAX_429:
                    self.sleep(20 * attempt)
            except Exception as e:  # any other error (e.g. http.client.InvalidURL) may quote the url, key included
                raise BpsError(f"{type(e).__name__} for {self.redacted(url)}") from None
        raise RateLimited(self.redacted(url))
