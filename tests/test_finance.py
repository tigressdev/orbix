"""Travel Cost Intelligence (itinerary/costs.py): fixture-only invariants from the ORBIX 3.1 finance acceptance gates."""
import json
import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from flightintel.itinerary import costs as C  # noqa: E402

TODAY = date(2026, 12, 6)
# deterministic rates per USD: 1 USD = 0.8 EUR = 4.0 BRL = 80 RUB  ->  1 EUR = 5 BRL = 1.25 USD = 100 RUB
RATES = {"2026-12-05": {"EUR": Decimal("0.8"), "BRL": Decimal("4.0"), "RUB": Decimal("80")}}
PEOPLE = ["Helen", "Dmitriy"]


def snap(rates=RATES, ov=None):
    return C.fx_snapshot(rates, TODAY, ov)


def hotel(eid, amount, nights, guests=2, payer="Helen", ben=PEOPLE, kind="confirmed_booking", payments=(), **kw):
    return C.expense(eid, "lodging", native=amount, currency="EUR" if amount is not None else None, kind=kind, beneficiaries=ben, payer=payer,
                     quantity={"nights": nights, "guests": guests}, date_from="2027-02-16", date_to="2027-02-19", stay_id=eid, payments=payments,
                     shared=len(ben) > 1, equalizable=len(ben) > 1, extra={"hotel_id": eid, "city": eid}, **kw)


def eur(x):
    return x["EUR"]


class FX(unittest.TestCase):
    def test_four_currencies_from_one_snapshot(self):
        m = C.money(Decimal(10), snap())
        self.assertEqual(m, {"EUR": "10.00", "BRL": "50.00", "USD": "12.50", "RUB": "1000.00"})

    def test_missing_rate_is_null_for_that_currency_only(self):
        m = C.money(Decimal(10), snap({"2026-12-05": {"EUR": Decimal("0.8"), "BRL": Decimal("4.0")}}))
        self.assertIsNone(m["RUB"])
        self.assertEqual(m["BRL"], "50.00")

    def test_stale_rate_flagged_and_whatif_separate(self):
        s = snap({"2026-10-01": {"EUR": Decimal("0.8"), "BRL": Decimal("4"), "RUB": Decimal("80")}})
        self.assertTrue(s["currencies"]["EUR"]["stale"])
        w = snap(ov={"BRL": "6"})
        self.assertTrue(w["what_if"])
        self.assertEqual(C.money(Decimal(10), w)["BRL"], "75.00")
        with self.assertRaises(ValueError):
            snap(ov={"BRL": "0"})

    def test_rounding_only_at_the_boundary(self):
        rows = [C.expense(f"E{i}", "food", native="0.333", currency="EUR", kind="estimated", beneficiaries=["Helen"]) for i in range(3)]
        out = C.summarize(rows, PEOPLE, snap())
        self.assertEqual(eur(out["per_person"]["Helen"]["consumption"]["projected"]), "1.00")      # 0.999 -> 1.00, not 0.99


class Accommodation(unittest.TestCase):
    def test_room_night_person_night_and_weighted_average(self):
        rows = [hotel("H1", 120, 3), hotel("H2", 100, 1), hotel("H3", None, 2)]
        s = snap()
        C.summarize(rows, PEOPLE, s)
        a = C.accommodation(rows, PEOPLE, s)
        h1 = a["hotels"][0]
        self.assertEqual((eur(h1["room_night"]), eur(h1["person_night"]), eur(h1["per_person"]["Helen"])), ("40.00", "20.00", "60.00"))
        self.assertEqual(eur(a["weighted_person_night"]["Helen"]["value"]), "27.50")                # (60+50)/(3+1), not mean(20, 50)
        self.assertEqual(a["weighted_person_night"]["Helen"]["nights"], 4)                         # the unpriced stay is not in the denominator
        self.assertEqual(a["coverage"], {"nights_with_price": 4, "nights_total": 6, "solo_nights": 0, "shared_nights": 6})
        self.assertIsNone(eur(a["hotels"][2]["room_night"]))

    def test_solo_hotel_only_for_its_beneficiary_and_gift_outside_baseline(self):
        rows = [hotel("SOLO", 80, 2, guests=1, ben=["Helen"]), hotel("GIFT", 300, 1, ben=["Helen"], optional=True, gift={"from": "Dmitriy", "to": "Helen"})]
        out = C.summarize(rows, PEOPLE, snap())
        self.assertEqual(eur(out["per_person"]["Helen"]["consumption"]["projected"]), "80.00")
        self.assertEqual(eur(out["per_person"]["Dmitriy"]["consumption"]["projected"]), "0.00")
        self.assertIn({"expense_id": "GIFT", "why": "optional"}, out["excluded"])

    def test_unknown_guests_make_person_night_null(self):
        rows = [hotel("H1", 90, 3, guests=None)]
        s = snap()
        C.summarize(rows, PEOPLE, s)
        self.assertIsNone(eur(C.accommodation(rows, PEOPLE, s)["hotels"][0]["person_night"]))


