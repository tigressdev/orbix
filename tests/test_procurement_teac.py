import json
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from flightintel.intel import observations_log as L  # noqa: E402
from flightintel.intel import teac as T  # noqa: E402

LEDGER = {"events": [
    {"id": "acq", "type": "buy_with_brl", "currency": "USD", "units": "359.32", "brl": "2000.00"},
    {"id": "promo", "type": "promo_reward", "brl": "100.00", "allocate_to_lot_currency": "USD"},
    {"id": "eleven", "type": "spend", "currency": "USD", "units": "1.00"},
    {"id": "fx", "type": "fx", "from_currency": "USD", "from_units": "148.94", "to_currency": "EUR", "to_units": "137.00"},
    {"id": "FR6713", "type": "spend", "currency": "EUR", "units": "136.48"}],
    "allowance_cycles": [{"available_brl": "2000.02"}, {"available_brl": "4000"}, {"available_brl": "4000"}]}


class Teac(unittest.TestCase):
    def test_unknown_tax_is_not_zero(self):
        self.assertIsNone(T.teac(base=Decimal("136.48"), taxes=None))
        self.assertEqual(T.teac(base=Decimal("136.48"), taxes=Decimal(0)), Decimal("136.48"))

    def test_ryanair_decomposition(self):
        self.assertEqual(T.teac(base=Decimal("103.99"), upgrades=[Decimal("32.49")], merchant_fees=[Decimal("3.07")],
                                taxes=Decimal(0)), Decimal("139.55"))

    def test_benefits_subtract(self):
        self.assertEqual(T.teac(base=10, taxes=0, benefits=[Decimal("2.5")]), Decimal("7.5"))


class Ledger(unittest.TestCase):
    def setUp(self):
        self.lots, self.purchases = T.replay(json.loads(json.dumps(LEDGER)))

    def test_balances(self):
        self.assertEqual(self.lots["USD"].units, Decimal("209.38"))
        self.assertEqual(self.lots["EUR"].units, Decimal("0.52"))

    def test_fr6713_cost_bases(self):
        fr = next(p for p in self.purchases if p["id"] == "FR6713")
        self.assertEqual(fr["gross_brl"], Decimal("825.86"))
        self.assertEqual(fr["net_brl"], Decimal("784.57"))
        self.assertEqual(fr["promo_brl"], Decimal("41.29"))

    def test_promo_never_double_allocated(self):
        allocated = sum(p["promo_brl"] for p in self.purchases) + sum(l.promo for l in self.lots.values())
        self.assertAlmostEqual(float(allocated), 100.0, places=2)
        basis = sum(p["gross_brl"] for p in self.purchases) + sum(l.brl_cost for l in self.lots.values())
        self.assertAlmostEqual(float(basis), 2000.0, places=1)

    def test_rates(self):
        self.assertEqual(T.fmt_rate(self.lots["USD"].gross_rate), Decimal("5.5661"))
        self.assertEqual(T.fmt_rate(self.lots["USD"].net_rate), Decimal("5.2878"))

    def test_overspend_raises(self):
        lot = T.Lot("EUR", "1", "6")
        with self.assertRaises(ValueError):
            lot.take("2")

    def test_allowance(self):
        self.assertEqual(T.allowance(LEDGER["allowance_cycles"]), Decimal("10000.02"))

    def test_savings_metrics_kept_apart(self):
        s = T.savings_metrics(Decimal(945), Decimal("826.77"), Decimal("855.71"), Decimal("825.86"), Decimal("784.57"))
        self.assertEqual(s["advertised_fare_savings"], Decimal("118.23"))
        self.assertEqual(s["promotional_net_economic_savings"], Decimal("160.43"))
        self.assertEqual(len(s), 3)


class AppendOnlyLog(unittest.TestCase):
    def test_dedupe_and_provenance(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "log.jsonl"
            o = {"observed_at": "2026-12-02T13:18-03:00", "provider": "Ryanair Direct", "product": "FR6713 X", "fare_family": "Plus",
                 "currency": "EUR", "price": "136.48", "collection_method": "manual_user_observation", "timestamp_precision": "minute",
                 "source_evidence_type": "screenshot", "verification_status": "USER_REPORTED", "checkout_stage": "fare_selection"}
            self.assertEqual(L.append([o], p), 1)
            self.assertEqual(L.append([o], p), 0)
            self.assertEqual(L.append([dict(o, price="136.00")], p), 1)
            self.assertEqual(len(L.read(p)), 2)
            with self.assertRaises(ValueError):
                L.append([{"product": "no provenance"}], p)


class PaymentStatuses(unittest.TestCase):
    def test_matrix_uses_known_statuses(self):
        from flightintel.intel import procurement_report as R
        for row in R.payment_matrix():
            self.assertIn(row["status"], T.PAYMENT_STATUS)
            if row["status"] == "SUCCESSFUL":
                self.assertIsNone(row["actual_tax_charged"])   # warning displayed != tax charged


if __name__ == "__main__":
    unittest.main()
