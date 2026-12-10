"""Itinerary manifest (ORBIX 3, schema 2.0): schema mapping, route continuity, contingencies, critical constraints, pricing
normalization, price kinds, rail booking windows and reference sampling, payment ledger views, images, share view,
excluded-route deactivation and preservation of the historical CA720 dataset."""
import hashlib
import copy
import json
import sqlite3
import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]

from flightintel import planner  # noqa: E402
from flightintel.core import SCHEMA, load_config  # noqa: E402
from flightintel.intel import observations_log as L  # noqa: E402
from flightintel.itinerary import assets, compare, costs, ledger, manifest as M, migrate, pricing, rail, tracking, validate, view  # noqa: E402

MAN = M.load()
CFG = load_config()
RATES = {"2026-12-01": {"EUR": Decimal("0.9"), "BRL": Decimal("5.0"), "CNY": Decimal("7.0"), "RUB": Decimal("80")}}
TODAY = date(2026, 12, 5)


def codes(issues):
    return {i["code"] for i in issues}


def errors(m):
    return [i for i in validate.validate(m)["issues"] if i["severity"] == "error"]


def empty_db():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.executescript(SCHEMA)
    return c


class Manifest(unittest.TestCase):
    def test_stable_unique_ids(self):
        ids = M.ids(MAN)
        for i in ("S01", "S11", "S12", "F01", "F03", "F07", "F08", "T01", "T07", "X01", "X02", "X03", "X04", "H_FENGHUANG_01",
                  "H_BEIJING_01", "H_MOSCOW_01", "H_MOSCOW_NATIONAL"):
            self.assertIn(i, ids)
        bad = copy.deepcopy(MAN)
        bad["rail_tracking"][1]["id"] = "T01"
        with self.assertRaises(ValueError):
            M.ids(bad)

    def test_real_manifest_has_no_errors(self):
        self.assertEqual(errors(MAN), [])

    def test_fenghuang_detail_merged(self):
        h = {x["id"]: x for x in M.hotels(MAN)}["H_FENGHUANG_01"]
        self.assertEqual((h["checkin"], h["checkout"], h["nights"], h["payer"]), ("2027-02-26", "2027-02-28", 2, "Helen"))
        self.assertTrue(h["river_view"] and h["private_balcony"] and h["prepayment_required"])


