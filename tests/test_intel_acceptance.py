"""Acceptance tests 01-20 of the 2026-11-30 Travel Intelligence brief, on the golden cases in tests/fixtures/golden_cases.json."""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal as Dec
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from flightintel.core import load_config  # noqa: E402
from flightintel.intel import contracts, fares, finance, observations, opportunity, packages, routegraph  # noqa: E402
from flightintel.intel.money import q2, q4, parse_locale_amount  # noqa: E402

G = json.loads((Path(__file__).parent / "fixtures/golden_cases.json").read_text(encoding="utf-8"))
PROFILE = finance.load_profile()
AS_OF = "2026-11-30"


def case_a_quotes():
    f = G["case_A_mad_bud"]["flight"]
    seg = {"origin": f["origin"], "destination": f["destination"], "date": f["date"], "dep": f["dep"], "arr": f["arr"]}
    out = []
    for q in G["case_A_mad_bud"]["quotes_2026_11_29"]:
        q = dict(q, segments=[seg], operating_carrier=f["operating_carrier"], passengers=1, cabin="economy")
        out.append(q)
    return {q["quote_id"]: q for q in out}


# EUR reference used only inside tests (the audit run uses the live ECB rate when reachable).
TEST_RATES = {"EUR": Dec("6.20"), "USD": Dec("5.5593")}
to_brl = fares.to_brl_factory(TEST_RATES)


class T01_FareEquivalence(unittest.TestCase):
    def test_basic_150_is_not_cheaper_than_20kg_without_normalization(self):
        Q = case_a_quotes()
        basic, tc20 = Q["A-booking-1129"], Q["A-tripcom-20kg"]
        ranked = fares.compare([basic, tc20], need_kg=20, to_brl=to_brl)
        self.assertEqual(ranked[0]["quote_id"], "A-tripcom-20kg")                 # the only one that satisfies 20 kg
        self.assertIsNone(next(r for r in ranked if r["quote_id"] == "A-booking-1129")["rank"])
        lvl, _ = fares.equivalence(basic, tc20)
        self.assertNotIn(lvl, ("EXACT_MATCH", "FUNCTIONALLY_EQUIVALENT"))


class T02_BaggageOptimizer(unittest.TestCase):
    def test_tripcom_vs_wizz_20kg_after_fx(self):
        Q = case_a_quotes()
        cands = [Q["A-tripcom-10kg"], Q["A-tripcom-20kg"], Q["A-tripcom-26kg"], Q["A-wizz-20kg"], Q["A-wizz-regular"], Q["A-booking-1129"]]
        ranked = fares.compare(cands, need_kg=20, to_brl=to_brl)
        known = [r for r in ranked if r["rank"]]
        ids = [r["quote_id"] for r in known]
        self.assertNotIn("A-tripcom-10kg", ids)                                   # 10 kg does not satisfy the need
        self.assertIn("A-wizz-20kg", ids)
        wizz = next(r for r in known if r["quote_id"] == "A-wizz-20kg")
        self.assertEqual(wizz["total_brl"], Dec("56") * Dec("6.20"))               # compared only after FX
        tc = next(r for r in known if r["quote_id"] == "A-tripcom-20kg")
        self.assertEqual(tc["total_brl"], Dec("308.99"))
        # unknown baggage price on Wizz Basic -> not ranked (never base + 0)
        self.assertIsNone(next(r for r in ranked if r["quote_id"] == "A-wizz-regular")["total_brl"])
        # IOF must be added for the international BRL charge before a payment-level comparison
        iof, _ = finance.iof_on_card_charge(Dec("308.99"), True, PROFILE, "bradesco_visa_infinite")
        self.assertEqual(q2(iof), Dec("10.81"))