class Settlement(unittest.TestCase):
    LEDGER = {"confirmed_commitments": {"settlement": {"from": "Dmitriy", "to": "Helen", "amount": "60.00"}},
              "projected_shared_costs": {"settlement": {"from": "Dmitriy", "to": "Helen", "amount": "60.00"}}}

    def test_shared_hotel_paid_by_helen(self):
        rows = [hotel("H1", 120, 3, payments=[{"payer": "Helen", "amount": 120, "currency": "EUR", "date": "2026-12-01"}])]
        out = C.summarize(rows, PEOPLE, snap(), self.LEDGER)
        h, d = out["per_person"]["Helen"], out["per_person"]["Dmitriy"]
        self.assertEqual((eur(h["consumption"]["confirmed"]), eur(d["consumption"]["confirmed"])), ("60.00", "60.00"))
        self.assertEqual(eur(h["payment_responsibility"]["confirmed"]), "120.00")
        self.assertEqual(eur(h["actual_paid"]), "120.00")
        self.assertEqual(out["settlement"]["confirmed_commitments"], {"from": "Dmitriy", "to": "Helen", "amount": "60.00"})
        self.assertEqual(eur(out["combined"]["consumption"]["confirmed"]), "120.00")                # the settlement never adds to spend
        self.assertEqual(eur(h["projected_net_after_settlement"]), "60.00")
        self.assertEqual(eur(d["projected_net_after_settlement"]), "60.00")

    def test_partial_payment_never_totals_more_than_the_booking(self):
        rows = [hotel("H1", 120, 3, payments=[{"payer": "Helen", "amount": 40, "currency": "EUR"}])]
        h = C.summarize(rows, PEOPLE, snap())["per_person"]["Helen"]
        self.assertEqual((eur(h["actual_paid"]), eur(h["confirmed_unpaid"])), ("40.00", "80.00"))
        self.assertEqual(eur(h["projected_out_of_pocket_before_settlement"]), "120.00")              # never 160

    def test_refund_and_overpayment_are_explicit(self):
        rows = [hotel("H1", 120, 3, payments=[{"payer": "Helen", "amount": 150, "currency": "EUR"}, {"payer": "Helen", "amount": 10, "currency": "EUR", "kind": "refund"}])]
        out = C.summarize(rows, PEOPLE, snap())
        self.assertEqual(eur(out["per_person"]["Helen"]["actual_paid"]), "140.00")
        self.assertEqual(out["combined"]["overpaid"], [{"expense_id": "H1", "amount_eur": "20.00"}])
        self.assertEqual(eur(out["per_person"]["Helen"]["confirmed_unpaid"]), "0.00")


