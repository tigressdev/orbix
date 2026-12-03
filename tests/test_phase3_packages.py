import sys
import unittest
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from flightintel.intel import phase3 as P  # noqa: E402
from flightintel.intel import tripcom  # noqa: E402


class TripComUrl(unittest.TestCase):
    def test_seed_url_roundtrip(self):
        u = tripcom.package_url("MAD", "BUD", "2027-02-12", "2027-02-12", "2027-02-14")
        q = {k: v[0] for k, v in parse_qs(urlparse(u).query).items()}
        self.assertEqual((q["dCityCode"], q["aCityCode"], q["hCity"], q["iDate"], q["oDate"]), ("MAD", "BUD", "637", "2027-02-12", "2027-02-14"))
        self.assertEqual(q["listFilters"], "29~1*29*1~1*2,5~1*5*1")      # identical to the user's seed URL
        self.assertEqual((q["curr"], q["includeBaggage"], q["destinationName"]), ("BRL", "true", "Budapest"))

    def test_unverified_hcity_refused(self):
        with self.assertRaises(tripcom.UnknownCode):
            tripcom.package_url("MAD", "FCO", "2027-02-12", "2027-02-12", "2027-02-14")

    def test_hub_queue(self):
        q = tripcom.hub_queue("BUD", ("BRL", "USD"))
        self.assertEqual(len(q), 10)
        self.assertTrue(all("trip.com" in x["url"] for x in q))


class TimeYield(unittest.TestCase):
    dep = datetime(2027, 2, 14, 19, 35)

    def test_golden_case_gross_hours(self):
        ib = P.time_yield(datetime(2027, 2, 12, 10, 30), self.dep, 2, 2)
        wz = P.time_yield(datetime(2027, 2, 12, 23, 15), self.dep, 2, 2)
        self.assertEqual(ib["gross_destination_hours"], Decimal("57.08"))   # 57h05
        self.assertEqual(wz["gross_destination_hours"], Decimal("44.33"))   # 44h20
        self.assertGreater(ib["usable_tourism_hours"], wz["usable_tourism_hours"])
        self.assertTrue(wz["late_arrival_penalty"])
        self.assertIsNone(ib["usable_daylight_hours"])                     # no verifiable sunrise source -> UNKNOWN

    def test_incremental_cost_div_zero(self):
        self.assertIsNone(P.incremental_cost_per_hour(100, 50, 10, 10))
        self.assertIsNone(P.destination_time_yield(10, 0))
        self.assertIsNone(P.time_yield(None, self.dep))


class Migration(unittest.TestCase):
    def test_matrix(self):
        self.assertEqual(P.china_stay(date(2027, 2, 14), date(2027, 3, 16))["status"], "NO_MARGIN")   # 30 days
        self.assertEqual(P.china_stay(date(2027, 2, 15), date(2027, 3, 16))["margin_days"], 1)
        self.assertEqual(P.china_stay(date(2027, 2, 14), date(2027, 3, 17))["status"], "VIOLATION")

    def test_window(self):
        self.assertEqual(P.china_window_class(date(2027, 2, 15)), "PREFERRED_WINDOW")
        self.assertEqual(P.china_window_class(date(2027, 2, 17)), "EXCEPTIONAL_ALTERNATIVE")


class DoublePackage(unittest.TestCase):
    def setUp(self):
        self.flights, self.packages, _ = P.load()

    def test_temporal_compatibility_and_unknown_fees(self):
        combos = P.double_packages(self.flights, self.packages)
        self.assertTrue(combos)
        for c in combos:     # Beijing check-in always equals real arrival date; EU checkout = flight day
            self.assertIn(c["china_window"], ("PREFERRED_WINDOW",))
        bench = [c for c in combos if c["feeder"].startswith("Iberia") and c["eu_hotel"] == "Novotel Budapest City"
                 and c["bj_hotel"] == "HanTing Premium Shilihe"]
        self.assertEqual(bench[0]["total_known_brl"], Decimal("5861"))   # 2120+29 + 3712
        self.assertEqual(bench[0]["min_checked_kg"], 23)
        wizz = [c for c in combos if c["feeder"].startswith("Wizz") and c["eu_hotel"] == "Novotel Budapest City"
                and c["bj_hotel"] == "HanTing Premium Shilihe"][0]
        self.assertEqual(wizz["min_checked_kg"], 20)                      # 10kg default fare upgraded to 1x20kg
        self.assertEqual(wizz["total_known_brl"], Decimal("4986"))        # 1224+29+21 + 3712
        self.assertTrue(all(c["min_checked_kg"] >= 20 for c in combos))

    def test_baggage_rule_excludes_unverified(self):
        self.assertIsNone(P.baggage_fare({"checked_kg": None}))
        self.assertIsNone(P.baggage_fare({"checked_kg": 10, "fare_upgrades": [{"name": "x", "delta_brl": 5, "checked_kg": 15}]}))
        self.assertEqual(P.baggage_fare({"checked_kg": 10, "fare_upgrades": [{"name": "a", "delta_brl": 402, "checked_kg": 32},
                                                                             {"name": "b", "delta_brl": 21, "checked_kg": 20}]})[0], Decimal(21))

    def test_unknown_at_hotel_is_not_zero(self):
        p = dict(self.packages[0], at_hotel=None)
        self.assertIsNone(P.package_total(p))

    def test_pareto_nonempty_and_labelled(self):
        front = P.pareto([dict(c) for c in P.double_packages(self.flights, self.packages)])
        self.assertTrue(any("MAXIMUM_TOURISM_TIME" in r["wins"] for r in front))
        self.assertTrue(any("MINIMUM_TOTAL_COST" in r["wins"] for r in front))


if __name__ == "__main__":
    unittest.main()