class T03_IOFinBRL(unittest.TestCase):
    def test_brl_international_charge_gets_iof(self):
        e = G["case_E_statements"]["claude"]
        iof, _ = finance.iof_on_card_charge(Dec(e["charged_brl"]), True, PROFILE, "bradesco_visa_infinite")
        self.assertEqual(q2(iof), Dec(e["iof_brl"]))
        dom, _ = finance.iof_on_card_charge(Dec(e["charged_brl"]), False, PROFILE, "bradesco_visa_infinite")
        self.assertEqual(dom, 0)
        c = G["case_E_statements"]["chatgpt"]
        iof2, _ = finance.iof_on_card_charge(Dec(c["charged_brl"]), True, PROFILE, "bradesco_visa_infinite")
        self.assertEqual(q2(iof2), Dec(c["iof_brl"]))
        self.assertEqual(q4((Dec(c["charged_brl"]) + iof2) / Dec(c["foreign"])), Dec("5.8167"))  # 5.8165 on the statement (rounded IOF)


class T04_Cashback(unittest.TestCase):
    def test_pending_and_single_allocation(self):
        L = finance.CashbackLedger(PROFILE["cashback"])
        cid = "AFF_FX_BATCH_Q4_2026"
        self.assertEqual(L.entries[cid]["status"], "PENDING")
        L.allocate(cid, "revolut-usd-2026-11-30")
        self.assertEqual(L.realized("revolut-usd-2026-11-30"), 0)                 # pending is not received
        self.assertEqual(L.projected("revolut-usd-2026-11-30"), Dec(100))
        with self.assertRaises(ValueError):
            L.allocate(cid, "ticket-MAD-PEK")                                     # never applied to a second purchase
        self.assertEqual(L.projected("ticket-MAD-PEK"), 0)


class T05_FinancialPrecision(unittest.TestCase):
    def test_revolut_rates(self):
        L = finance.CashbackLedger(PROFILE["cashback"])
        L.allocate("AFF_FX_BATCH_Q4_2026", "revolut-usd-2026-11-30")
        c = finance.lot_costs(PROFILE["currency_lots"][0], L)
        self.assertEqual(q4(c["historical_rate"]), Dec(G["revolut"]["expected_rate"]))
        self.assertEqual(q4(c["projected_cashback_adjusted_rate"]), Dec(G["revolut"]["expected_projected_rate"]))
        self.assertEqual(q4(c["realized_cashback_adjusted_rate"]), q4(Dec("2009.99") / Dec("359.32")))   # cashback not yet received
        self.assertNotEqual(c["historical_rate"], c["projected_cashback_adjusted_rate"])


class T06_OpportunityDecay(unittest.TestCase):
    def test_mad_pek_0214_reversal(self):
        m = opportunity.enrich(G["case_C_mad_pek"]["series"]["2027-02-14"], AS_OF)
        self.assertEqual(m["historical_delta"], Dec(-7))
        self.assertLess(m["historical_delta"], 0)
        self.assertEqual(m["latest_delta"], Dec(199))
        self.assertEqual(q2(m["opportunity_decay_pct"] * 100), Dec("53.49"))
        self.assertEqual(m["regime"], "PRICE_REVERSAL")
        self.assertIn("OPPORTUNITY_DECAY", m["regimes"])
        sig, _ = opportunity.signal(m)
        self.assertEqual(sig, "WAIT_WITH_DEADLINE")
        mem = opportunity.memory(G["case_C_mad_pek"]["series"]["2027-02-14"])
        self.assertEqual(mem["best_price"], Dec(372))
        self.assertEqual(mem["losses"], 1)
        # reappearance of USD 372 is recognised
        mem2 = opportunity.memory(G["case_C_mad_pek"]["series"]["2027-02-14"] + [["2026-12-02", "375"]])
        self.assertEqual(mem2["reappearances"], 1)
        self.assertTrue(mem2["currently_open"])

    def test_real_data_reproduces_case_c(self):
        obs, _ = observations.load()
        floors = observations.daily_floor(obs, "MAD>BEIJING@2027-02-14")["MAD>BEIJING@2027-02-14"]
        self.assertEqual([(d, floors[d]["price"]) for d in sorted(floors)], [(d, Dec(p)) for d, p in G["case_C_mad_pek"]["series"]["2027-02-14"]])


