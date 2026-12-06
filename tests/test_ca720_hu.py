import sys
import unittest
from decimal import Decimal as Dc
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from flightintel.intel import ca720_hu as H  # noqa: E402
from flightintel.intel import pulse as P  # noqa: E402
from flightintel.intel import teac as T  # noqa: E402

REF = {"2026-12-02": {"rate_date": "2026-12-02", "per_usd": {"BRL": Dc("5.59"), "EUR": Dc("0.92"), "HUF": Dc("340")}, "source": "t"},
       "2026-12-03": {"rate_date": "2026-12-03", "per_usd": {"BRL": Dc("5.62"), "EUR": Dc("0.92"), "HUF": Dc("341.26")}, "source": "t"}}
LEDGER = {"events": [{"id": "acq", "type": "buy_with_brl", "at": "x", "currency": "USD", "units": "359.32", "brl": "2000.00"},
                     {"id": "eur", "type": "fx", "at": "x", "from_currency": "USD", "from_units": "148.94", "to_currency": "EUR", "to_units": "137.00"}],
          "fx_quotes": []}
CABIN = {"duration_min": 545, "comfort": {"score": None, "status": "PENDING_VERIFICATION"}, "premium_economy": {}, "unverified": ["pitch"],
         "aircraft": {}, "third_party_conflicting": []}


def read(at, date, fares=(), options=(), no_service=()):
    return {"at": at, "date": date, "fares": list(fares), "options": list(options), "no_service": list(no_service)}


FARES = [dict(family="Economy Standard", cabin="ECONOMY", price=226400, reference=235900, klass="W"),
         dict(family="Economy Flex", cabin="ECONOMY", price=251200, reference=262500, klass="W"),
         dict(family="Premium Economy Flex", cabin="PREMIUM_ECONOMY", price=280600, reference=293000, klass="E")]


def ota(prov, at, prod, price):
    return {"provider": prov, "observed_at": at, "product": prod, "currency": "USD", "price": price, "fare_family": "x", "verification_status": "OBSERVED"}


class Rows(unittest.TestCase):
    def test_separate_product_and_reference_kept_apart(self):
        rows = H.official_rows(read("2026-12-03T20:36-03:00", "2027-02-14", FARES))
        pe = [r for r in rows if r["cabin"] == "PREMIUM_ECONOMY"][0]
        self.assertTrue(pe["product"].endswith(" PE"))
        self.assertEqual((pe["price"], pe["reference_price"], pe["currency"], pe["price_role"]), ("280600", "293000", "HUF", "SALE"))
        self.assertNotEqual(rows[0]["product"], pe["product"])

    def test_no_service_row(self):
        r = H.official_rows(read("2026-12-03T20:51-03:00", "2027-02-15", no_service=["CA720 BUD-PEK 2027-02-15 19:35"]))[0]
        self.assertEqual((r["price"], r["checkout_stage"]), ("NO_SERVICE", "list_no_result"))