class RouteContinuity(unittest.TestCase):
    def test_every_consecutive_stay_has_a_leg_on_the_departure_day(self):
        ss = M.stays(MAN)
        for a, b in zip(ss, ss[1:]):
            legs = [lg for lg in M.legs(MAN) if (lg.get("connects") or [])[:2] == [a["id"], b["id"]] and lg["kind"] != "transfer"]
            self.assertTrue(legs, f"{a['id']}->{b['id']}")
            self.assertTrue(any(a["departure"] in M.leg_dates(lg) for lg in legs))

    def test_gap_and_overlap_are_errors(self):
        m = copy.deepcopy(MAN)
        m["itinerary"][3]["arrival"] = "2027-02-23"                     # Zhangjiajie one day late
        m["itinerary"][3]["nights"] = 2
        self.assertIn("UNCOVERED_NIGHT", codes(errors(m)))
        m = copy.deepcopy(MAN)
        m["itinerary"][3]["arrival"] = "2027-02-21"
        m["itinerary"][3]["nights"] = 4
        self.assertIn("STAY_OVERLAP", codes(errors(m)))

    def test_budapest_beijing_night_is_spent_on_board(self):
        # since 2026-12-10 F03 (Turkish BUD-IST-PEK) is bought and lands 15 Feb 05:10: the 14->15 night is on board, not a gap
        issues = validate.validate(MAN)["issues"]
        self.assertFalse([i for i in issues if i["code"] in ("ARRIVAL_CONTINGENCY", "UNCOVERED_NIGHT", "STAY_GAP", "NO_CONNECTING_LEG")])
        m = copy.deepcopy(MAN)
        f03 = next(a for a in m["anchors"] if a["id"] == "F03")
        f03.pop("scheduled_local"); f03["arrive_local"] = "2027-02-14T23:00"   # a same-day arrival would leave the night uncovered
        m["itinerary"][1].pop("arrival_depends_on")
        self.assertIn("UNCOVERED_NIGHT", codes(errors(m)))

    def test_madrid_arrival_unknown_until_f07(self):
        i = next(i for i in validate.validate(MAN)["issues"] if i["code"] == "ARRIVAL_UNKNOWN")
        self.assertEqual((i["severity"], i["ids"]), ("unverified", ["S12", "F07"]))

    def test_nights_must_match_dates(self):
        m = copy.deepcopy(MAN)
        m["itinerary"][2]["nights"] = 2
        self.assertIn("NIGHTS_MISMATCH", codes(errors(m)))

    def test_hotel_continuity_double_booking_and_outside_stay(self):
        m = copy.deepcopy(MAN)
        bol = lambda m: next(h for h in m["hotels"] if h["id"] == "H_NANJING_02")  # noqa: E731
        bol(m)["checkin"] = "2027-02-19"                                 # Bolanting overlaps Shiguang on the 19th
        self.assertIn("HOTEL_DOUBLE_BOOKED", codes(errors(m)))
        m = copy.deepcopy(MAN)
        bol(m)["checkout"] = "2027-02-23"
        self.assertIn("HOTEL_OUTSIDE_STAY", codes(errors(m)))

    def test_nanjing_hotels_hand_over_without_gap(self):
        issues = validate.validate(MAN)["issues"]
        self.assertFalse([i for i in issues if i["code"] == "NIGHTS_WITHOUT_HOTEL" and "S03" in i["ids"]])

    def test_beijing_arrival_fixed_by_turkish(self):
        sc = validate.beijing_scenarios(MAN)
        self.assertEqual(len(sc), 1)                                                  # one flight date: F03 is bought
        self.assertEqual((sc[0]["flight_date"], sc[0]["beijing_arrival"], sc[0]["nights"]), ("2027-02-14", "2027-02-15", 4))
        self.assertEqual(sc[0]["uncovered_nights"], [])                               # 15-16 Feb has its own obligation record
        self.assertEqual(sc[0]["budapest_uncovered_nights"], [])
        s02 = next(s for s in M.stays(MAN) if s["id"] == "S02")
        self.assertEqual((s02["arrival"], s02["departure"], s02["nights"]), ("2027-02-15", "2027-02-19", 4))

    def test_contingencies_are_derived_not_applied(self):
        c = {x["id"]: x for x in validate.contingencies(MAN)}
        self.assertEqual(c["C01"]["state"], "triggered")
        self.assertEqual(c["C01"]["derived"], [{"beijing_arrival": "2027-02-15", "obligations": [
            {"id": "H_BEIJING_02", "checkin": "2027-02-15", "checkout": "2027-02-16", "booking_status": "undecided"}]}])
        self.assertEqual(c["C02"]["state"], "not_triggered")
        self.assertEqual(c["C03"]["state"], "open")
        self.assertEqual(c["C04"]["state"], "pending_f07")
        by = {x["flight_date"]: x for x in c["C04"]["derived"]}
        self.assertEqual(by["2027-03-20"]["moscow_uncovered_nights"], [])
        self.assertEqual(by["2027-03-22"]["moscow_uncovered_nights"], ["2027-03-20", "2027-03-21"])
        self.assertEqual(by["2027-03-24"]["madrid_nights"], ["2027-03-24"])
        self.assertEqual(c["C04"]["f08_ticket_routing"], "unverified")
        anjia = {h["id"]: h for h in M.hotels(MAN)}["H_BEIJING_01"]
        self.assertEqual((anjia["checkin"], anjia["checkout"]), ("2027-02-16", "2027-02-19"))   # C01: never change Anjia

    def test_unknown_times_are_unverified_never_passed(self):
        issues = validate.validate(MAN)["issues"]
        self.assertTrue(any(i["code"] == "CONNECTION_TIME_UNKNOWN" and i["severity"] == "unverified" for i in issues))

    def test_known_short_connection_is_an_error(self):
        m = copy.deepcopy(MAN)
        m["rail_tracking"][3]["arrive_local"] = "2027-02-28T12:00"         # T04 -> X01
        m["transfers"][0]["depart_local"] = "2027-02-28T11:00"
        self.assertIn("CONNECTION_IMPOSSIBLE", codes(errors(m)))


class CriticalConstraints(unittest.TestCase):
    def test_constraints_hold(self):
        by = {s["destination"]: s for s in M.stays(MAN)}
        self.assertEqual(by["Yangshuo"]["nights"], 2)
        self.assertEqual(by["Guangzhou"]["nights"], 3)
        self.assertEqual(by["Shenzhen"]["nights"], 3)
        self.assertTrue(by["Nanjing"]["arrival"] <= "2027-02-20" < by["Nanjing"]["departure"])
        self.assertEqual((by["Shanghai"]["arrival"], by["Shanghai"]["departure"]), ("2027-03-08", "2027-03-16"))
        h = {x["id"]: x for x in M.hotels(MAN)}["H_MOSCOW_NATIONAL"]
        self.assertEqual((h["checkin"], h["checkout"]), ("2027-03-19", "2027-03-20"))

    def test_breaking_each_constraint_is_detected(self):
        cases = [(6, "departure", "2027-03-03", "EXACT_NIGHTS"),            # Yangshuo 3 nights
                 (9, "arrival", "2027-03-09", "FIXED_ARRIVAL"),
                 (9, "departure", "2027-03-15", "FIXED_DEPARTURE")]
        for idx, field, val, code in cases:
            m = copy.deepcopy(MAN)
            m["itinerary"][idx][field] = val
            self.assertIn(code, codes(errors(m)), code)

    def test_no_travel_on_birthday(self):
        m = copy.deepcopy(MAN)
        m["flight_tracking"][3]["alternative_dates"] = ["2027-03-14"]
        self.assertIn("TRAVEL_ON_BIRTHDAY", codes(errors(m)))

    def test_shenzhen_is_exactly_three_nights(self):
        m = copy.deepcopy(MAN)
        m["itinerary"][8]["departure"] = "2027-03-07"
        self.assertIn("EXACT_NIGHTS", codes(errors(m)))


