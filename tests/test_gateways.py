import sys
import unittest
from decimal import Decimal as Dc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from flightintel.intel import gateways as G  # noqa: E402
from flightintel.intel import quality as Q  # noqa: E402

OLD = G.ROOT / "data" / "gateways" / "asian_gateways_2026-12-04.json"      # pinned 12/04 snapshot
REF = {"2026-12-03": {"rate_date": "2026-12-03", "per_usd": {"BRL": Dc("5.6228"), "CNY": Dc("6.6587"), "EUR": Dc("0.92362"), "HUF": Dc("341.26")}, "source": "t"}}


class Engine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = G.load(OLD)
        cls.d = G.build(cls.data, ref=REF)
        est = G.estimates(REF["2026-12-03"]["per_usd"])
        pol = Q.load_policy()
        cls.rows = {c["id"]: G.evaluate(c, REF, "2026-12-03", est, pol) for c in cls.data["candidates"]}        # every candidate, not only the top 10

    def test_reference_is_ca720_official_in_usd(self):
        r = self.d["reference"]
        self.assertEqual((r["id"], r["status"], r["fare_usd"]), ("R1", "QUALIFIED", Dc("663.42")))
        self.assertEqual(r["elapsed_h"], 9.08)

    def test_ranking_has_no_rejected_and_is_sorted_by_quality_adjusted_cost(self):
        rk = self.d["ranking"]
        self.assertEqual(len(rk), 10)
        self.assertTrue(all(x["status"] in ("QUALIFIED", "CONDITIONAL") for x in rk))
        qa = [x["quality_adjusted_usd"] for x in rk]
        self.assertEqual(qa, sorted(qa))
        self.assertEqual([x["rank"] for x in rk], list(range(1, 11)))

    def test_overnight_dubai_layover_is_rejected(self):
        self.assertIn("OVERNIGHT_AIRPORT_LAYOVER", self.rows["S6"]["reasons"])         # 23:25 -> 03:20 = 200 min inside 00-06
        self.assertEqual(self.rows["S6"]["status"], "REJECTED")

    def test_self_transfer_gateways_are_rejected_not_relaxed(self):
        for gid in ("G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8", "G9", "G10", "G11"):
            self.assertEqual(self.rows[gid]["status"], "REJECTED", gid)
            self.assertIn("UNPROTECTED_SELF_TRANSFER", self.rows[gid]["reasons"], gid)
        self.assertFalse({r["id"] for r in self.d["ranking"]} & {f"G{i}" for i in range(1, 12)})

    def test_24h_limit_applies_to_continuous_itineraries(self):
        self.assertIn("MAX_DURATION_EXCEEDED", self.rows["G9"]["reasons"])             # Chengdu then Beijing: 29h10
        self.assertAlmostEqual(self.rows["G9"]["elapsed_h"], 29.17, places=2)
        self.assertNotIn("MAX_DURATION_EXCEEDED", self.rows["G1"]["reasons"])           # Shanghai nonstop + rail: 18h48

    def test_only_sale_price_is_used_never_the_crossed_out_one(self):
        s1 = self.rows["S1"]
        self.assertEqual(s1["fare_native"], "179500 HUF")                               # crossed-out 184,800 is not a fare
        self.assertEqual(s1["fare_usd"], Dc("525.99"))

    def test_15_feb_departures_are_flagged_as_modifying_the_itinerary(self):
        for sid in ("S7", "S8", "S9", "S10", "S11", "S12"):
            m = self.rows[sid]["modifies_itinerary"]
            self.assertTrue(any(x.startswith("DEPARTURE_MOVED_TO_15_FEB") for x in m), sid)
            self.assertTrue(any(x.startswith("CHINA_ENTRY_2027-02-16") for x in m), sid)
        for sid in ("S1", "S2", "S3", "S4", "S5"):
            self.assertEqual(self.rows[sid]["modifies_itinerary"], [], sid)

    def test_unknown_bag_makes_a_lower_bound_never_zero(self):
        s3 = self.rows["S3"]
        self.assertTrue(s3["lower_bound"])
        self.assertIn("checked-bag allowance of the main ticket", s3["unknown_components"])
        self.assertEqual(s3["status"], "CONDITIONAL")
        self.assertFalse(self.rows["S1"]["lower_bound"])                                 # official fare table read: 1 x 23 kg

    def test_early_arrival_adds_a_hotel_night_estimate(self):
        self.assertEqual(self.rows["S1"]["components"]["extra_hotel_usd"], Dc("38.00"))   # lands 05:00
        self.assertEqual(self.rows["R1"]["components"]["extra_hotel_usd"], Dc("0.00"))    # lands 11:40

    def test_ca720_stays_best_on_quality_adjusted_cost(self):
        self.assertTrue(all(x["vs_reference"]["quality_adjusted_usd"] > 0 for x in self.d["ranking"]))

    def test_conversions(self):
        self.assertEqual(q2(G.to_usd({"amount": "226400", "currency": "HUF"}, REF, "2026-12-03")), Dc("663.42"))
        self.assertEqual(q2(G.to_usd({"amount": "626", "currency": "CNY"}, REF, "2026-12-03")), Dc("94.01"))
        self.assertEqual(G.to_usd({"amount": "100", "currency": "USD"}, REF, "2026-12-03"), Dc(100))
        self.assertIsNone(G.to_usd({"amount": "1", "currency": "JPY"}, REF, "2026-12-03"))   # no rate: UNKNOWN


def q2(x):
    return x.quantize(Dc("0.01"))


class Outlier(unittest.TestCase):
    def test_single_seller_fare_far_below_every_other_seller_is_never_ranked(self):
        d = G.build(G.load(), ref=REF)                      # latest snapshot
        s13 = next(r for r in d["rejected"] if r["id"] == "S13")
        self.assertEqual(s13["status"], "UNVERIFIED_OUTLIER")
        self.assertIn("SINGLE_SELLER_OUTLIER", s13["reasons"])
        self.assertEqual((s13["seller"], s13["fare_usd"]), ("Kiwi.com", Dc("422.00")))
        self.assertNotIn("S13", [r["id"] for r in d["ranking"]])
        self.assertTrue(s13["lower_bound"])                 # bag fee unknown, never zero


class Data(unittest.TestCase):
    def test_all_27_gateways_are_scanned_for_both_dates(self):
        d = G.load(OLD)
        tier1 = "PEK PKX XIY PVG NGB CKG CAN SZX HGH NKG TSN TAO CTU TFU".split()
        tier2 = "ICN KIX NRT HND TPE HKG UBN ALA TAS HAN BKK KUL SIN".split()
        self.assertEqual(sorted(x["gw"] for x in d["scan"]), sorted(tier1 + tier2))
        self.assertTrue(all(x["d14"] and x["d15"] for x in d["scan"]))

    def test_new_airports_have_a_country_for_the_exclusion_rule(self):
        for ap in ("ICN", "HKG", "TAS", "ALA", "BKK", "SIN"):
            self.assertIn(ap, Q.AIRPORT_COUNTRY)

    def test_china_entry_rule_carries_its_basis_and_confidence(self):
        cn = next(e for e in G.load(OLD)["entry"] if e["country"] == "China")
        self.assertEqual(cn["valid_until"], "2028-12-31")
        self.assertEqual(cn["confidence"], "MEDIUM_HIGH")


if __name__ == "__main__":
    unittest.main()
