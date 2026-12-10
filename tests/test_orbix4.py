"""ORBIX 4.0 acceptance regressions (manifest 2026-12-10): Turkish Airlines replaces CA720, one acquisition priority engine,
railway sales calendar, finance payment states, share sanitization and the active collection queue."""
import copy
import json
import re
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
from flightintel.intel import ca720_watch, pulse  # noqa: E402
from flightintel.itinerary import acquisitions, costs, manifest as M, pricing, rail, tracking, validate, view  # noqa: E402

MAN = M.load()
CFG = load_config()
RATES = {"2026-12-01": {"EUR": Decimal("0.9"), "BRL": Decimal("5.0"), "CNY": Decimal("7.0"), "RUB": Decimal("80"), "HUF": Decimal("360")}}
TODAY = date(2026, 12, 10)
V = view.build(today=TODAY, m=MAN)
ACQ = {x["id"]: x for x in V["acquisitions"]["items"]}


def finance(v=V, m=MAN):
    return costs.build(v, m, CFG.get("fixed") or {}, RATES, TODAY)


class ManifestRevision(unittest.TestCase):
    def test_previous_manifest_archived_byte_for_byte(self):
        arc = ROOT / "config" / "itinerary" / "archive" / "china_russia_2027.v3-2026-12-07.json"
        old = json.loads(arc.read_text(encoding="utf-8"))
        self.assertEqual(old["version"], "2026-12-07")
        self.assertEqual(MAN["version"], "2026-12-10")
        self.assertEqual(MAN["revision"]["authorized_by"], "Helen")
        self.assertEqual(MAN["revision"]["from"], "2026-12-07")

    def test_turkish_order_exactly_as_authorized(self):
        f03 = next(a for a in MAN["anchors"] if a["id"] == "F03")
        s1, s2 = f03["segments"]
        self.assertEqual((s1["origin"], s1["destination"], s1["depart_local"], s1["arrive_local"]), ("BUD", "IST", "2027-02-14T09:10", "2027-02-14T13:25"))
        self.assertEqual((s2["flight"], s2["origin"], s2["destination"], s2["depart_local"], s2["arrive_local"]), ("TK196", "IST", "PEK", "2027-02-14T15:15", "2027-02-15T05:10"))
        self.assertIsNone(s1["flight"])                                                    # first-segment number unknown until verified
        self.assertEqual((f03["connection"]["minutes"], f03["elapsed_minutes"]), (110, 780))
        self.assertEqual(f03["baggage"], {"checked_kg": 20, "cabin_kg": 8, "personal_item_kg": 4})
        self.assertEqual((f03["provider"], f03["traveler"], f03["payer"]), ("Trip.com", "Helen", "Helen"))
        tk = f03["ticketing"]
        self.assertEqual((tk["status"], tk["issue_deadline"]), ("pending", "2026-12-11T17:14:00+01:00"))
        for k in ("ticket_number", "booking_reference", "seat"):
            self.assertIsNone(tk[k], k)                                                    # never fabricated
        pay = f03["payment"]
        self.assertEqual((pay["status"], pay["checkout_total"]["amount"], pay["card_authorization"]["amount"]), ("approved", 2675.00, 2768.63))
        self.assertIsNone(pay["settlement"])
        self.assertEqual(round(pay["card_authorization"]["amount"] - pay["checkout_total"]["amount"], 2), pay["authorization_difference"]["amount"])
        self.assertAlmostEqual(pay["checkout_total"]["amount"] * 0.035, 93.63, delta=0.005)

    def test_connection_and_elapsed_time_are_computed_across_time_zones(self):
        issues = validate.check_booked_segments(MAN)
        self.assertFalse([i for i in issues if i["severity"] == "error"])
        m = copy.deepcopy(MAN)
        f03 = next(a for a in m["anchors"] if a["id"] == "F03")
        f03["segments"][1]["depart_local"] = "2027-02-14T15:45"
        self.assertIn("CONNECTION_MISMATCH", {i["code"] for i in validate.check_booked_segments(m)})

    def test_beijing_four_nights_anjia_untouched(self):
        s02 = next(s for s in M.stays(MAN) if s["id"] == "S02")
        self.assertEqual((s02["arrival"], s02["nights"]), ("2027-02-15", 4))
        h = {x["id"]: x for x in M.hotels(MAN)}
        self.assertEqual((h["H_BEIJING_01"]["checkin"], h["H_BEIJING_01"]["checkout"], h["H_BEIJING_01"]["booking_status"]), ("2027-02-16", "2027-02-19", "confirmed"))
        self.assertEqual((h["H_BEIJING_02"]["checkin"], h["H_BEIJING_02"]["checkout"], h["H_BEIJING_02"]["booking_status"]), ("2027-02-15", "2027-02-16", "undecided"))
        self.assertEqual((h["H_BEIJING_02"]["amount"], h["H_BEIJING_02"]["currency"], h["H_BEIJING_02"]["price_kind"]), (219, "BRL", "observed"))
        self.assertTrue(validate.validate(MAN)["ok"])

    def test_ca897_and_ca898_preserved(self):
        a = {x["id"]: x for x in MAN["anchors"]}
        self.assertEqual((a["F01"]["flight"], a["F08"]["flight"]), ("CA898", "CA897"))