class T07_PackageDeterioration(unittest.TestCase):
    def test_intercity(self):
        B = G["case_B_package"]
        d = packages.deterioration(Dec(B["package_1129"]["total"]), Dec(B["package_1130_total"]))
        self.assertEqual(d["delta"], Dec(B["expected"]["deterioration"]))
        self.assertEqual(d["delta_pct"], Dec(B["expected"]["deterioration_pct"]))
        self.assertTrue(d["deteriorated"])
        c = packages.compare(B["package_1129"])
        self.assertEqual(c["advertised_savings"], Dec(B["expected"]["advertised_savings"]))
        self.assertIsNone(c["verified_savings"])                                  # advertised != verified
        self.assertEqual(c["status"], "ADVERTISED_ONLY")


class T08_DateCompatibility(unittest.TestCase):
    def test_no_cross_date_floor_combination(self):
        cfg = load_config()
        ap = cfg["airports"]
        mk = lambda o, d, day, dep, arr, plus, price, oid: {"obs_id": oid, "series_key": f"{o}>{ap[d]['city']}@{day}", "origin": o, "destination": d,
                                                            "flight_date": day, "dep_local": dep, "arr_local": arr, "plus_days": plus, "price_usd": Dec(price),
                                                            "reliable": True, "capture_day": AS_OF, "stops": 0, "carriers": "X", "baggage": {}}
        obs = [mk("MAD", "BUD", "2027-02-14", "20:00", "23:15", 0, 40, "a"),      # arrives 14/02 night
               mk("BUD", "PEK", "2027-02-13", "12:00", "05:00", 1, 400, "b")]    # cheap floor, but departs the day BEFORE
        edges = routegraph.edges_from_observations(obs, ap)
        corridor = {"origin_city": "MADRID", "dest_city": "BEIJING", "hubs": ["BUDAPEST"], "stay_rules_hours": cfg["constraints"]["stay_rules_hours"],
                    "earliest_dep_utc": datetime(2027, 2, 12, tzinfo=timezone.utc), "latest_arr_utc": datetime(2027, 2, 20, tzinfo=timezone.utc),
                    "start_ref": datetime(2027, 2, 12, tzinfo=timezone.utc), "end_ref": datetime(2027, 2, 18, tzinfo=timezone.utc), "lodging_usd": {"default": 50}}
        self.assertEqual(routegraph.build_candidates(edges, corridor, cfg, Dec("5.5"), AS_OF), [])


class T09_SuspectBaseline(unittest.TestCase):
    def test_no_false_80pct_drops(self):
        obs, metas = observations.load()
        brl_files = [m for m in metas if m["currency_source"] != "header"]
        self.assertTrue(brl_files and all(m["currency"] == "BRL" for m in brl_files))
        floors = observations.daily_floor(obs)                                   # reliable only
        for key, days in floors.items():
            if len(days) < 2:
                continue
            pts = [(d, o["price_usd"]) for d, o in days.items()]
            m = opportunity.enrich(pts, AS_OF)
            self.assertGreater(m["historical_delta_pct"], Dec("-0.70"), key)       # no -80/-90% artefacts
        # and the 11-09 BRL reading, once converted, agrees with the later USD reading (MAD>BUD 12/02: 198 BRL ~ USD 36)
        raw = observations.daily_floor(obs, "MAD>BUDAPEST@2027-02-12", include_unreliable=True)["MAD>BUDAPEST@2027-02-12"]
        self.assertLess(abs(raw["2026-11-09"]["price_usd"] - raw["2026-11-16"]["price_usd"]), 1)
        self.assertFalse(raw["2026-11-09"]["reliable"])


class T10_CheckoutConflict(unittest.TestCase):
    def test_availability_conflict_lowers_confidence(self):
        m = opportunity.enrich([["2026-11-28", "372"], ["2026-11-30", "330"]], AS_OF)
        base, _ = opportunity.confidence(m)
        low, label = opportunity.confidence(m, flags=["SOURCE_AVAILABILITY_CONFLICT", "POTENTIALLY_STALE_INVENTORY"])
        self.assertLess(low, base)
        self.assertEqual(label, "LOW")
        sig, _ = opportunity.signal(m, evidence_stage="CHECKOUT_CONFIRMED", baggage_known=True, total_cost_known=True, payment_feasible=True,
                                    flags=["SOURCE_AVAILABILITY_CONFLICT"])
        self.assertNotEqual(sig, "BUY_CANDIDATE")