class Analysis(unittest.TestCase):
    def setUp(self):
        legacy_ref = {"provider": H.OFFICIAL, "observed_at": "2026-12-02T20:22-03:00", "product": "CA720 BUD-PEK 2027-02-14 19:35", "currency": "HUF",
                      "price": "235900", "fare_family": "Economy Standard (higher shown price)", "verification_status": "OBSERVED"}
        legacy = dict(legacy_ref, price="226400", fare_family="Economy Standard")
        self.obs = [legacy_ref, legacy] + H.official_rows(read("2026-12-03T20:36-03:00", "2027-02-14", FARES)) + [
            ota("Trip.com", "2026-12-03T19:44-03:00", "CA720 BUD-PEK 2027-02-14 19:35", "703"),
            ota("Google Flights", "2026-12-03T19:43-03:00", "CA720 BUD-PEK 2027-02-14 19:35", "685")]
        self.d = H.build(self.obs, REF, LEDGER, CABIN)

    def test_crossed_out_price_is_not_an_observation(self):
        std = [f for f in self.d["fares"] if f["family"] == "Economy Standard"][0]
        self.assertEqual([x["huf"] for x in std["series"]], [Dc(226400), Dc(226400)])      # 235900 never enters the series
        self.assertEqual(std["advertised_reference_huf"], Dc(235900))
        self.assertEqual(std["latest"]["change_huf"], Dc(0))

    def test_dynamic_normalization_uses_the_rate_of_each_day(self):
        s = [f for f in self.d["fares"] if f["family"] == "Economy Standard"][0]["series"]
        self.assertEqual(s[0]["usd"], Dc("665.88"))          # 226400 / 340 (12/02)
        self.assertEqual(s[1]["usd"], Dc("663.42"))          # 226400 / 341.26 (12/03)

    def test_target_evaluated_after_normalization(self):
        t = [f for f in self.d["fares"] if f["target"]][0]["target"]
        self.assertFalse(t["met"])
        self.assertEqual((t["price_usd"], t["gap_usd"]), (Dc("663.42"), Dc("113.42")))
        self.assertEqual(t["huf_per_usd_needed_for_same_fare"], Dc("411.64"))
        self.assertEqual(t["target_in_huf_today"], Dc("187693.00"))

    def test_spread_direct_vs_ota(self):
        last = self.d["spread"]["economy_standard"][-1]
        by = {x["provider"]: x for x in last["ota"]}
        self.assertEqual(by["Trip.com"]["spread_usd"], Dc("39.58"))
        self.assertEqual(by["Google Flights"]["spread_usd"], Dc("21.58"))

    def test_upgrade_cost_both_bases(self):
        u = {x["versus"]: x for x in self.d["upgrade"]}
        self.assertEqual(u["Economy Standard"]["upgrade_huf"], Dc(54200))
        self.assertEqual(u["Economy Flex"]["upgrade_huf"], Dc(29400))
        self.assertEqual(u["Economy Standard"]["upgrade_pct"], Dc("23.94"))

    def test_comfort_not_scored_and_no_quality_premium_invented(self):
        q = self.d["cabin_quality"]
        self.assertIsNone(q["comfort"]["score"])
        self.assertIsNone(q["quality_premium_usd"])
        self.assertEqual(q["quality_premium_status"], "PENDING_COMFORT_VERIFICATION")

    def test_execution_rate_unknown_without_quote(self):
        e = self.d["execution_rates"]
        self.assertEqual((e["status"], e["USDHUF"]), ("UNKNOWN", None))
        led = dict(LEDGER, fx_quotes=[{"at": "x", "pair": "USDHUF", "huf_per_usd": "338.5"}])
        self.assertEqual(H.execution_rates(led)["status"], "RECORDED")

    def test_brl_historical_vs_replacement(self):
        b = self.d["brl_economy_standard"]["USD"]
        self.assertEqual(b["amount"], Dc("663.42"))
        self.assertEqual(b["replacement_rate"], Dc("5.6200"))
        self.assertLess(b["historical_gross_brl"], b["replacement_brl"])       # USD bought at 5.566 vs 5.62 today

    def test_premium_economy_does_not_mix_into_pulse_spread(self):
        self.assertEqual(P.parse("CA720 BUD-PEK 2027-02-14 19:35 PE")["cabin"], "PE")
        gf = {"observed_at": "2026-12-03T19:43-03:00", "provider": "Google Flights", "currency": "USD", "verification_status": "OBSERVED"}
        obs = [dict(gf, product="CA720 BUD-PEK 2027-02-14 19:35", price="685"), dict(gf, product="CA720 BUD-PEK 2027-02-14 19:35 PE", price="900"),
               dict(gf, product="CA720 BUD-PEK 2027-02-19 19:35", price="485")]
        days = P.spread(obs, "CA720 BUD-PEK 19:35", "2027-02-14", "Google Flights")
        self.assertEqual([d["date"] for d in days[-1]["dates"]], ["2027-02-19"])
        self.assertEqual(days[-1]["reference_usd"], Dc(685))


class WatchLogging(unittest.TestCase):
    def test_price_unavailable_and_huf_rows_are_logged_without_alerts(self):
        import tempfile
        from flightintel.intel import ca720_watch as W
        with tempfile.TemporaryDirectory() as d:
            gf = {"provider": "Google Flights", "observed_at": "2026-12-03T19:44-03:00", "product": W.product("2027-02-13"), "currency": "USD", "price": None,
                  "collection_method": "scheduled_browser_read", "timestamp_precision": "minute", "source_evidence_type": "page_text",
                  "verification_status": "PRICE_UNAVAILABLE", "checkout_stage": "list", "fare_family": "GF estimate"}
            rows = [gf] + H.official_rows(read("2026-12-03T20:36-03:00", "2027-02-14", FARES))
            lines, added = W.check_and_log(rows, path=Path(d) / "o.jsonl", alert_log=None)
            self.assertEqual(added, len(rows))
            self.assertIn("sem preço", lines[0])
            self.assertFalse(any("ALERTA" in x for x in lines))


class DepartureTest(unittest.TestCase):
    def test_feb15_has_no_ca720_and_misses_the_entry_target(self):
        it14 = {"arrive_date": "2027-02-15"}
        it15 = {"arrive_date": "2027-02-16"}
        obs = (H.official_rows(read("2026-12-03T20:36-03:00", "2027-02-14", FARES, [dict(product="LH-CA BUD-MUC-PEK 2027-02-14 07:50", price=179500, itinerary=it14)]))
               + H.official_rows(read("2026-12-03T20:51-03:00", "2027-02-15", options=[dict(product="LH-CA BUD-MUC-PEK 2027-02-15 09:55", price=170600, itinerary=it15)],
                                      no_service=["CA720 BUD-PEK 2027-02-15 19:35"])))
        d14, d15 = H.departure_test(obs, REF)
        self.assertTrue(d14["ca720_nonstop"]["offered"] and d14["meets_entry_target"])
        self.assertTrue(d15["ca720_not_in_results"] and not d15["ca720_nonstop"]["offered"])
        self.assertFalse(d15["meets_entry_target"])
        self.assertEqual(d15["cheapest_connection"]["huf"], Dc(170600))


if __name__ == "__main__":
    unittest.main()