class PricingNormalization(unittest.TestCase):
    def test_per_person_flight_to_party_and_currencies(self):
        n = pricing.normalize({"kind": "observed", "amount": "500", "currency": "USD", "observed_at": "2026-12-01T10:00-03:00",
                               "item_kind": "flight", "pax_basis": "per_person", "includes_taxes": True, "baggage_kg": 23},
                              RATES, travelers=2, today=TODAY)
        self.assertEqual(n["per_person"]["EUR"], Decimal("450.00"))
        self.assertEqual(n["party_total"]["USD"], Decimal("1000.00"))
        self.assertEqual(n["party_total"]["BRL"], Decimal("5000.00"))
        self.assertEqual(n["party_total"]["CNY"], Decimal("7000.00"))
        self.assertEqual(n["completeness"], "complete")
        self.assertEqual(n["fx_rate_day"], "2026-12-01")

    def test_hotel_per_room_split_per_person_and_night(self):
        h = {x["id"]: x for x in M.hotels(MAN)}["H_FENGHUANG_01"]
        n = pricing.normalize(pricing.hotel_price_records(h)[0], RATES, travelers=2, today=TODAY)
        self.assertEqual(n["native"]["amount"], Decimal("75.00"))
        self.assertEqual(n["per_person"]["native"], Decimal("37.50"))
        self.assertEqual(n["per_night"]["EUR"], Decimal("37.50"))

    def test_unknown_components_make_a_lower_bound(self):
        n = pricing.normalize({"kind": "observed", "amount": 300, "currency": "USD", "observed_at": "2026-12-01", "item_kind": "flight"},
                              RATES, today=TODAY)
        self.assertEqual(n["completeness"], "lower_bound")
        self.assertIn("taxes", n["unknown_components"])
        self.assertIn("checked_baggage", n["unknown_components"])
        n = pricing.normalize({"kind": "observed", "amount": 300, "currency": "USD", "observed_at": "2026-12-01", "item_kind": "flight",
                               "includes_taxes": True, "baggage_kg": 15}, RATES, today=TODAY)
        self.assertEqual(n["unknown_components"], ["checked_baggage_upgrade"])

    def test_missing_rate_is_unknown_not_zero(self):
        n = pricing.normalize({"kind": "observed", "amount": 100, "currency": "HUF", "observed_at": "2026-12-01", "item_kind": "hotel"},
                              RATES, today=TODAY)
        self.assertIsNone(n["party_total"]["EUR"])
        self.assertIn("fx_rate", n["unknown_components"])

    def test_price_kinds_are_distinct_and_never_live(self):
        old = pricing.normalize({"kind": "observed", "amount": 1, "currency": "USD", "observed_at": "2026-11-01"}, RATES, today=TODAY)
        fresh = pricing.normalize({"kind": "observed", "amount": 1, "currency": "USD", "observed_at": "2026-12-03"}, RATES, today=TODAY)
        undated = pricing.normalize({"kind": "observed", "amount": 140, "currency": "USD"}, RATES, today=TODAY)
        target = pricing.normalize({"kind": "target", "amount": 550, "currency": "USD"}, RATES, today=TODAY)
        booked = pricing.normalize({"kind": "confirmed_booking", "amount": 85.01, "currency": "EUR", "item_kind": "hotel"}, RATES, today=TODAY)
        self.assertEqual([x["kind"] for x in (old, fresh, undated, target, booked)],
                         ["historical_reference", "observed", "historical_reference", "target", "confirmed_booking"])
        self.assertEqual([x["live_availability"] for x in (old, fresh, undated, target, booked)], [False, False, False, False, True])
        with self.assertRaises(ValueError):
            pricing.classify({"kind": "guess"})

    def test_confirmed_reservation_never_overwritten_by_offer(self):
        anjia = {x["id"]: x for x in M.hotels(MAN)}["H_BEIJING_01"]
        out = pricing.apply_offer(anjia, {"kind": "estimated", "amount": 40, "currency": "EUR", "provider": "guide"})
        self.assertEqual((out["amount"], out["currency"], out["booking_status"]), (85.01, "EUR", "confirmed"))
        self.assertEqual(len(out["offers"]), 1)
        pending = {x["id"]: x for x in M.hotels(MAN)}["H_GUANGZHOU_01"]
        self.assertEqual(pricing.apply_offer(pending, {"kind": "observed", "amount": 95, "currency": "EUR"})["amount"], 95)
        with self.assertRaises(ValueError):
            pricing.apply_offer(pending, {"kind": "confirmed_booking", "amount": 1, "currency": "EUR"})


