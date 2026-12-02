"""GET /api/intel/{opportunities,pareto,payments}: logged-in only, read-only, Decimal as string, null = UNKNOWN."""
import json
import os
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from flightintel import auth  # noqa: E402
from flightintel.intel import api as intel_api, observations  # noqa: E402

ROUTES = ("/api/intel/opportunities", "/api/intel/pareto", "/api/intel/payments")
DEC = r"^-?\d+(\.\d+)?$"


def call(app, method, path, cookie="", body=None):
    from flightintel.webapp import dispatch
    code, _ctype, data, extra = dispatch(app, method, path, {"host": "localhost:1", "cookie": cookie},
                                         json.dumps(body).encode() if body is not None else b"", None, static=False)
    return code, json.loads(data), dict(extra)


class IntelApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.env = {k: os.environ.get(k) for k in ("FI_DB", "FI_SESSION_SECRET", "FI_USERS")}
        os.environ["FI_DB"] = str(Path(cls.tmp) / "t.sqlite")
        os.environ["FI_SESSION_SECRET"] = "test-secret-" + "x" * 20
        os.environ["FI_USERS"] = json.dumps({"ana": {"name": "Ana", "hash": auth.hash_password("pw-ana-1"), "owner": True},
                                             "bia": {"name": "Bia", "hash": auth.hash_password("pw-bia-2")}})
        from flightintel.webapp import App
        cls.app = App(False)
        code, _, extra = call(cls.app, "POST", "/api/login", body={"username": "bia", "password": "pw-bia-2"})
        assert code == 200
        cls.cookie = extra["Set-Cookie"].split(";")[0]
        # the web API must never reach the network (reference FX is cache-only)
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("network call from the web API")):
            cls.data = {r: call(cls.app, "GET", r, cls.cookie) for r in ROUTES}

    @classmethod
    def tearDownClass(cls):
        for k, v in cls.env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    def test_login_required(self):
        for r in ROUTES:
            self.assertEqual(call(self.app, "GET", r)[0], 401, r)
            self.assertEqual(call(self.app, "GET", r, "fi_session=bia.9999999999.forged")[0], 401, r)

    def test_ok_for_any_signed_in_user_and_read_only(self):
        for r in ROUTES:
            self.assertEqual(self.data[r][0], 200, (r, self.data[r][1]))
            self.assertEqual(call(self.app, "POST", r, self.cookie, {})[0], 404, r)        # no write route exists
            self.assertEqual(call(self.app, "PUT", r, self.cookie, {})[0], 404, r)

    def test_opportunities_shape_and_serialization(self):
        d = self.data["/api/intel/opportunities"][1]
        self.assertTrue(d["series"])
        with_metrics = [s for s in d["series"] if s["metrics"]["observation_count"] > 0]
        self.assertTrue(with_metrics)
        for s in with_metrics:
            self.assertRegex(s["metrics"]["historical_min"], DEC)                 # Decimal -> exact string, never a float
            self.assertIsInstance(s["confidence"]["score"], str)
            self.assertIn(s["signal"], ("REVIEW_NOW", "WATCH", "WAIT_WITH_DEADLINE", "PRICE_TOO_HIGH", "INSUFFICIENT_EVIDENCE", "INVALID_QUOTE"))
            self.assertNotEqual(s["signal"], "BUY_CANDIDATE")                       # SEARCH_CARD only: no checkout evidence
            mins = [p for p in s["points"] if p["is_reliable_min"]]
            self.assertEqual(len(mins), 1, s["series_key"])
            self.assertEqual(mins[0]["capture_day"], s["metrics"]["historical_min_day"])
            self.assertTrue(all(not k.startswith("_") for k in s["metrics"]))
            self.assertEqual(s["memory"]["events"][0]["kind"], "DISCOVERED")
        for s in d["series"]:
            days = [p["capture_day"] for p in s["points"] if p["in_metrics"]]
            self.assertEqual(len(days), len(set(days)), "one reliable point per capture day")
            for p in s["points"]:
                ev = p["evidence"]
                self.assertTrue(ev["path"].startswith("data/quotes/") and ev["line"] >= 1)
                self.assertEqual(ev["stage"], "SEARCH_CARD")
                self.assertIn("CHECKOUT_UNVERIFIED", ev["quality_flags"])
                self.assertTrue(ev["calculation"] and ev["reason"])
                self.assertIn(p["value_basis"], ("OBSERVED", "CONVERTED", "UNKNOWN"))
                self.assertEqual(p["value_basis"] == "OBSERVED", p["currency"] == "USD" and p["price_usd"] is not None)
                if not p["in_metrics"]:
                    self.assertFalse(p["reliable"])

    def test_unreliable_points_are_shown_not_hidden(self):
        pts = [p for s in self.data["/api/intel/opportunities"][1]["series"] for p in s["points"]]
        self.assertTrue(any(not p["reliable"] for p in pts))
        self.assertTrue(all(p["evidence"]["blocking_flags"] for p in pts if not p["reliable"]))

    def test_pareto_two_corridors_unknown_total_is_null(self):
        d = self.data["/api/intel/pareto"][1]
        self.assertEqual([c["name"] for c in d["corridors"]], ["outbound MAD -> Beijing", "return Moscow -> Madrid"])
        for c in d["corridors"]:
            self.assertEqual(c["candidate_count"], len(c["candidates"]))
            self.assertEqual(c["frontier_count"], len(c["frontier"]))
            self.assertTrue(all(f["connection_verdict"] != "REJECT" for f in c["frontier"]))
            self.assertTrue(set(c["labels"].values()) <= {f["itinerary_id"] for f in c["frontier"]})
            for f in c["frontier"]:
                self.assertIsNone(f["total_cost_brl"])                     # UNKNOWN, never summed as zero
                self.assertIsNone(f["payment_fees_brl"])
                self.assertRegex(f["estimated_total_brl"], DEC)
        self.assertEqual(d["value_basis"]["accommodation_total_brl"], "ESTIMATED")

    def test_payments_routes_for_each_purchase(self):
        d = self.data["/api/intel/payments"][1]
        labels = {p["label"] for p in d["purchases"]}
        self.assertEqual(labels, {r["purchase"] for r in d["routes"]})
        for r in d["routes"]:
            self.assertTrue(r["cost_brl"] is None or isinstance(r["cost_brl"], str))
        self.assertTrue(any("ASSUMED" in str(r["merchant_international"]) for r in d["routes"]))
        # known costs come first, ordered ascending within each purchase scenario
        self.assertIsNotNone(d["reference"])

    def test_jsonable(self):
        self.assertEqual(intel_api.jsonable({"a": Decimal("1.50"), "b": None, "c": (Decimal("2"),)}), {"a": "1.50", "b": None, "c": ["2"]})

    def test_missing_quote_files_fail_cleanly(self):
        with mock.patch.object(observations, "QUOTE_DIR", Path(self.tmp) / "none"):
            code, body, _ = call(self.app, "GET", "/api/intel/opportunities", self.cookie)
        self.assertEqual(code, 501)
        self.assertIn("data/quotes", body["error"])


if __name__ == "__main__":
    unittest.main()