class T11_MembershipPricing(unittest.TestCase):
    def test_member_price_needs_fee(self):
        Q = case_a_quotes()
        n = fares.normalize(Q["A-wizz-club"], 0, {"memberships": PROFILE["memberships"]})
        self.assertIsNone(n["total"])                                             # fee unknown -> not comparable
        self.assertIn("FARE_NOT_COMPARABLE", n["flags"])
        ctx = {"memberships": {"wizz_discount_club": {"is_member": False, "fee": "40", "expected_eligible_bookings": 2}}}   # hypothetical fee
        self.assertEqual(fares.normalize(Q["A-wizz-club"], 0, ctx)["total"], Dec("19.39") + Dec(20))
        self.assertEqual(fares.membership_break_even(Dec(40), Dec("27.39") - Dec("19.39")), Dec(5))
        lvl, why = fares.equivalence(Q["A-wizz-club"], Q["A-wizz-regular"])
        self.assertEqual(lvl, "PARTIAL_MATCH")


class T12_DisplayVsSettlement(unittest.TestCase):
    def test_currencies_kept_apart(self):
        Q = case_a_quotes()
        tc = Q["A-tripcom-20kg"]
        self.assertEqual(tc["display_currency"], "BRL")
        self.assertTrue(tc["merchant_international"])                             # BRL display, international settlement
        routes = finance.payment_routes(Dec("308.99"), "BRL", True, PROFILE, {}, {}, AS_OF)
        self.assertTrue(all(r["cost_brl"] > Dec("308.99") for r in routes if r["cost_brl"] is not None))
        self.assertEqual(contracts.CONTRACTS["flight_quote"]["display_currency"][0], "str")
        self.assertIn("settlement_currency", contracts.CONTRACTS["flight_quote"])


class T13_SelfTransfer(unittest.TestCase):
    def test_short_connection_with_bag_rejected(self):
        s = G["synthetic"]["self_transfer_short"]
        risk, verdict, why = routegraph.self_transfer_risk(s["conn_minutes"], checked_bag=s["checked_bag"])
        self.assertEqual(verdict, "REJECT")
        self.assertIsNotNone(routegraph.self_transfer_risk(8 * 60)[0])
        self.assertEqual(routegraph.self_transfer_risk(8 * 60)[1], "FLAG")
        self.assertEqual(routegraph.self_transfer_risk(None)[1], "REJECT")       # missing info is never viable


class T14_UnknownValues(unittest.TestCase):
    def test_unknown_fee_never_zero(self):
        Q = case_a_quotes()
        n = fares.normalize(Q["A-wizz-regular"], 20)
        self.assertIsNone(n["total"])
        self.assertIn("booking_fee", n["unknown_components"])
        r = finance.payment_routes(Dec("100"), "EUR", True, PROFILE, {"EUR": Dec("6.2")}, {}, AS_OF)
        brad = next(x for x in r if x["method"] == "bradesco_visa_infinite")
        self.assertIsNone(brad["cost_brl"])                                       # unknown bank spread -> unknown, not reference rate


class T15_HistoricalVsReplacement(unittest.TestCase):
    def test_independent(self):
        h = finance.historical_vs_replacement(Dec(100), Dec("5.5661"), Dec("5.70"))
        self.assertEqual(h["historical_cost_brl"], Dec("556.61"))
        self.assertEqual(h["replacement_cost_brl"], Dec("570.00"))
        self.assertEqual(h["difference_brl"], Dec("13.39"))


