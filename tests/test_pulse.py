import sys
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from flightintel.intel import pulse as P  # noqa: E402


def o(at, product, price, provider="Google Flights", status="OBSERVED"):
    return {"observed_at": f"2026-12-{at}-03:00", "product": product, "provider": provider, "currency": "USD",
            "price": price, "verification_status": status}


CA14, CA13, CA19 = "CA720 BUD-PEK 2027-02-14 19:35", "CA720 BUD-PEK 2027-02-13 19:35", "CA720 BUD-PEK 2027-02-19 19:35"
OBS = [
    o("02T20:00", CA14, "688"), o("02T20:00", CA19, "526"),
    o("03T07:00", CA14, "693"), o("03T19:43", CA14, "685"), o("03T19:43", CA19, "485"),
    o("03T19:05", CA13, "683"), o("03T19:44", CA13, None, status="PRICE_UNAVAILABLE"),
    o("03T13:06", "AT SVO-CMN-MAD 2027-03-23 08:20", "449"), o("03T13:06", "AT SVO-CMN-MAD 2027-03-23 01:35", "449"),
    o("03T19:44", "AT SVO-CMN-MAD 2027-03-23 08:20", "483"), o("03T19:44", "AT SVO-CMN-MAD 2027-03-23 01:35", "448"),
    o("03T19:44", "AT SVO-CMN-MAD 2027-03-22 01:35", "400"),              # other date: never an alternative
]


class Pulse(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(P.parse("CZ PVG-WUH-SVO 2027-03-16 10:45")["destination"], "SVO")
        self.assertIsNone(P.parse("HOTEL Novotel 2027-02-12"))

    def test_intraday_same_day_same_provider(self):
        r = P.intraday(OBS, CA14, "Google Flights")
        self.assertEqual((r["day"], r["open"], r["last"], r["change"]), ("2026-12-03", Decimal("693"), Decimal("685"), Decimal("-8")))

    def test_unavailable_never_zero(self):
        r = P.intraday(OBS, CA13, "Google Flights")
        self.assertEqual(r["unavailable"], ["19:44"])
        self.assertEqual([p["usd"] for p in r["readings"]], [Decimal("683")])
        self.assertNotIn("open", r)                                     # one priced reading is not a movement

    def test_spread_reference_premium_per_day(self):
        days = P.spread(OBS, "CA720 BUD-PEK 19:35", "2027-02-14", "Google Flights")
        d2, d3 = days
        self.assertEqual(d2["dates"][0]["reference_premium"], Decimal("162"))
        self.assertEqual(d2["dates"][0]["reference_premium_pct"], Decimal("30.80"))
        by = {x["date"]: x for x in d3["dates"]}
        self.assertEqual(by["2027-02-19"]["reference_premium"], Decimal("200"))
        self.assertEqual(by["2027-02-19"]["reference_premium_pct"], Decimal("41.24"))
        self.assertTrue(by["2027-02-13"]["latest_unavailable"])          # last reading had no price; 683 kept, flagged

    def test_quality_premium_same_sweep_same_date(self):
        q = P.quality(OBS, "AT SVO-CMN-MAD 2027-03-23 08:20", "Google Flights")
        self.assertEqual([x["premium"] for x in q], [Decimal("0"), Decimal("35")])
        self.assertEqual(q[-1]["cheapest_alternative"], "AT SVO-CMN-MAD 2027-03-23 01:35")

    def test_build_with_real_config(self):
        d = P.build(OBS)
        self.assertEqual([s["id"] for s in d["segments"]], ["BUD-PEK", "PVG-SVO", "SVO-MAD"])


if __name__ == "__main__":
    unittest.main()
