import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from flightintel.intel import investigation_queue as IQ  # noqa: E402
from flightintel.intel import quality as Q  # noqa: E402
from flightintel.intel import responsibility as R  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
BENCH = {i["id"]: i for i in json.loads((ROOT / "data/benchmarks/qualit_routes_2026-12-02.json").read_text())["itineraries"]}


def it(**kw):
    base = dict(id="x", price=500, currency="USD", dep="2027-03-22T08:00+03:00", arr="2027-03-22T15:00+01:00", total_duration_min=540,
                layovers=[], ticketing=None, checked_kg=23, verified=True)
    base.update(kw)
    return base


class Eligibility(unittest.TestCase):
    def test_nonstop_complete_is_qualified(self):
        self.assertEqual(Q.eligibility(it()), ("QUALIFIED", []))

    def test_max_duration(self):
        st, rs = Q.eligibility(it(total_duration_min=1441))
        self.assertEqual(st, "REJECTED"); self.assertIn("MAX_DURATION_EXCEEDED", rs)
        self.assertEqual(Q.eligibility(it(total_duration_min=1440))[0], "QUALIFIED")

    def test_jordan_exclusion_by_airport_and_country(self):
        st, rs = Q.eligibility(it(layovers=[{"airport": "AMM", "minutes": 120}], ticketing="single"))
        self.assertEqual(st, "REJECTED")
        self.assertIn("EXCLUDED_TRANSIT_AIRPORT", rs); self.assertIn("EXCLUDED_TRANSIT_COUNTRY", rs)

    def test_overnight_layover_vs_overnight_flight(self):
        night = [{"airport": "DOH", "minutes": 300, "arr": "2027-03-22T23:30", "dep": "2027-03-23T04:30"}]
        self.assertIn("OVERNIGHT_AIRPORT_LAYOVER", Q.eligibility(it(layovers=night, ticketing="single"))[1])
        # an overnight FLIGHT (01:35 departure) with a daytime connection is not an overnight layover
        day = [{"airport": "CMN", "minutes": 200, "arr": "2027-03-22T06:30", "dep": "2027-03-22T09:50"}]
        self.assertNotIn("OVERNIGHT_AIRPORT_LAYOVER", Q.eligibility(it(dep="2027-03-22T01:35+03:00", layovers=day, ticketing="single"))[1])

    def test_unknown_layover_time_is_not_favourable(self):
        st, rs = Q.eligibility(it(layovers=[{"airport": "CMN", "minutes": 265}], ticketing="single"))
        self.assertEqual(st, "CONDITIONAL"); self.assertIn("OVERNIGHT_LAYOVER_UNKNOWN:CMN", rs)

    def test_self_transfer_airport_change_connection_risk(self):
        self.assertIn("UNPROTECTED_SELF_TRANSFER", Q.eligibility(it(layovers=[{"airport": "IST", "minutes": 200}], ticketing="separate"))[1])
        self.assertIn("AIRPORT_CHANGE_REQUIRED", Q.eligibility(it(layovers=[{"airport": "IST", "next_from": "SAW", "minutes": 300}], ticketing="single"))[1])
        st, rs = Q.eligibility(it(layovers=[{"airport": "FRA", "minutes": 50}], ticketing="single"))
        self.assertEqual(st, "CONDITIONAL"); self.assertIn("CONNECTION_TIME_RISK", rs)

    def test_baggage(self):
        self.assertIn("INSUFFICIENT_BAGGAGE", Q.eligibility(it(checked_kg=10))[1])
        st, rs = Q.eligibility(it(checked_kg=None))
        self.assertEqual(st, "CONDITIONAL"); self.assertIn("BAGGAGE_UNKNOWN", rs)

    def test_unknown_transit_country_and_unverified(self):
        self.assertEqual(Q.eligibility(it(layovers=[{"airport": "XXX", "minutes": 120}], ticketing="single"))[0], "UNKNOWN")
        self.assertEqual(Q.eligibility(it(verified=False))[0], "CONDITIONAL")

    def test_accepted_exception_does_not_relax_policy(self):
        legacy = it(layovers=[{"airport": "MAD", "minutes": 445, "arr": "2027-02-11T22:35", "dep": "2027-02-12T06:00"}], ticketing="separate",
                    exception_id="EXC-001")
        st, rs = Q.eligibility(legacy)
        self.assertEqual(st, "ACCEPTED_EXCEPTION"); self.assertIn("UNPROTECTED_SELF_TRANSFER", rs)
        legacy.pop("exception_id")
        self.assertEqual(Q.eligibility(legacy)[0], "REJECTED")