class RailBookingWindow(unittest.TestCase):
    def test_before_window_is_not_sold_out(self):
        s = rail.status("2027-02-19", today=TODAY, window_days=15, observation={"availability": "No tickets", "observed_at": "2026-12-05"})
        self.assertEqual(s["state"], "not_yet_on_sale")
        self.assertEqual(s["opens_on"], "2027-02-05")
        self.assertEqual(s["days_until_open"], 62)

    def test_window_edges(self):
        self.assertEqual(rail.status("2027-02-19", today=date(2027, 2, 4))["state"], "not_yet_on_sale")
        self.assertEqual(rail.status("2027-02-19", today=date(2027, 2, 5))["state"], "unknown_until_verified")
        self.assertEqual(rail.status("2027-02-19", today=date(2027, 2, 5))["mode"], "availability_tracking")
        self.assertEqual(rail.status("2027-02-19", today=date(2027, 2, 4))["mode"], "reference_only")
        self.assertEqual(rail.status("2027-02-19", today=date(2027, 2, 20))["state"], "departed")

    def test_sold_out_only_after_sales_open(self):
        obs = {"availability": "售罄", "observed_at": "2027-02-06"}
        self.assertEqual(rail.status("2027-02-19", today=date(2027, 2, 6), observation=obs)["state"], "sold_out")
        stale = {"availability": "sold out", "observed_at": "2027-01-20"}             # read before sales opened
        self.assertEqual(rail.status("2027-02-19", today=date(2027, 2, 6), observation=stale)["state"], "unknown_until_verified")
        self.assertEqual(rail.status("2027-02-19", today=date(2027, 2, 6), observation={"seats": 4, "observed_at": "2027-02-06"})["state"], "limited")

    def test_all_manifest_trains_not_yet_on_sale_today(self):
        states = {r["id"]: r["state"] for r in rail.schedule(MAN, TODAY)}
        self.assertEqual(set(states.values()), {"not_yet_on_sale"})
        self.assertEqual(len(states), 7)

    def test_reference_sample_date_same_weekday_within_visible_range(self):
        self.assertEqual(rail.sample_date("2027-02-19", "2027-02-03"), "2027-01-29")            # Friday -> Friday
        self.assertEqual(date.fromisoformat("2027-01-29").weekday(), date.fromisoformat("2027-02-19").weekday())
        self.assertEqual(rail.sample_date("2027-02-03", "2027-02-10"), "2027-02-03")
        r = {x["id"]: x for x in rail.schedule(MAN, TODAY, samples=[])}
        self.assertEqual(r["T04"]["suggested_sample_date"], "2027-01-31")
        self.assertEqual(r["T04"]["reference"]["train"], "D3969")
        self.assertFalse(r["T04"]["preferred_train_verified"])

    def test_sample_availability_never_copied_to_target(self):
        sample = {"id": "T01", "sample_travel_date": "2027-01-29", "target_travel_date": "2027-02-19", "observed_at": "2026-12-06T09:00-03:00",
                  "provider": "Trip.com", "train_number": "G1", "departure_local": "08:00", "arrival_local": "12:00", "class": "2nd",
                  "original_amount": 445, "currency": "CNY", "availability_on_sample_date": "sold out"}
        for today in (TODAY, date(2027, 2, 6)):
            r = {x["id"]: x for x in rail.schedule(MAN, today, samples=[sample])}
            self.assertNotEqual(r["T01"]["state"], "sold_out")
            self.assertEqual(r["T01"]["samples"], [sample])
        with self.assertRaises(ValueError):
            rail.check_sample(dict(sample, sample_travel_date="2027-02-19"))
        with self.assertRaises(ValueError):
            rail.check_sample({k: v for k, v in sample.items() if k != "provider"})