class TurkishIsNotTicketed(unittest.TestCase):
    def test_authorization_is_not_ticket_issuance(self):
        it = ACQ["F03"]
        self.assertEqual(it["state"], "payment_approved_ticketing_pending")
        self.assertNotEqual(it["state"], "ticketed")
        self.assertEqual(it["priority"], "P0")
        self.assertEqual(it["deadline"], "2026-12-11T17:14:00+01:00")
        self.assertIn("authorization_is_not_ticket", it["reasons"])
        self.assertIn("TICKETING_PENDING", {i["code"] for i in validate.validate(MAN)["issues"]})
        m = copy.deepcopy(MAN)                                                            # "issued" without a number is refused
        next(a for a in m["anchors"] if a["id"] == "F03")["ticketing"]["status"] = "issued"
        self.assertIn("TICKETED_WITHOUT_NUMBER", {i["code"] for i in validate.check_booked_segments(m)})

    def test_finance_one_solo_obligation_iof_once_settlement_unknown(self):
        f = finance()
        rows = [r for r in f["expense_rows"] if "F03" in r["leg_ids"]]
        self.assertEqual(len(rows), 1)                                                    # two segments, one expense
        r = rows[0]
        self.assertEqual((r["native"]["amount"], r["native"]["currency"], r["beneficiaries"], r["shared"]), ("2768.63", "BRL", ["Helen"], False))
        ps = r["payment_states"]
        self.assertEqual(ps["confirmed_commitment"], {"amount": "2675.00", "currency": "BRL"})
        self.assertEqual(ps["authorized_payment"], {"amount": "2768.63", "currency": "BRL"})
        self.assertIsNone(ps["settled_payment"])                                         # unknown stays null, never 0
        self.assertIsNone(ps["observed"])
        self.assertEqual(r["components"], {"checkout_total": "2675.00", "inferred_iof": "93.63", "currency": "BRL"})
        tr = next(x for x in f["transport"]["legs"] if x["expense_id"] == r["expense_id"])
        self.assertEqual(tr["segment_prices"], {"F03.1": None, "F03.2": None})            # no per-segment price invented
        helen = f["per_person"]["Helen"]
        # the authorization is not cash paid: actual_paid is the same with or without F03
        m = copy.deepcopy(MAN)
        m["anchors"] = [a for a in m["anchors"] if a["id"] != "F03"]
        m["finance"] = {"evidence": [e for e in MAN["finance"]["evidence"] if e["legs"] != ["F03"]]}
        v2 = view.build(today=TODAY, m=m)
        self.assertEqual(costs.build(v2, m, CFG.get("fixed") or {}, RATES, TODAY)["per_person"]["Helen"]["actual_paid"], helen["actual_paid"])
        self.assertEqual(helen["authorized_unsettled"]["BRL"], "2768.63")
        brl = lambda x: Decimal(x["consumption"]["projected"]["BRL"])  # noqa: E731
        delta = brl(helen) - brl(costs.build(v2, m, CFG.get("fixed") or {}, RATES, TODAY)["per_person"]["Helen"])
        self.assertEqual(delta, Decimal("2768.63"))                                     # neither 2675 + 2768.63 nor + 93.63

    def test_snapshot_flight_obligation_checked(self):
        m = copy.deepcopy(MAN)
        m["financial_ledger"]["snapshot"]["flight_obligations"][0]["authorized_payment"]["BRL"] = 2700
        self.assertIn("LEDGER_SNAPSHOT_MISMATCH", {i["code"] for i in validate.check_booked_segments(m)})