class RealRegressions(unittest.TestCase):
    def test_40h_cheap_flight_never_recommended(self):
        rows = Q.evaluate([i for i in BENCH.values() if i["route"] == "SVO-MAD 22/03"])
        r40 = next(r for r in rows if r["id"] == "SVOMAD-JU-40h")
        self.assertEqual(r40["status"], "REJECTED")
        self.assertNotIn("SVOMAD-JU-40h", [v["id"] for v in Q.picks(rows).values()])

    def test_jordan_historical_and_self_transfer(self):
        self.assertEqual(Q.eligibility(BENCH["PEKDME-RJ-AMM-hist"])[0], "REJECTED")
        self.assertEqual(Q.eligibility(BENCH["BUDPEK-W6OM-trip"])[0], "REJECTED")

    def test_bud_pek_picks_direct(self):
        rows = Q.evaluate([i for i in BENCH.values() if i["route"] == "BUD-PEK 14/02"])
        p = Q.picks(rows)
        self.assertEqual(p["best_direct"]["id"], "BUDPEK-CA720-trip")


class Premium(unittest.TestCase):
    def test_spec_example_and_destination_time(self):
        direct = it(price=650, total_duration_min=600)
        conn = it(price=520, total_duration_min=1080, layovers=[{"airport": "FRA", "minutes": 120}], ticketing="single")
        q = Q.quality_premium(direct, conn)
        self.assertEqual((q["premium"], q["hours_saved"], q["connections_removed"]), (130, 8.0, 1))
        self.assertEqual(q["usd_per_hour_saved"], 16.25); self.assertTrue(q["within_default_wtp"])
        q2 = Q.quality_premium(BENCH["BUDPEK-CA720-trip"], BENCH["BUDPEK-LHCA-FRA-trip"], destination_hours_preserved=9.58)
        self.assertEqual(q2["premium"], 169); self.assertTrue(q2["within_default_wtp"])

    def test_cheaper_is_not_automatically_better(self):
        q = Q.quality_premium(it(price=500, total_duration_min=600), it(price=600, total_duration_min=900, layovers=[{"airport": "FRA", "minutes": 90}]))
        self.assertTrue(q["within_default_wtp"])   # negative premium: the better option is also cheaper

    def test_pareto(self):
        rows = [dict(id="a", status="QUALIFIED", price=500, burden=10, confidence=1.0), dict(id="b", status="QUALIFIED", price=600, burden=12, confidence=1.0),
                dict(id="c", status="QUALIFIED", price=400, burden=30, confidence=1.0), dict(id="d", status="REJECTED", price=100, burden=1, confidence=1.0)]
        self.assertEqual(sorted(r["id"] for r in Q.pareto(rows)), ["a", "c"])