class PaymentBalance(unittest.TestCase):
    def test_views_reproduce_the_manifest_snapshot(self):
        r = ledger.balance(MAN, RATES)                         # planning FX of the manifest snapshot (BRL pivot), not the cached RATES
        self.assertEqual(r["actual_paid"]["shared_by"], {"Helen": "0.00", "Dmitriy": "77.21"})            # Bolanting voucher only
        self.assertIsNone(r["actual_paid"]["settlement"])                                                 # Shiguang/Shile payment unknown
        self.assertEqual(sorted(r["actual_paid"]["unverified_payment"]), ["H_NANJING_01", "H_ZHANGJIAJIE_01"])
        self.assertFalse(r["actual_paid"]["complete"])
        self.assertEqual(r["confirmed_commitments"]["shared_by"], {"Helen": "108.35", "Dmitriy": "118.95"})
        self.assertEqual(r["confirmed_commitments"]["settlement"], {"from": "Helen", "to": "Dmitriy", "amount": "5.30"})
        p = r["projected_shared_costs"]                                                                   # + Fenghuang 75 and Guangzhou 89 references
        self.assertEqual((p["total"], p["shared_by"]["Helen"], p["shared_by"]["Dmitriy"]), ("391.30", "183.35", "207.95"))
        self.assertEqual(sorted(p["hotels"]), sorted(["H_BEIJING_01", "H_NANJING_01", "H_NANJING_02", "H_ZHANGJIAJIE_01", "H_FENGHUANG_01", "H_GUANGZHOU_01"]))
        t = r["ownership_target"]
        self.assertEqual(sorted(t["unknown_amount"]), ["H_SHENZHEN_01", "H_YANGSHUO_01"])
        self.assertEqual(t["target_share"], {"Helen": "195.65", "Dmitriy": "195.65"})
        self.assertFalse(t["complete"])
        for v in ledger.VIEWS:                                                                            # no projection, target or
            self.assertFalse(r[v]["is_debt"], v)                                                           # unverified cash is a debt

    def test_accommodation_ledger_brl_eur_rub(self):
        L = costs.accommodation_ledger(MAN, RATES)
        c = L["confirmed_commitments"]
        self.assertEqual(costs.check_snapshot(MAN, L), [])
        self.assertEqual((c["nights"], c["guest_nights"]), (9, 18))
        self.assertEqual(c["total"], {"BRL": "1400.28", "EUR": "227.30", "RUB": "20490.97"})
        self.assertEqual(c["by_person"]["Helen"], {"BRL": "667.51", "EUR": "108.35", "RUB": "9767.95"})
        self.assertEqual(c["by_person"]["Dmitriy"], {"BRL": "732.77", "EUR": "118.95", "RUB": "10723.02"})
        self.assertEqual(c["per_person_equal_share"]["BRL"], "700.14")
        self.assertEqual((c["per_room_night"]["BRL"], c["per_person_night"]["BRL"]), ("155.59", "77.79"))
        self.assertEqual(c["equalization"], {"from": "Helen", "to": "Dmitriy", "amount": {"BRL": "32.63", "EUR": "5.30", "RUB": "477.53"},
                                             "kind": "illustrative_not_debt"})
        self.assertEqual(c["shares_pct"], {"Helen": "47.67", "Dmitriy": "52.33"})
        rows = {x["id"]: x for x in L["rows"]}
        self.assertEqual(rows["H_NANJING_02"]["original"], {"amount": "6960.69", "currency": "RUB", "kind": "confirmed_booking"})
        self.assertEqual(rows["H_NANJING_02"]["normalized"]["BRL"], "475.67")
        self.assertEqual(rows["H_BEIJING_01"]["per_person_night"]["BRL"], "87.28")
        self.assertIsNone(rows["H_YANGSHUO_01"]["normalized"]["BRL"])                                    # unknown is never zero
        paid = L["actual_paid_verified"]
        self.assertIsNone(paid["by_person"]["Helen"])                                                     # nothing verified: null, not 0
        self.assertEqual(paid["by_person"]["Dmitriy"]["RUB"], "6960.69")
        self.assertEqual(paid["scheduled"], [{"id": "H_BEIJING_01", "date": "2027-02-13"}])               # scheduled is not paid
        self.assertFalse(paid["complete"])
        self.assertEqual(L["views"]["projected_shared_costs"]["total"], {"BRL": "2410.58", "EUR": "391.30", "RUB": "35275.29"})
        self.assertEqual({x["id"] for x in L["excluded"]}, {"H_BEIJING_02", "H_BUDAPEST_01", "H_MOSCOW_01", "H_MOSCOW_NATIONAL"})

    def test_confirmed_booking_is_not_paid_and_unknown_is_not_zero(self):
        m = copy.deepcopy(MAN)
        sh = next(h for h in m["hotels"] if h["id"] == "H_ZHANGJIAJIE_01")
        self.assertEqual((sh["booking_status"], sh["payment_status"]), ("confirmed", "unknown"))
        sh["amount"] = None                                                                              # price unknown -> commitments incomplete
        L = costs.accommodation_ledger(m, RATES)
        self.assertIsNone(L["confirmed_commitments"]["total"]["BRL"])
        self.assertFalse(L["confirmed_commitments"]["complete"])

    def test_gift_and_solo_costs_are_outside_equalization(self):
        r = ledger.balance(MAN, RATES)
        self.assertEqual([g["id"] for g in r["gifts"]], ["H_MOSCOW_NATIONAL"])
        self.assertEqual((r["gifts"][0]["gift_from"], r["gifts"][0]["gift_to"], r["gifts"][0]["optional"]), ("Dmitriy", "Helen", True))
        self.assertEqual(sorted(x["id"] for x in r["solo_costs"]), ["H_BEIJING_02", "H_BUDAPEST_01", "H_MOSCOW_01"])
        for v in ledger.VIEWS:
            self.assertNotIn("H_MOSCOW_NATIONAL", r[v]["hotels"] + r[v]["unknown_amount"] + r[v]["unassigned_payer"])
        m = copy.deepcopy(MAN)                                              # even with a price and a payer the gift never counts
        nat = next(h for h in m["hotels"] if h["id"] == "H_MOSCOW_NATIONAL")
        nat.update(amount=600, currency="EUR", payer="Dmitriy", booking_status="confirmed")
        self.assertEqual(ledger.balance(m, RATES)["confirmed_commitments"]["shared_by"], r["confirmed_commitments"]["shared_by"])
        self.assertEqual(costs.accommodation_ledger(m, RATES)["confirmed_commitments"]["total"]["BRL"], "1400.28")

    def test_deferred_payments_listed(self):
        r = ledger.balance(MAN, RATES)
        d = {x["id"]: x for x in r["deferred_payments"]}
        self.assertEqual((d["H_BEIJING_01"]["payment_status"], d["H_BEIJING_01"]["payment_date"]), ("scheduled", "2027-02-13"))
        self.assertEqual(d["H_NANJING_01"]["payment_status"], "unknown")
        self.assertEqual(d["H_ZHANGJIAJIE_01"]["payment_status"], "unknown")
        self.assertNotIn("H_NANJING_02", d)                                                               # Bolanting is paid

    def test_ledger_mismatch_is_an_error(self):
        m = copy.deepcopy(MAN)
        m["financial_ledger"]["snapshot"]["confirmed_commitments"]["Dmitriy"]["BRL"] = 700
        self.assertIn("LEDGER_SNAPSHOT_MISMATCH", codes(errors(m)))
        self.assertNotIn("LEDGER_SNAPSHOT_MISMATCH", codes(errors(MAN)))

    def test_split_must_sum_to_one_and_payer_known(self):
        m = copy.deepcopy(MAN)
        m["monitoring"]["payment_split"] = {"Helen": 0.6, "Dmitriy": 0.6}
        with self.assertRaises(ValueError):
            ledger.balance(m, RATES)
        m = copy.deepcopy(MAN)
        m["hotels"][3]["payer"] = "Someone"
        with self.assertRaises(ValueError):
            ledger.balance(m, RATES)

    def test_even_payments_settle_to_zero(self):
        m = copy.deepcopy(MAN)
        base = next(h for h in MAN["hotels"] if h["id"] == "H_BEIJING_01")
        m["hotels"] = [dict(base, amount=100, currency="EUR", payer="Helen"), dict(base, id="H_BEIJING_02", amount=100, currency="EUR", payer="Dmitriy")]
        self.assertIsNone(ledger.balance(m, RATES)["confirmed_commitments"]["settlement"])