class CA720Superseded(unittest.TestCase):
    def test_not_an_active_acquisition_or_collection(self):
        self.assertFalse([f for f in MAN["flight_tracking"] if f.get("preferred_flight") == "CA720"])
        jobs = tracking.active_flight_jobs(MAN, CFG["airports"])
        self.assertFalse([j for j in jobs if j.origin.startswith("BUD") or j.stage == "F03"])
        self.assertFalse([j for j in planner.active_jobs(CFG) if j.origin.startswith("BUD")])
        it = ACQ["F03~CA720"]
        self.assertEqual((it["state"], it["priority"], it["active_collection"]), ("historical_superseded", None, False))
        self.assertNotIn("F03~CA720", V["acquisitions"]["queue"])
        self.assertFalse([d for d in V["decisions"] if "CA720" in d["text"]])

    def test_alerts_and_snapshots_refuse(self):
        with self.assertRaises(SystemExit):
            ca720_watch.ensure_active()
        wf = (ROOT / ".github" / "workflows" / "ca720.yml").read_text(encoding="utf-8")
        self.assertIn("if: ${{ false }}", wf)
        self.assertNotRegex(wf, r"(?m)^\s+schedule:")                                     # no scheduler re-enabled
        for f in (ROOT / ".github" / "workflows").glob("*.yml"):
            self.assertNotRegex(f.read_text(encoding="utf-8"), r"(?m)^\s+schedule:", f.name)

    def test_pulse_marks_bud_pek_as_history(self):
        seg = next(s for s in pulse.build(obs=[])["segments"] if s["id"] == "BUD-PEK")
        self.assertEqual(seg["status"], "historical_superseded")

    def test_history_preserved(self):
        h = tracking.history(MAN, rates=RATES)
        self.assertGreater(h["F03~CA720"]["count"], 0)