class Responsibility(unittest.TestCase):
    def items(self):
        return [{"id": "A", "funding": "self", "responsibility_status": "AGREED", "booking_status": "PURCHASED", "cost_brl": "100"},
                {"id": "B", "funding": "partner:Dmitriy", "responsibility_status": "AGREED", "booking_status": "OPEN", "cost_brl": "3000"},
                {"id": "C", "funding": "shared", "my_share": "0.5", "responsibility_status": "AGREED", "booking_status": "OPEN", "cost_brl": "400"},
                {"id": "D", "funding": "self", "responsibility_status": "AGREED", "booking_status": "OPEN", "cost_brl": None}]

    def test_partner_funded_not_in_personal_budget(self):
        l = R.ledger(self.items())
        self.assertEqual(str(l["personal_total"]), "300.00")       # 100 + half of 400
        self.assertEqual(str(l["partner_estimated"]), "3000.00")
        self.assertIn("D", l["unpriced_items"]); self.assertIn("B", l["outstanding"])

    def test_agreement_is_not_purchase_and_no_double_count(self):
        l = R.ledger(self.items())
        self.assertEqual(str(l["partner_confirmed"]), "0.00")
        with self.assertRaises(ValueError):
            R.validate(self.items() + [self.items()[0]])

    def test_real_register_loads(self):
        l = R.ledger(R.load()["items"])
        self.assertIn("PVG-MOW", l["outstanding"]); self.assertIn("PVG-MOW", l["unpriced_items"])