class FlightVsRail(unittest.TestCase):
    def test_door_to_door_and_missing_prices(self):
        c = compare.compare_group(MAN, "G_SZ_SH")
        by = {o["id"]: o for o in c["options"]}
        self.assertEqual(by["F05"]["door_to_door_min"], 400)
        self.assertEqual(by["T07"]["door_to_door_min"], 575)                 # manifest reference 450-690 min, lower bound
        self.assertEqual(c["verdict"]["fastest"], "F05")
        self.assertEqual(c["verdict"]["lowest_risk"], "T07")
        self.assertIsNone(c["verdict"]["recommendation"])                    # prices unknown: no recommendation
        self.assertIn("F05:price", c["missing"])

    def test_luggage_fee_changes_the_cheapest(self):
        m = copy.deepcopy(MAN)
        m["mode_profiles"]["G_SZ_SH"]["F05"]["checked_bag_included"] = False
        c = compare.compare_group(m, "G_SZ_SH", prices={"F05": 60, "T07": 70}, bag_fee_eur=25)
        self.assertEqual(c["verdict"]["cheapest"], "T07")
        self.assertEqual(c["verdict"]["recommendation"], "T07")


class ExcludedRoutes(unittest.TestCase):
    def test_matcher(self):
        for v in ("CTU", "TFU", "HKG", "BKK", "DMK", "Chengdu East", "Hong Kong West Kowloon", "Wangxian Valley", "PEK,CTU"):
            self.assertTrue(M.is_excluded(MAN, v, airports=CFG["airports"]), v)
        for v in ("PEK", "PVG,SHA", "Guilin North", "Shanghai Hongqiao", "Moscow"):
            self.assertFalse(M.is_excluded(MAN, v, airports=CFG["airports"]), v)

    def test_active_jobs_come_from_manifest(self):
        jobs = planner.active_jobs(CFG)
        self.assertEqual({j.stage for j in jobs}, {"F04", "F05", "F06", "F07"})     # F03 bought 2026-12-10: never searched again
        self.assertEqual(len([j for j in jobs if j.stage == "F07"]), 5)           # 20..24 March
        self.assertFalse([j for j in jobs if j.origin.startswith("BUD")])

    def test_no_excluded_destination_in_any_active_search(self):
        r = tracking.audit_active(CFG, MAN, empty_db())
        self.assertTrue(r["ok"], r["violations"])
        self.assertIn("tools/fare_collector queue", r["sources"])

    def test_legacy_grid_and_queue_drop_excluded_even_on_request(self):
        import fare_collector as fc
        ap = CFG["airports"]
        for j in planner.expand(CFG):
            self.assertFalse(M.is_excluded(MAN, j.origin, j.destination, airports=ap))
        reqs = [{"origin_city": "BEIJING", "dest_city": "CHENGDU", "date": "2027-02-20"},
                {"origin_city": "SHENZHEN", "dest_city": "HONG_KONG", "date": "2027-03-06"},
                {"origin_city": "SHANGHAI", "dest_city": "MOSCOW", "date": "2027-03-16"}]
        q = fc.build_queue(CFG, empty_db(), corridors=False, requests=reqs)
        cities = {c for j in q for c in (j["origin_city"], j["dest_city"])}
        self.assertFalse(cities & {"CHENGDU", "HONG_KONG", "BANGKOK"})
        self.assertIn(("SHANGHAI", "MOSCOW", "2027-03-16"), {(j["origin_city"], j["dest_city"], j["date"]) for j in q})

    def test_migration_is_idempotent_and_disables_not_deletes(self):
        trip = json.loads((ROOT / "config/trip.json").read_text(encoding="utf-8"))
        _, changes = migrate.plan(trip, MAN, CFG["airports"])
        self.assertEqual(changes, [])
        st = {s["id"]: s for s in trip["stages"]}
        self.assertFalse(st["beijing_to_chengdu_feb"]["enabled"])
        self.assertEqual(st["mad_to_china_cities"]["excluded_removed"], ["CTU", "TFU"])
        self.assertNotIn("CHENGDU", trip["wishlist"])

    def test_manifest_itself_has_no_excluded_destination(self):
        self.assertFalse(codes(validate.check_excluded(MAN)))
        m = copy.deepcopy(MAN)
        m["rail_tracking"][0]["destination"] = "Chengdu East"
        self.assertIn("EXCLUDED_LEG", codes(validate.check_excluded(m)))


