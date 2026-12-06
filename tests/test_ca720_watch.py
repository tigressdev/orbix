import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["ORBIX_NO_QUEUE"] = "1"

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from flightintel.intel import ca720_watch as W  # noqa: E402
from flightintel.providers.base import Offer  # noqa: E402


class Rules(unittest.TestCase):
    def test_bands(self):
        self.assertEqual(W.alerts(723), [])
        self.assertEqual(W.alerts(600), ["<= USD 600"])
        self.assertEqual(W.alerts(538), ["<= USD 550"])
        self.assertEqual(W.alerts(449), ["<= USD 450"])

    def test_drops(self):
        self.assertEqual(W.alerts(688, 723), [])                       # -4.8%
        self.assertIn("drop >= 5%", W.alerts(680, 723)[0])              # -5.9%
        self.assertTrue(W.alerts(640, 723)[0].startswith("drop >= 10%"))
        self.assertEqual(len(W.alerts(538, 723)), 2)                    # band + 10% drop


class FakeProvider:
    def search(self, o, d, date):
        return [Offer(origin="BUD", destination="PEK", dep_local=f"{date} 19:35", arr_local="x", price=512.0, currency="USD",
                      duration_min=545, stops=0, airlines="Air China", flight_numbers="CA 720"),
                Offer(origin="BUD", destination="PEK", dep_local=f"{date} 07:50", arr_local="x", price=480.0, currency="USD",
                      duration_min=850, stops=1, airlines="Lufthansa", flight_numbers="LH 1337 CA 962")]


class Snapshot(unittest.TestCase):
    def test_only_ca720_nonstop_and_alert_vs_same_provider(self):
        brt = timezone(timedelta(hours=-3))
        with tempfile.TemporaryDirectory() as d:
            log, alog = Path(d) / "o.jsonl", Path(d) / "a.md"
            r1 = W.serpapi_snapshot(provider=FakeProvider(), now=datetime(2026, 12, 3, 9, 0, tzinfo=brt))
            self.assertEqual(r1[0]["price"], "512.0")                    # the cheaper 1-stop is ignored
            self.assertIsNone(r1[0]["final_price"])
            self.assertIsNone(r1[0]["booking_class"])
            W.check_and_log([dict(r1[0], price="723", advertised_price="723", observed_at="2026-12-03T03:00-03:00")], log, alog)
            lines, added = W.check_and_log(r1, log, alog)
            self.assertEqual(added, 1)
            self.assertIn("ALERTA", lines[0])
            self.assertIn("<= USD 550", lines[0])
            self.assertIn("drop >= 10%", lines[0])


class ControlsAndCurrency(unittest.TestCase):
    def test_control_date_has_no_band_alert_and_huf_is_labelled(self):
        with tempfile.TemporaryDirectory() as d:
            log, alog = Path(d) / "o.jsonl", Path(d) / "a.md"
            base = dict(provider="Google Flights", currency="USD", collection_method="t", timestamp_precision="minute",
                        source_evidence_type="t", verification_status="OBSERVED", checkout_stage="list", fare_family="x")
            lines, _ = W.check_and_log([dict(base, observed_at="2026-12-03T13:05-03:00", product=W.product("2027-02-19"), price="524")], log, alog)
            self.assertNotIn("ALERTA", lines[0])
            lines, _ = W.check_and_log([dict(base, observed_at="2026-12-03T13:06-03:00", product=W.product("2027-02-14"), price="540")], log, alog)
            self.assertIn("<= USD 550", lines[0])
            lines, _ = W.check_and_log([dict(base, provider="Air China HU", currency="HUF", observed_at="2026-12-03T13:07-03:00",
                                             product=W.product("2027-02-14"), price="226400")], log, alog)
            self.assertIn("HUF 226400", lines[0]); self.assertNotIn("ALERTA", lines[0])


if __name__ == "__main__":
    unittest.main()