class AcquisitionPriority(unittest.TestCase):
    def test_p0_set(self):
        self.assertEqual({k for k, x in ACQ.items() if x["priority"] == "P0"}, {"F03", "F04", "H_BEIJING_02"})
        self.assertEqual(V["acquisitions"]["items"][0]["id"], "F03")                       # hard deadline first inside P0

    def test_p1_set(self):
        p1 = {k for k, x in ACQ.items() if x["priority"] == "P1"}
        self.assertEqual(p1, {"H_BUDAPEST_01", "H_FURONG_01", "H_FENGHUANG_01", "H_YANGSHUO_01", "H_GUANGZHOU_01", "H_SHENZHEN_01",
                              "H_SHANGHAI_01", "F06", "F07"})
        self.assertEqual(ACQ["F06"]["date"], "2027-03-16")
        self.assertEqual(ACQ["F07"]["candidate_dates"], ["2027-03-20", "2027-03-21", "2027-03-22", "2027-03-23", "2027-03-24"])

    def test_nkg_dyg_immediate_priority_and_why(self):
        f04 = ACQ["F04"]
        self.assertEqual((f04["priority"], f04["state"], f04["date"]), ("P0", "unbooked_purchasable", "2027-02-22"))
        self.assertEqual(f04["chain"], ["H_NANJING_02", "H_ZHANGJIAJIE_01"])              # between two confirmed reservations
        self.assertTrue({"confirmed_chain_gap", "peak_demand_period", "limited_supply"} <= set(f04["reasons"]))

    def test_beijing_extra_night_is_outstanding_not_reserved(self):
        b = ACQ["H_BEIJING_02"]
        self.assertEqual((b["state"], b["priority"]), ("unbooked_purchasable", "P0"))
        self.assertEqual(b["chain"], ["F03", "H_BEIJING_01"])
        self.assertFalse(b["evidence"]["is_reservation"])
        self.assertEqual(b["evidence"]["kind"], "observed")
        self.assertIn("H_BEIJING_02", ACQ["F03"]["dependents"])

    def test_confirmed_hotels_never_repriced_or_overwritten(self):
        for hid in ("H_BEIJING_01", "H_NANJING_01", "H_NANJING_02", "H_ZHANGJIAJIE_01"):
            it = ACQ[hid]
            self.assertIn(it["state"], ("reservation_confirmed", "reservation_confirmed_payment_scheduled"))
            self.assertFalse(it["evidence"]["repriced"])
            self.assertNotIn(it["priority"], ("P0", "P1"))
            self.assertFalse(it["active_collection"])
        anjia = next(h for h in M.hotels(MAN) if h["id"] == "H_BEIJING_01")
        after = pricing.apply_offer(anjia, {"amount": 10, "currency": "EUR", "kind": "observed", "observed_at": "2026-12-10"})
        self.assertEqual((after["amount"], after["currency"], after["booking_status"], after["price_kind"]), (85.01, "EUR", "confirmed", "confirmed_booking"))
        with self.assertRaises(ValueError):
            pricing.apply_offer(anjia, {"amount": 10, "currency": "EUR", "kind": "confirmed_booking"})

    def test_ownership_respected(self):
        self.assertEqual(ACQ["H_YANGSHUO_01"]["next_action"]["code"], "confirm_with_owner")
        self.assertEqual(ACQ["H_YANGSHUO_01"]["owner"], "Dmitriy")
        self.assertEqual(ACQ["H_SHANGHAI_01"]["next_action"]["code"], "agree_owner")
        self.assertIsNone(ACQ["H_SHANGHAI_01"]["owner"])                                   # unknown owner stays unknown

    def test_not_date_order(self):
        items = V["acquisitions"]["items"]
        dated = [x["date"] for x in items if x["priority"] in ("P0", "P1")]
        self.assertNotEqual(dated, sorted(dated))
        self.assertEqual([x["rank"] for x in items], list(range(1, len(items) + 1)))

    def test_every_state_and_localized_action(self):
        for x in V["acquisitions"]["items"]:
            self.assertIn(x["state"], acquisitions.STATES)
            self.assertEqual(set(x["next_action"]["text"]), {"en", "pt", "ru"})
        self.assertTrue({"payment_approved_ticketing_pending", "ticketed", "reservation_confirmed_payment_scheduled", "unbooked_purchasable",
                         "shortlisted", "waiting_for_sales_window", "availability_unknown", "requires_user_decision", "historical_superseded"}
                        <= {x["state"] for x in V["acquisitions"]["items"]})

    def test_rail_window_opening_raises_priority(self):
        feb = view.build(today=date(2027, 2, 6), m=MAN)
        t01 = next(x for x in feb["acquisitions"]["items"] if x["id"] == "T01")
        self.assertEqual((t01["state"], t01["priority"]), ("availability_unknown", "P0"))     # open, unverified, Anjia -> Shiguang gap in Chunyun
        near = view.build(today=date(2027, 2, 1), m=MAN)
        t01 = next(x for x in near["acquisitions"]["items"] if x["id"] == "T01")
        self.assertEqual((t01["state"], t01["priority"]), ("waiting_for_sales_window", "P1"))


class RailSalesCalendar(unittest.TestCase):
    def test_t_minus_14_local_with_unverified_station_time(self):
        cal = {x["id"]: x for x in V["acquisitions"]["rail_calendar"]}
        self.assertEqual(set(cal), {t["id"] for t in MAN["rail_tracking"]})
        for t in MAN["rail_tracking"]:
            c = cal[t["id"]]
            self.assertEqual((M.d(t["date"]) - M.d(c["opens_on"])).days, 14)
            self.assertEqual(c["timezone"], "Asia/Shanghai")
            self.assertIsNone(c["sale_time_local"])                                      # never assumed
            self.assertFalse(c["sale_time_verified"])
            self.assertFalse(c["samples_represent_target_date"])
            self.assertEqual(c["state"], "not_yet_on_sale")
        self.assertEqual([c["opens_on"] for c in V["acquisitions"]["rail_calendar"]], sorted(c["opens_on"] for c in V["acquisitions"]["rail_calendar"]))

    def test_sample_never_becomes_target_availability(self):
        t = MAN["rail_tracking"][0]
        sample = {"id": t["id"], "sample_travel_date": "2027-02-02", "target_travel_date": t["date"], "observed_at": "2026-12-10", "provider": "Trip.com",
                  "train_number": "G1", "departure_local": "08:00", "arrival_local": "12:00", "class": "2nd", "original_amount": 500, "currency": "CNY",
                  "availability_on_sample_date": "sold out"}
        r = rail.schedule(MAN, TODAY, samples=[sample])[0]
        self.assertEqual(r["state"], "not_yet_on_sale")
        with self.assertRaises(ValueError):
            rail.check_sample(dict(sample, sample_travel_date=t["date"]))


