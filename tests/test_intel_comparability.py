"""Phase II fix: a series minimum that is a different product (more stops / much longer) must be flagged, never silently compared."""
import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from flightintel.intel import opportunity  # noqa: E402


def card(day, price, stops=1, dur=17 * 60, dep="10:45", arr="11:20", carriers="Hainan", reliable=True):
    return {"origin": "MAD", "destination": "PEK", "dep_local": dep, "arr_local": arr, "plus_days": 1, "carriers": carriers, "stops": stops,
            "duration_min": dur, "capture_day": day, "price_usd": Decimal(price), "reliable": reliable}


class Comparability(unittest.TestCase):
    def test_min_with_extra_stop_is_not_comparable(self):
        lo = card("2026-11-28", 372, stops=2, dur=29 * 60, arr="22:45")
        last = card("2026-11-30", 571, dur=21 * 60, arr="14:55")
        c = opportunity.comparability(lo, last, [lo, last])
        self.assertFalse(c["same_flight"])
        self.assertFalse(c["comparable"])
        self.assertTrue(any("stop" in r for r in c["reasons"]))

    def test_same_flight_track_follows_identity_not_floor(self):
        a, b, c_ = card("2026-11-14", 578), card("2026-11-28", 574), card("2026-11-30", 664)
        cheaper_other = card("2026-11-30", 571, dur=21 * 60, arr="14:55")
        res = opportunity.comparability(a, c_, [a, b, c_, cheaper_other])
        self.assertTrue(res["same_flight"])
        self.assertEqual([str(v) for _, v in res["latest_flight_track"]], ["578", "574", "664"])

    def test_same_product_different_time_is_comparable_but_flagged(self):
        lo = card("2026-11-28", 127, stops=0, dur=240, dep="08:00", arr="10:00", carriers="Pegasus")
        last = card("2026-11-30", 129, stops=0, dur=250, dep="18:00", arr="20:10", carriers="Pegasus")
        r = opportunity.comparability(lo, last, [lo, last])
        self.assertTrue(r["comparable"])
        self.assertFalse(r["same_flight"])

    def test_unreliable_cards_never_enter_the_track(self):
        a, b = card("2026-11-28", 500), card("2026-11-30", 400, reliable=False)
        self.assertEqual(len(opportunity.comparability(a, a, [a, b])["latest_flight_track"]), 1)

    def test_confidence_penalised_when_not_comparable(self):
        m = opportunity.enrich([("2026-11-28", 372), ("2026-11-30", 571)], "2026-11-30")
        self.assertLess(opportunity.confidence(m, flags=["FARE_NOT_COMPARABLE"])[0], opportunity.confidence(m)[0])


if __name__ == "__main__":
    unittest.main()


class LotBalance(unittest.TestCase):
    """Phase II fix: a currency lot is finite; spending beyond it is costed at the replacement rate."""
    PROFILE = {"payment_policies": [
        {"method": "revolut", "parameter": "last_observed_brl_usd_rate", "value": "5.60", "valid_from": "2026-11-30", "info_class": "VERIFIED"}]}

    def route(self, price, balance):
        from flightintel.intel import finance
        rows = finance.payment_routes(Decimal(price), "USD", True, self.PROFILE, {"USD": Decimal("5.5")}, {}, "2026-11-30",
                                      {"USD": Decimal("5.5661")}, None if balance is None else {"USD": Decimal(balance)})
        return next(r for r in rows if r["route"] == "USD balance (Revolut)")

    def test_within_balance_uses_lot_rate(self):
        r = self.route("300", "359.32")
        self.assertEqual(r["cost_brl"], Decimal("1669.83"))
        self.assertNotIn("LOT_INSUFFICIENT", r["flags"])

    def test_beyond_balance_tops_up_at_replacement(self):
        r = self.route("429", "359.32")
        self.assertIn("LOT_INSUFFICIENT", r["flags"])
        expected = (Decimal("359.32") * Decimal("5.5661") + (Decimal("429") - Decimal("359.32")) * Decimal("5.60")).quantize(Decimal("0.01"))
        self.assertEqual(r["cost_brl"], expected)

    def test_unknown_balance_is_flagged(self):
        self.assertIn("LOT_BALANCE_UNKNOWN", self.route("100", None)["flags"])