class Queue(unittest.TestCase):
    def test_enqueue_dedupe_close(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "q.jsonl"
            t = IQ.enqueue("THRESHOLD_CROSSED", "CA720", "USD 540", path=p)
            self.assertIsNone(IQ.enqueue("THRESHOLD_CROSSED", "CA720", "USD 540", path=p))
            self.assertEqual(len(IQ.pending(p)), 1)
            IQ.close(t, path=p)
            self.assertEqual(IQ.pending(p), [])


if __name__ == "__main__":
    unittest.main()


class QualityLegsKept(unittest.TestCase):
    def test_nonstop_survives_price_truncation(self):
        import sqlite3
        from flightintel.core import load_config
        from flightintel.itineraries import load_legs
        cfg = load_config()
        conn = sqlite3.connect(":memory:"); conn.row_factory = sqlite3.Row
        conn.executescript("""CREATE TABLE searches (id INTEGER PRIMARY KEY, provider TEXT, origin TEXT, destination TEXT, date TEXT, searched_at TEXT, ok INTEGER, n_offers INTEGER, error TEXT);
          CREATE TABLE offers (id INTEGER PRIMARY KEY, search_id INTEGER, origin TEXT, destination TEXT, dep_local TEXT, arr_local TEXT, dep_utc TEXT, arr_utc TEXT,
            price REAL, currency TEXT, duration_min INTEGER, stops INTEGER, airlines TEXT, flight_numbers TEXT, raw_json TEXT);
          CREATE TABLE fx_rates (day TEXT, currency TEXT, per_usd REAL, rate_date TEXT, source TEXT);""")
        from flightintel.core import now_utc
        ts = now_utc().isoformat()
        conn.execute("INSERT INTO searches VALUES (1,'browser','BUD','PEK','2027-02-14',?,1,3,NULL)", (ts,))
        cur = cfg["search"]["currency"]
        rows = [("2027-02-14T07:50","2027-02-15T05:00","2027-02-14T06:50+00:00","2027-02-14T21:00+00:00",548,850,1,"Lufthansa","LH1"),
                ("2027-02-14T10:00","2027-02-15T05:45","2027-02-14T09:00+00:00","2027-02-14T21:45+00:00",554,765,1,"Lufthansa","LH2"),
                ("2027-02-14T19:35","2027-02-15T11:40","2027-02-14T18:35+00:00","2027-02-15T03:40+00:00",723,545,0,"Air China","CA720")]
        for i, r in enumerate(rows, 1):
            conn.execute("INSERT INTO offers VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (i, 1, "BUD", "PEK", r[0], r[1], r[2], r[3], r[4], cur, r[5], r[6], r[7], r[8], "{}"))
        legs = load_legs(conn, cfg, ("browser",), keep=2)
        fl = [l.flight_numbers for l in legs["BUD"]]
        self.assertIn("CA720", fl)
        self.assertEqual(len(fl), len(set(fl)))


class ConciergeEndpoint(unittest.TestCase):
    def test_concierge_payload(self):
        from flightintel.intel import api
        from flightintel.webapp import INTEL_ROUTES
        self.assertEqual(INTEL_ROUTES["/api/intel/concierge"], "concierge")
        d = api.concierge()
        names = [r["route"] for r in d["routes"]]
        self.assertNotIn("PEK-DME 12/03 (hist)", names)                      # regressions stay out of the UI
        bud = next(r for r in d["routes"] if r["route"].startswith("BUD-PEK"))
        self.assertEqual(bud["premium"]["premium"], 169)
        self.assertEqual(bud["premium"]["destination_hours_preserved"], 9.58)
        self.assertTrue(all(o["status"] != "REJECTED" for o in bud["options"][:bud["counts"]["QUALIFIED"] + bud["counts"]["CONDITIONAL"]]))
        svo = next(r for r in d["routes"] if r["route"].startswith("SVO-MAD"))
        self.assertNotIn("SVOMAD-JU-40h", [p["id"] for p in svo["picks"]])


class ExploreCatalog(unittest.TestCase):
    def setUp(self):
        from flightintel.intel import explore as E
        self.E = E
        self.d = E.build()

    def test_relations_follow_the_itinerary(self):
        rel = {x["id"]: x["relation"] for x in self.d["destinations"]}
        self.assertEqual(rel["budapest"], "CONFIRMED")          # FR6713 purchased
        self.assertEqual(rel["beijing"], "PLANNED")             # CA720 still open
        self.assertEqual(rel["shenzhen"], "FLEXIBLE_WINDOW")
        self.assertEqual(rel["hangzhou"], "NEARBY_EXCURSION")
        self.assertEqual(rel["shanghai"], "SPECIAL_OCCASION")
        self.assertEqual(rel["singapore"], "OPPORTUNISTIC")

    def test_nightly_headline_never_becomes_a_total(self):
        nov = next(h for h in self.d["hotels"] if h["id"] == "novotel-budapest-city")
        member = next(o for o in nov["observations"] if o["kind"] == "member")
        self.assertIsNone(member["total"]); self.assertEqual(member["price_basis"], "NIGHTLY_HEADLINE")
        public = [o for o in nov["observations"] if o["kind"] == "public"]
        self.assertTrue(all(o["price_basis"] == "STAY_TOTAL" and o["per_night"] == o["total"] / 2 for o in public))
        self.assertTrue(all(o["verified"] == "VERIFIED" for o in public))

    def test_room_level_fit_ignores_property_tags(self):
        puyan = next(h for h in self.d["hotels"] if h["id"] == "bund-puyan")
        self.assertEqual(puyan["fit"]["verified"] + puyan["fit"]["reported"], 0)   # "views of the Bund" is property-level only
        h05 = next(h for h in self.d["hotels"] if h["id"] == "msg-top-of-bund-hermes-05")
        self.assertEqual(h05["fit"]["verified"], 0); self.assertGreaterEqual(h05["fit"]["reported"], 2)

    def test_bundle_keeps_unknown_costs_apart(self):
        b = next(x for x in self.d["bundles"] if x["id"] == "birthday-apartment-plus")
        self.assertEqual(b["known_total_by_currency"], {"EUR": 305}); self.assertFalse(b["complete"])
        self.assertEqual(len(b["unknown_components"]), 3)

    def test_southern_scenarios(self):
        for s in self.d["southern"]["scenarios"]:
            m = s["metrics"]
            self.assertTrue(m["fits_window"]); self.assertEqual(m["intercity_transfers"], m["hotel_changes"] + 2)
            self.assertIsNone(m["transfer_time"]); self.assertTrue(m["shenzhen_two_full_days"])

    def test_endpoints_registered(self):
        from flightintel.webapp import INTEL_ROUTES
        self.assertEqual(INTEL_ROUTES["/api/intel/explore"], "explore")
        self.assertEqual(INTEL_ROUTES["/api/intel/plan"], "plan")