class SchemaMapping(unittest.TestCase):
    def test_canonical_file_is_kept_verbatim_and_overlay_matches(self):
        raw = M.load_raw()
        ov = json.loads(M.overlay_path(M.MANIFEST).read_text(encoding="utf-8"))
        self.assertEqual(raw["schema_version"], "2.0")
        self.assertEqual((ov["for_manifest"]["trip_id"], ov["for_manifest"]["version"]), (raw["trip_id"], raw["version"]))
        self.assertTrue(raw["itinerary_locked"])

    def test_every_manifest_record_survives_normalization(self):
        raw = M.load_raw()
        ids = set(M.ids(MAN))
        for block in ("itinerary", "flight_tracking", "rail_tracking", "transfers", "hotels", "booked_flights"):
            for rec in raw[block]:
                self.assertIn(rec["id"], ids, f"{block}:{rec['id']}")
        self.assertEqual(len(MAN["hotels"]), len(raw["hotels"]))
        self.assertTrue(all(h["stay"] for h in MAN["hotels"]))

    def test_overlay_only_references_known_ids(self):
        ov = json.loads(M.overlay_path(M.MANIFEST).read_text(encoding="utf-8"))
        ids = set(M.ids(MAN))
        for i in list(ov["legs"]) + list(ov["anchors"]) + list(ov["assets"]["hotels"]):
            self.assertIn(i, ids)
        for lg in ov["legs"].values():
            for s in lg.get("connects") or []:
                self.assertTrue(s is None or s in ids)

    def test_per_leg_travelers(self):
        legs = {lg["id"]: lg for lg in M.legs(MAN)}
        self.assertEqual(M.leg_travelers(MAN, legs["F03"]), ["Helen"])
        self.assertEqual(M.leg_travelers(MAN, legs["F06"]), ["Helen", "Dmitriy"])
        self.assertEqual(M.leg_travelers(MAN, legs["F07"]), ["Helen"])
        v = view.build(today=TODAY, m=MAN)
        f03 = next(lg for lg in v["legs"] if lg["id"] == "F03")
        self.assertNotIn("prices", f03)                                    # a booked obligation carries no market price or target
        self.assertEqual(f03["travelers"], ["Helen"])

    def test_legacy_v1_manifest_still_loads(self):
        old = ROOT / "config" / "itinerary" / "archive" / "china_russia_2027.v1-2026-12-05.json"
        m1 = M.load(old)
        self.assertEqual(len(M.hotels(m1)), 8)
        self.assertIn("H_FENGHUANG_01", M.ids(m1))


class Images(unittest.TestCase):
    def test_registry_paths_exist_and_mapping_is_clean(self):
        self.assertEqual(assets.check(MAN), [])

    def test_every_destination_and_hotel_with_an_asset_resolves(self):
        a = assets.resolve(MAN)
        for s in M.stays(MAN):
            hero = a["stays"][s["id"]]["hero"]
            if s["destination"] == "Madrid":
                self.assertIsNone(hero)                                   # kit: no verified Madrid image
                continue
            self.assertIsNotNone(hero, s["id"])
            self.assertTrue((ROOT / "frontend" / "public" / hero["src"].lstrip("/")).exists())
            self.assertEqual(set(hero["alt"]), {"pt", "ru", "en"})
        for hid in ("H_BEIJING_01", "H_NANJING_01", "H_NANJING_02", "H_FENGHUANG_01", "H_YANGSHUO_01", "H_GUANGZHOU_01", "H_SHENZHEN_01"):
            img = a["hotels"][hid]
            self.assertTrue(img["listing"], hid)
            self.assertFalse(img["generated"], hid)

    def test_fenghuang_chapter_uses_listing_not_concept(self):
        s06 = assets.resolve(MAN)["stays"]["S06"]
        self.assertEqual(s06["hero"]["rel"], "hotels/qingshanjian.webp")
        self.assertEqual(s06["concept"]["role"], "concept_only")
        self.assertIn("not a depiction", s06["concept"]["alt"]["en"])

    def test_national_image_is_a_labelled_concept(self):
        img = assets.resolve(MAN)["hotels"]["H_MOSCOW_NATIONAL"]
        self.assertTrue(img["generated"])
        self.assertIn("not a photograph", img["alt"]["en"])

    def test_listing_screenshots_are_cropped_and_no_excluded_destination(self):
        a = assets.resolve(MAN)
        self.assertEqual(a["hotels"]["H_GUANGZHOU_01"]["derived_from"], "hotels/elaine-savile.webp")
        reg = json.loads((ROOT / "frontend/public/images/orbix/assets.json").read_text(encoding="utf-8"))
        self.assertFalse([x for x in reg["assets"] if M.is_excluded(MAN, x["destination"])])

    def test_responsive_variants(self):
        a = assets.resolve(MAN)
        for s in a["stays"].values():
            for img in [s["hero"]] + s["gallery"]:
                if img and img["width"] > 900:
                    self.assertIn("720w", img.get("srcset", ""), img["rel"])


