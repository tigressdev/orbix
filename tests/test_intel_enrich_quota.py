"""Phase II: booking-options enrichment (IMPLEMENTED_NOT_LIVE_VALIDATED, synthetic fixtures) and the API quota ledger."""
import json
import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from flightintel.intel import enrich, quota  # noqa: E402

FX = Path(__file__).parent / "fixtures/serpapi"
load = lambda n: json.loads((FX / n).read_text(encoding="utf-8"))  # noqa: E731


class BookingOptions(unittest.TestCase):
    def test_tokens_present_and_absent(self):
        d = load("discovery_mad_pek.json")
        a = enrich.tokens(d["best_flights"][0])
        self.assertEqual(a["booking_token"], "TOKEN_SYNTH_A")
        self.assertEqual(a["flight_numbers"], ["EY 74", "EY 888"])
        self.assertEqual(a["baggage_hints"], ["Checked baggage for a fee"])
        b = enrich.tokens(d["other_flights"][0])
        self.assertIsNone(b["booking_token"])
        self.assertIsNone(b["travel_class"])

    def test_known_baggage_and_duplicates_and_unknown(self):
        r = enrich.parse_booking_options(load("booking_ok.json"), "USD")
        self.assertEqual(r["status"], "OK")
        self.assertEqual(len(r["options"]), 3)                       # duplicate seller row dropped
        ey = r["options"][0]
        self.assertEqual((ey["baggage"]["checked"], ey["baggage"]["checked_kg"], ey["baggage"]["meets_need"]), ("included", 23, True))
        ota = r["options"][1]
        self.assertEqual((ota["baggage"]["checked"], ota["baggage"]["checked_fee"], ota["baggage"]["meets_need"]), ("fee", Decimal("60"), False))
        unknown = r["options"][2]
        self.assertEqual(unknown["baggage"]["checked"], "unknown")
        self.assertIsNone(unknown["baggage"]["meets_need"])
        self.assertIn("BAGGAGE_UNKNOWN", unknown["quality_flags"])
        self.assertEqual(r["cheapest"]["price"], Decimal("940"))
        self.assertEqual(r["cheapest_meeting_bag_need"]["seller"], "Etihad")

    def test_never_checkout_confirmed(self):
        for o in enrich.parse_booking_options(load("booking_ok.json"), "USD")["options"]:
            self.assertEqual(o["evidence_stage"], "FARE_SELECTION")
            self.assertIn("CHECKOUT_UNVERIFIED", o["quality_flags"])

    def test_generic_free_bag_without_weight_does_not_meet_20kg(self):
        b = enrich.parse_baggage(["1st checked bag free"])
        self.assertEqual(b["checked"], "included")
        self.assertIsNone(b["meets_need"])                          # weight unknown -> not confirmed
        self.assertFalse(enrich.parse_baggage(["1st checked bag up to 15 kg free"])["meets_need"])

    def test_fee_range_is_not_a_single_price(self):
        b = enrich.parse_baggage(["1st checked bag: 99-187"])
        self.assertEqual(b["checked"], "fee")
        self.assertIsNone(b["checked_fee"])
        self.assertEqual(b["checked_fee_range"], ["99", "187"])

    def test_errors_empty_and_currency_mismatch(self):
        self.assertEqual(enrich.parse_booking_options(load("booking_token_expired.json"), "USD")["status"], "TOKEN_EXPIRED")
        self.assertEqual(enrich.parse_booking_options(load("booking_provider_error.json"), "USD")["status"], "PROVIDER_ERROR")
        e = enrich.parse_booking_options(load("booking_empty.json"), "USD")
        self.assertEqual((e["status"], e["cheapest"]), ("EMPTY", None))
        m = enrich.parse_booking_options(load("booking_currency_mismatch.json"), "USD")
        self.assertIn("CURRENCY_AMBIGUITY", m["options"][0]["quality_flags"])
        self.assertEqual(m["options"][0]["baggage"]["checked"], "not_included")

    def test_should_enrich_is_selective(self):
        near = {"regimes": ["NEAR_HISTORICAL_LOW"], "metrics": {"latest_price": "400"}, "memory": {"events": []}}
        flat = {"regimes": ["STABLE"], "metrics": {"latest_price": "600"}, "memory": {"events": []}}
        self.assertTrue(enrich.should_enrich(near, "P0")[0])
        self.assertFalse(enrich.should_enrich(flat, "P0")[0])
        self.assertFalse(enrich.should_enrich(near, "P3")[0])
        self.assertTrue(enrich.should_enrich(flat, "P1", target_usd="650")[0])


class Quota(unittest.TestCase):
    def test_only_successful_searches_count(self):
        led = quota.Ledger(250)
        for outcome in ("success", "empty", "cached", "error", "failed"):
            led.record("discovery", outcome)
        led.record("health", "success")
        self.assertEqual(led.used_month, 2)

    def test_hard_stop_and_reserve(self):
        led = quota.Ledger(10, reserve=3, used_month=7)
        self.assertEqual(led.can_spend(1, "discovery"), (False, "RESERVE_PROTECTED"))
        self.assertEqual(led.can_spend(1, "enrichment"), (True, "OK"))
        led.used_month = 10
        self.assertEqual(led.can_spend(1, "enrichment"), (False, "QUOTA_EXHAUSTED"))

    def test_daily_cap(self):
        led = quota.Ledger(250, daily_limit=8, used_today=8)
        self.assertEqual(led.can_spend(1)[1], "DAILY_BUDGET_REACHED")

    def test_provider_numbers_win(self):
        led = quota.Ledger(250, used_month=3)
        led.sync_from_account({"this_month_usage": 40, "searches_per_month": 250})
        self.assertEqual((led.used_month, led.provider_reported), (40, True))

    def test_free_plan_cannot_scan_26_routes_daily_and_allocation_says_so(self):
        routes = [{"route": f"R{i}", "priority_class": "P0" if i < 5 else "P1" if i < 12 else "P2" if i < 20 else "P3"} for i in range(26)]
        naive = 26 * 30
        self.assertGreater(naive, quota.PLANS["FREE_BUDGET"])
        rows, tot = quota.allocate(routes, quota.PLANS["FREE_BUDGET"])
        self.assertTrue(tot["fits"])
        self.assertLessEqual(tot["discovery_planned"], tot["discovery_budget"])
        self.assertEqual(tot["reserve_for_enrichment"], 50)
        self.assertGreater(tot["cadence"]["P0"], tot["cadence"]["P1"])


if __name__ == "__main__":
    unittest.main()
