import http.client
import json
import os
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

from pipeline.core import env
from pipeline.core.bps import BpsClient, BpsError, RateLimited, parse_value


class FakeResp:
    def __init__(self, body):
        self.body = body

    def read(self):
        return json.dumps(self.body).encode()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def http429(url):
    return urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)


class BpsTests(unittest.TestCase):
    def test_parse_value(self):
        for s in ["-", "…", "", "NA", None]:
            self.assertIsNone(parse_value(s))
        self.assertEqual(parse_value("12,5"), 12.5)
        self.assertEqual(parse_value("1.234,5"), 1234.5)
        self.assertEqual(parse_value(7), 7.0)

    def test_parse_value_nonfinite_and_dots(self):
        for s in ["nan", "inf", "-inf", float("nan"), float("inf")]:
            self.assertIsNone(parse_value(s))
        self.assertEqual(parse_value("1.234.567"), 1234567.0)
        self.assertEqual(parse_value("1.234"), 1.234)

    def test_error_has_no_key(self):
        def opener(req, timeout=None):
            raise urllib.error.HTTPError(req.full_url, 500, "boom", {}, None)

        with self.assertRaises(BpsError) as cm:
            BpsClient("SECRET", sleep=lambda s: None, urlopen=opener).get("x")
        self.assertNotIn("SECRET", str(cm.exception) + repr(cm.exception) + repr(cm.exception.args))
        self.assertIsNone(cm.exception.__cause__)
        self.assertTrue(cm.exception.__suppress_context__)

    def test_urlerror_has_no_key(self):
        def opener(req, timeout=None):
            raise urllib.error.URLError("failed for " + req.full_url)

        with self.assertRaises(BpsError) as cm:
            BpsClient("SECRET", sleep=lambda s: None, urlopen=opener).get("x")
        self.assertNotIn("SECRET", str(cm.exception))

    def test_other_error_has_no_key(self):
        def opener(req, timeout=None):  # what urllib raises for a key with whitespace: InvalidURL quoting the url
            raise http.client.InvalidURL(f"URL can't contain control characters. {req.full_url!r}")

        with self.assertRaises(BpsError) as cm:
            BpsClient("SE CRET", sleep=lambda s: None, urlopen=opener).get("x")
        self.assertNotIn("SE CRET", str(cm.exception) + repr(cm.exception.args))
        self.assertIsNone(cm.exception.__cause__)
        self.assertTrue(cm.exception.__suppress_context__)

    def test_empty_key(self):
        with self.assertRaises(ValueError):
            BpsClient("")

    def test_429_backoff(self):
        slept, calls = [], []

        def opener(req, timeout=None):
            calls.append(req)
            if len(calls) <= 2:
                raise http429(req.full_url)
            return FakeResp({"status": "OK"})

        c = BpsClient("SECRET", sleep=slept.append, urlopen=opener)
        self.assertEqual(c.get("/list/model/domain/"), {"status": "OK"})
        self.assertEqual(slept[-2:], [40, 2])
        self.assertEqual(calls[0].full_url, "https://webapi.bps.go.id/v1/api/list/model/domain/key/SECRET/")

    def test_rate_limited(self):
        def opener(req, timeout=None):
            raise http429(req.full_url)

        with self.assertRaises(RateLimited):
            BpsClient("K", sleep=lambda s: None, urlopen=opener).get("x")

    def test_key_redacted(self):
        self.assertEqual(
            BpsClient("SECRET").redacted("https://webapi.bps.go.id/v1/api/x/key/SECRET/"),
            "https://webapi.bps.go.id/v1/api/x/key/<KEY>/",
        )

    def test_env_file(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / ".env"
            f.write_text('# c\nBPS_API_KEY="abc"\nOTHER=x\n')
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("BPS_API_KEY", None)
                self.assertEqual(env.get("BPS_API_KEY", env_file=f), "abc")
                self.assertIsNone(env.get("NOPE_X", env_file=f))
                os.environ["BPS_API_KEY"] = "fromenv"
                self.assertEqual(env.get("BPS_API_KEY", env_file=f), "fromenv")


if __name__ == "__main__":
    unittest.main()