class ShareView(unittest.TestCase):
    def test_share_view_hides_private_and_internal_fields(self):
        sv = view.build(today=TODAY, m=MAN, share_view=True)
        text = json.dumps(sv, default=str)
        for k in ("payment_date", "payment_status", "expected_booking_date", '"history"', '"validation"', '"decisions"', "observed_at"):
            self.assertNotIn(k, text, k)
        import re
        self.assertFalse(re.search(r"(pin|voucher|passport|booking[_ ]?(no|number|ref|reference)|confirmation[_ ]?(no|number|code))", text, re.I))
        self.assertTrue(sv["share"])
        self.assertNotIn("ledger", sv)                                                                    # finances never in the share
        for h in sv["hotels"]:
            self.assertFalse(set(h) & set(view.SHARE_FORBIDDEN), h["id"])
        for amount in ("6960.69", "3762.33", "85.01", "143.81"):
            self.assertNotIn(amount, text)
        nat = next(h for h in sv["hotels"] if h["id"] == "H_MOSCOW_NATIONAL")
        self.assertEqual((nat["possible_gift_from"], nat["gift_recipient"], nat["gift_optional"]), ("Dmitriy", "Helen", True))
        self.assertEqual(len(sv["stays"]), 12)
        self.assertEqual(len(sv["journey"]), 42)


class DailyJourney(unittest.TestCase):
    def test_42_days_pt_ru_on_known_stays_and_never_scheduled(self):
        j = M.load_journey(MAN)
        self.assertEqual(len(j), 42)
        self.assertEqual((j[0]["date"], j[-1]["date"]), ("2027-02-12", "2027-03-25"))
        self.assertTrue(all(x["text"]["pt"] and x["text"]["ru"] for x in j))
        sids = [s["id"] for s in M.stays(MAN)]
        self.assertEqual([x["stay_id"] for x in j], sorted((x["stay_id"] for x in j), key=sids.index))  # chronological order of stays
        self.assertEqual(next(x for x in j if x["date"] == "2027-03-19")["status"], "recommended_conditional")
        jobs = json.dumps(tracking.active_flight_jobs(MAN, CFG["airports"]), default=str)
        for x in j:                                                                                       # agenda text never becomes a search
            self.assertNotIn(x["text"]["pt"][:20], jobs)

    def test_bad_journey_is_rejected(self):
        import tempfile
        bad = json.loads(M.JOURNEY.read_text(encoding="utf-8"))
        bad[3]["stay_id"] = "S99"
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "j.json"
            f.write_text(json.dumps(bad), encoding="utf-8")
            with self.assertRaises(ValueError):
                M.load_journey(MAN, f)


class CA720Evidence(unittest.TestCase):
    def test_ca720_is_superseded_history_not_an_acquisition(self):
        self.assertFalse([f for f in MAN["flight_tracking"] if f["id"] == "F03" or f.get("preferred_flight") == "CA720"])
        old = next(s for s in MAN["superseded_acquisitions"] if s["product"] == "CA720")
        ev = old["latest_evidence"]                                                                       # evidence kept as history
        self.assertEqual((ev["observed_low"]["amount"], ev["observed_low"]["currency"], ev["observed_low"]["booking_class"]), (162000, "HUF", "T"))
        self.assertFalse(ev["ticketed"])
        self.assertEqual((old["status"], old["enabled"], old["alerts"], old["collection"]), ("historical_superseded", False, "disabled", "disabled"))
        v = view.build(today=TODAY, m=MAN)
        self.assertFalse([d for d in v["decisions"] if "CA720" in d["text"] and d["priority"] in ("P0", "P1")])
        it = {x["id"]: x for x in v["acquisitions"]["items"]}
        self.assertEqual((it["F03~CA720"]["state"], it["F03~CA720"]["priority"], it["F03~CA720"]["active_collection"]), ("historical_superseded", None, False))
        self.assertNotIn("F03~CA720", v["acquisitions"]["queue"])

    def test_rail_sale_dates_are_travel_minus_14(self):
        for t in MAN["rail_tracking"]:
            self.assertEqual((M.d(t["date"]) - M.d(t["expected_sale_date"])).days, 14, t["id"])
        r = {x["id"]: x for x in rail.schedule(MAN, TODAY, samples=[])}
        for t in MAN["rail_tracking"]:
            self.assertEqual(r[t["id"]]["opens_on"], t["expected_sale_date"], t["id"])


class HistoricalData(unittest.TestCase):
    def test_ca720_dataset_preserved_and_linked(self):
        rows = L.read()
        ca720 = [o for o in rows if o["product"].startswith("CA720 BUD-PEK")]
        self.assertGreaterEqual(len(ca720), 106)
        h = tracking.history(MAN, rates=RATES)
        self.assertNotIn("F03", h)                                                       # Turkish has no CA720 price history
        self.assertTrue(h["F03~CA720"]["superseded"])
        self.assertEqual(h["F03~CA720"]["count"], len([o for o in ca720 if o["product"].startswith(("CA720 BUD-PEK 2027-02-14", "CA720 BUD-PEK 2027-02-15"))
                                                       and _num(o["price"])]))
        self.assertTrue(all(p["kind"] in ("observed", "historical_reference") for p in h["F03~CA720"]["points"]))

    def test_view_never_claims_live_availability_for_observations(self):
        v = view.build(today=TODAY, m=MAN)
        for lg in v["legs"]:
            for p in (lg.get("prices") or {}).values():
                self.assertFalse(p["live_availability"])
        f04 = next(lg for lg in v["legs"] if lg["id"] == "F04")
        self.assertEqual(f04["prices"]["reference"]["kind"], "historical_reference")
        self.assertTrue(v["decisions"] and v["decisions"][0]["priority"] == "P0")


def _num(x):
    try:
        float(x)
        return True
    except (TypeError, ValueError):
        return False


if __name__ == "__main__":
    unittest.main()