class UnknownNeverZero(unittest.TestCase):
    def test_unknowns_stay_null(self):
        f = finance()
        for r in f["expense_rows"]:
            if r["tier"] == "unknown":
                self.assertIsNone(r["native"]["amount"], r["expense_id"])
                self.assertTrue(all(v is None for v in r["amount"].values()), r["expense_id"])
            for k, v in r["payment_states"].items():
                self.assertTrue(v is None or v["amount"] is not None, (r["expense_id"], k))
        sh = next(x for x in ACQ.values() if x["id"] == "H_SHANGHAI_01")
        self.assertIsNone(sh["evidence"]["amount"])
        f03 = next(lg for lg in V["legs"] if lg["id"] == "F03")
        self.assertIsNone(f03["segments"][0]["flight"])


class ShareSanitized(unittest.TestCase):
    def test_no_financial_or_ticket_identifying_information(self):
        sv = view.build(today=TODAY, m=MAN, share_view=True)
        text = json.dumps(sv, default=str, ensure_ascii=False)
        keys = set()

        def walk(o):
            if isinstance(o, dict):
                for k, x in o.items():
                    keys.add(k)
                    walk(x)
            elif isinstance(o, list):
                for x in o:
                    walk(x)
        walk(sv)
        forbidden = {"acquisitions", "payment", "payment_status", "payment_date", "ticketing", "ticket_number", "booking_reference", "seat",
                     "settlement", "card_authorization", "checkout_total", "payer", "amount", "currency", "price", "prices", "provider",
                     "segments", "baggage", "ledger", "accommodation_ledger", "decisions", "history", "evidence"}
        self.assertFalse(keys & forbidden, keys & forbidden)
        for k in ("payment", "Trip.com", "2768", "2675", "93.63", "IOF", "ticket_number", "authoriz"):
            self.assertNotIn(k, text, k)
        self.assertFalse(re.search(r"\b(BRL|EUR|RUB|USD|CNY|HUF)\b", text))
        f03 = next(lg for lg in sv["legs"] if lg["id"] == "F03")
        self.assertEqual(f03["booking_status"], "pending")                                 # ticketing progress is not shared
        self.assertEqual(f03["via"], ["IST"])                                              # the route still shows Istanbul
        self.assertIn("Istanbul", sv["waypoints"])


class RouteData(unittest.TestCase):
    def test_istanbul_is_transit_waypoint_not_a_stay(self):
        self.assertNotIn("Istanbul", [s["destination"] for s in M.stays(MAN)])
        w = V["waypoints"]["Istanbul"]
        self.assertEqual((w["kind"], w["overnight"], w["code"]), ("transit", False, "IST"))
        self.assertIn("Istanbul", V["map"]["include_transfer_waypoints"])
        f03 = next(lg for lg in V["legs"] if lg["id"] == "F03")
        self.assertEqual((f03["via"], f03["connects"]), (["IST"], ["S01", "S02"]))


class ActiveQueue(unittest.TestCase):
    def test_no_retired_destination_in_active_collection(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript(SCHEMA)
        a = tracking.audit_active(CFG, MAN, conn)
        self.assertTrue(a["ok"], a["violations"])
        for it in V["acquisitions"]["items"]:
            if it["active_collection"]:
                self.assertFalse(M.is_excluded(MAN, it["title"]), it["id"])
        excluded = re.compile("|".join(map(re.escape, ("Chengdu", "Hong Kong", "Bangkok", "Wangxian"))), re.I)
        self.assertFalse([x for x in V["acquisitions"]["items"] if x["priority"] and excluded.search(x["title"])])


if __name__ == "__main__":
    unittest.main()