class Transport(unittest.TestCase):
    def test_round_trip_bundle_once_and_no_segment_price(self):
        v = {"legs": [{"id": "F01", "kind": "flight", "date": "2027-02-11", "travelers": ["Helen"], "tracked": False},
                      {"id": "F08", "kind": "flight", "date": "2027-03-25", "travelers": ["Helen"], "tracked": False}]}
        fixed = {"purchased_ticket": {"total_brl": 4000}}
        ev = [{"expense_id": "B", "legs": ["F01", "F08"], "source": "fixed.purchased_ticket", "payer": "Helen", "paid_on": "2026-10-10"}]
        rows = C._anchor_rows(v, fixed, ev)
        self.assertEqual([r["expense_id"] for r in rows], ["B"])
        self.assertEqual(rows[0]["segment_prices"], {"F01": None, "F08": None})
        out = C.summarize(rows, PEOPLE, snap())
        self.assertEqual(eur(out["combined"]["consumption"]["confirmed"]), "800.00")

    def tracked(self):
        n = lambda a: {"kind": "observed", "native": {"amount": a, "currency": "EUR", "basis": "per_person"}, "observed_at": "2026-12-05T07:00", "provider": "x"}  # noqa: E731
        return {"legs": [
            {"id": "F05", "kind": "flight", "tracked": True, "travelers": PEOPLE, "alternative_group": "G", "prices": {"latest": n("100")}, "date": "2027-03-08"},
            {"id": "T07", "kind": "rail", "tracked": True, "travelers": PEOPLE, "alternative_group": "G", "comparison_only": True, "date": "2027-03-08"},
            {"id": "F03", "kind": "flight", "tracked": True, "travelers": ["Helen"], "prices": {"latest": n("500"), "target": {"native": {"amount": "400", "currency": "EUR"}}}, "date": "2027-02-14"}]}

    def test_exclusive_alternatives_never_sum(self):
        rows = C._tracked_rows(self.tracked())
        base = C.summarize(rows, PEOPLE, snap())
        self.assertEqual(eur(base["combined"]["consumption"]["projected"]), "700.00")              # F05 (2 x 100) + F03 500; T07 out
        self.assertIn({"expense_id": "EXP_T07", "why": "alternative not selected"}, base["excluded"])
        alt = C.apply_overrides(rows, {"alternatives": {"G": "T07"}, "prices": {"EXP_T07": {"amount": 120, "currency": "EUR"}}})
        out = C.summarize(alt, PEOPLE, snap())
        self.assertEqual(eur(out["combined"]["consumption"]["projected"]), "620.00")               # T07 120 + F03 500; F05 out
        self.assertEqual(rows[0]["selected"], True)                                                  # the source rows are untouched

    def test_single_fare_not_extrapolated_and_target_separate(self):
        rows = C._tracked_rows(self.tracked())
        f03 = next(r for r in rows if r["expense_id"] == "EXP_F03")
        self.assertEqual(f03["native"]["amount"], Decimal("500"))                                    # one traveler: one fare
        t = C.apply_overrides(rows, {"use_targets": True})
        self.assertEqual(next(r for r in t if r["expense_id"] == "EXP_F03")["kind"], "target")
        self.assertEqual(f03["kind"], "observed")

    def test_unknown_stays_unknown_and_unpaid_payer_explicit(self):
        rows = C._tracked_rows({"legs": [{"id": "T01", "kind": "rail", "tracked": True, "travelers": PEOPLE, "reference": {"price_range": [445, 533], "currency": "CNY"}}]})
        out = C.summarize(rows, PEOPLE, snap())
        self.assertEqual(out["combined"]["unknown_items"], ["EXP_T01"])
        self.assertEqual(eur(out["combined"]["consumption"]["projected"]), "0.00")
        self.assertFalse(out["per_person"]["Helen"]["complete"])
        self.assertIn("reference range has no price basis", rows[0]["notes"][0])

    def test_scenario_cannot_change_confirmed_bookings(self):
        rows = [hotel("H1", 120, 3)]
        with self.assertRaises(ValueError):
            C.apply_overrides(rows, {"prices": {"H1": {"amount": 1}}})