class T16_Idempotency(unittest.TestCase):
    def test_double_run_and_duplicate_file(self):
        src = sorted(observations.QUOTE_DIR.glob("browser_quotes_2026-11-30_usd_refresh4.txt"))[0]
        with tempfile.TemporaryDirectory() as d:
            a = Path(d) / src.name
            a.write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
            o1, _ = observations.load(d)
            o2, _ = observations.load(d)
            self.assertEqual([x["obs_id"] for x in o1], [x["obs_id"] for x in o2])
            (Path(d) / "browser_quotes_2026-11-30_usd_refresh4_copy.txt").write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
            o3, _ = observations.load(d)
            self.assertEqual(len(o3), len(o1))


class T17_SourceFreshness(unittest.TestCase):
    def test_freshness_labels(self):
        self.assertEqual(opportunity.freshness("2026-11-30", AS_OF), (0, "FRESH"))
        self.assertEqual(opportunity.freshness("2026-11-28", AS_OF)[1], "RECENT")
        self.assertEqual(opportunity.freshness("2026-11-16", AS_OF)[1], "STALE")
        m = opportunity.enrich([["2026-11-13", "354"], ["2026-11-16", "350"]], AS_OF)
        self.assertEqual(m["regime"], "STALE")


class T18_RouteFloors(unittest.TestCase):
    def test_floor_is_date_bound(self):
        obs, _ = observations.load()
        rel = [o for o in obs if o["reliable"] and o["series_key"].startswith("MAD>BEIJING@")]
        floor = min(rel, key=lambda o: o["price_usd"])
        other_dates = sorted({o["flight_date"] for o in rel} - {floor["flight_date"]})
        self.assertTrue(other_dates)
        self.assertFalse(observations.route_floor_is_not_date_price(floor, other_dates[0]))
        self.assertTrue(observations.route_floor_is_not_date_price(floor, floor["flight_date"]))


class T19_NoPrediction(unittest.TestCase):
    def test_no_forecast_with_few_points(self):
        ok, why = opportunity.forecast_allowed(3)
        self.assertFalse(ok)
        m = opportunity.enrich(G["case_C_mad_pek"]["series"]["2027-02-12"], AS_OF)
        self.assertFalse(any("forecast" in k or "predict" in k for k in m))


class T20_BuyCandidateGate(unittest.TestCase):
    def test_gate(self):
        m = opportunity.enrich([["2026-11-28", "400"], ["2026-11-30", "330"]], AS_OF)
        self.assertIn("NEW_HISTORICAL_LOW", m["regimes"])
        self.assertEqual(opportunity.signal(m)[0], "REVIEW_NOW")                 # search card only
        self.assertEqual(opportunity.signal(m, "CHECKOUT_CONFIRMED", True, True, None)[0], "REVIEW_NOW")   # payment unknown
        self.assertEqual(opportunity.signal(m, "CHECKOUT_CONFIRMED", True, True, True)[0], "BUY_CANDIDATE")


class TContractsAndLocale(unittest.TestCase):
    def test_contract_validation_and_locale(self):
        self.assertEqual(parse_locale_amount("R$ 3.311,19"), Dec("3311.19"))
        self.assertEqual(parse_locale_amount("1.471"), Dec("1471"))
        self.assertEqual(parse_locale_amount("308,99"), Dec("308.99"))
        self.assertEqual(parse_locale_amount("1,249.00"), Dec("1249.00"))
        obs, _ = observations.load()
        self.assertEqual(contracts.validate("price_observation", {**obs[0], "price": str(obs[0]["price"]),
                                                                  "price_usd": str(obs[0]["price_usd"])}, partial=True), [])
        self.assertTrue(contracts.validate("fare_component", {"kind": "base_fare", "amount": 1.5, "currency": "EUR", "status": "known"}))


class TRegionalPricing(unittest.TestCase):
    def test_case_d(self):
        D_ = G["case_D_regional"]
        a, b = Dec(D_["market_b"]["price"]), Dec(D_["market_a"]["price"])
        self.assertEqual(q2((a - b) / b * 100), Dec(D_["expected_delta_pct"]))
        isolated = all(v is True for v in D_["controlled"].values())
        self.assertFalse(isolated)                                                # cause must stay UNKNOWN


if __name__ == "__main__":
    unittest.main()