class Reconciliation(unittest.TestCase):
    def test_allocated_plus_unallocated_equals_combined_and_categories_reconcile(self):
        rows = [hotel("H1", 120, 3), C.expense("X", "fees", native=30, currency="EUR", kind="estimated", beneficiaries=[]),
                C.expense("F", "flight", native=200, currency="EUR", kind="observed", beneficiaries=["Dmitriy"], payer="Dmitriy")]
        out = C.summarize(rows, PEOPLE, snap())
        self.assertEqual(eur(out["combined"]["consumption"]["projected"]), "350.00")
        self.assertEqual(eur(out["combined"]["unallocated"]["projected"]), "30.00")
        self.assertEqual(out["combined"]["reconciliation_difference_eur"]["projected"], "0.00")
        cats = sum(Decimal(eur(v)) for p in PEOPLE for v in out["per_person"][p]["by_category"].values())
        self.assertEqual(cats + Decimal("30"), Decimal("350"))


class Assumptions(unittest.TestCase):
    def test_validation(self):
        ok = C.validate_assumptions([{"id": "ASM_1", "category": "food", "amount": 30, "currency": "EUR", "basis": "per_person_day", "days": 10}], PEOPLE)
        self.assertEqual(ok[0]["id"], "ASM_1")
        for bad in ([{"id": "x", "category": "food"}], [{"id": "ASM_1", "category": "yacht"}], [{"id": "ASM_1", "category": "food", "amount": -1, "currency": "EUR"}],
                    [{"id": "ASM_1", "category": "food", "amount": 1, "currency": "XXX"}], [{"id": "ASM_1", "category": "food", "travelers": ["Bob"]}]):
            with self.assertRaises(ValueError):
                C.validate_assumptions(bad, PEOPLE)

    def test_assumptions_are_optional_until_a_scenario_includes_them(self):
        rows = C._assumption_rows([{"id": "ASM_1", "category": "food", "amount": 30, "currency": "EUR", "basis": "per_person_day", "days": 10}], PEOPLE)
        self.assertEqual(rows[0]["native"]["amount"], Decimal("600"))
        self.assertEqual(eur(C.summarize(rows, PEOPLE, snap())["combined"]["consumption"]["projected"]), "0.00")
        inc = C.summarize(C.apply_overrides(rows, {"include_optional": True}), PEOPLE, snap())
        self.assertEqual(eur(inc["combined"]["consumption"]["projected"]), "600.00")


class RealManifest(unittest.TestCase):
    """The live manifest through the API builder: invariants only (amounts change as prices are observed)."""
    @classmethod
    def setUpClass(cls):
        from flightintel.intel import api
        cls.out = json.loads(json.dumps(api.itinerary_finance()))

    def test_bundle_once_gift_out_f05_t07_exclusive(self):
        ids = [r["expense_id"] for r in self.out["expense_rows"]]
        self.assertEqual(ids.count("EXP_F01_F08_BUNDLE"), 1)
        self.assertNotIn("EXP_F01", ids)
        self.assertNotIn("EXP_F08", ids)
        ex = {e["expense_id"]: e["why"] for e in self.out["excluded"]}
        self.assertEqual(ex.get("EXP_H_MOSCOW_NATIONAL"), "optional")
        self.assertEqual(ex.get("EXP_T07"), "alternative not selected")
        self.assertNotIn("EXP_F05", ex)

    def test_reconciles_and_keeps_ledger_views(self):
        self.assertEqual(self.out["combined"]["reconciliation_difference_eur"], {"confirmed": "0.00", "projected": "0.00"})
        self.assertEqual(set(self.out["ledger_views"]), {"actual_paid", "confirmed_commitments", "projected_shared_costs", "ownership_target"})
        for p in ("Helen", "Dmitriy"):
            self.assertEqual(set(self.out["per_person"][p]["consumption"]["projected"]), {"EUR", "BRL", "USD", "RUB"})
            self.assertFalse(self.out["per_person"][p]["complete"])                                   # unknown hotels and trains remain

    def test_no_private_identifiers(self):
        raw = json.dumps(self.out)
        for s in ("999-4894680648", "Revolut", "26F", "passport"):
            self.assertNotIn(s, raw)


if __name__ == "__main__":
    unittest.main()
