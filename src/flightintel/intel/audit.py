"""Generate the data artifacts of the Travel Intelligence audit (python trip.py intel [--out DIR] [--zip]).

Reads only local evidence (data/quotes, data/fx.json, config/*, tests/fixtures/golden_cases.json) plus ECB reference rates
(Frankfurter, public, no key) cached in data/intel/reference_fx.json. Never writes to data/quotes (bronze is immutable).
Hand-written documents in the audit directory are preserved; generated files are overwritten deterministically.
"""
import csv
import hashlib
import io
import json
import time
import unittest
import urllib.request
import zipfile
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from pathlib import Path

from ..core import ROOT, load_config
from . import SCHEMA_VERSION, contracts, fares, finance, observations, opportunity, packages, routegraph, scanplan
from .money import D, div, q2, q4

AS_OF = "2026-11-30"
OUT_DEFAULT = ROOT / "artifacts/audit/2026-11-30_travel_intelligence_upgrade"
REF_CACHE = ROOT / "data/intel/reference_fx.json"
GOLDEN = ROOT / "tests/fixtures/golden_cases.json"
UTC = timezone.utc


def _s(v):
    if isinstance(v, Decimal):
        return f"{v:f}"
    if v is None:
        return "UNKNOWN"
    if isinstance(v, (list, tuple)):
        return "; ".join(_s(x) for x in v)
    if isinstance(v, dict):
        return json.dumps(v, ensure_ascii=False, default=str)
    return str(v)


def write_csv(path, rows, cols=None):
    cols = cols or (list(rows[0].keys()) if rows else ["empty"])
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        for r in rows:
            w.writerow([_s(r.get(c)) for c in cols])


def write_json(path, obj):
    Path(path).write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=_s) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- reference FX
def reference_fx(days=("2026-11-27", "2026-11-28", "2026-11-29", "2026-11-30"), fetch=True):
    """{day: {"rate_date", "per_usd": {CCY: Decimal}}} from cache or Frankfurter; missing -> absent (UNKNOWN).
    fetch=False reads the cache only (the web API never touches the network or writes files)."""
    cache = json.loads(REF_CACHE.read_text(encoding="utf-8")) if REF_CACHE.exists() else {}
    changed = False
    for d in days:
        if d in cache or not fetch:
            continue
        try:
            req = urllib.request.Request(f"https://api.frankfurter.dev/v1/{d}?base=USD&symbols=BRL,EUR,HUF,CNY",
                                         headers={"User-Agent": "china-trip-2027/0.3"})
            with urllib.request.urlopen(req, timeout=20) as r:
                j = json.load(r)
            cache[d] = {"rate_date": j["date"], "per_usd": {k: str(v) for k, v in j["rates"].items()},
                        "source": "Frankfurter (ECB reference rates)", "fetched_at": datetime.now(UTC).isoformat(timespec="seconds")}
            changed = True
        except Exception:  # noqa: BLE001  offline: leave unknown
            pass
    if changed:
        REF_CACHE.parent.mkdir(parents=True, exist_ok=True)
        REF_CACHE.write_text(json.dumps(cache, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return {d: {"rate_date": v["rate_date"], "per_usd": {k: D(x) for k, x in v["per_usd"].items()}, "source": v["source"]} for d, v in cache.items()}


def brl_per_unit(ref, day):
    """{CCY: BRL per unit} for a day (nearest earlier cached day)."""
    days = sorted(d for d in ref if d <= day)
    if not days:
        return {}
    pu = ref[days[-1]]["per_usd"]
    brl = pu.get("BRL")
    out = {"USD": brl} if brl else {}
    for c, v in pu.items():
        if c != "BRL" and brl:
            out[c] = brl / v
    return out


# ---------------------------------------------------------------- analysis
def analyse(cfg, ref):
    t0 = time.perf_counter()
    obs, metas = observations.load()
    t_load = time.perf_counter() - t0
    # outlier detection inside each series (non-blocking, evidence is kept)
    floors_all = observations.daily_floor(obs, include_unreliable=True)
    floors = observations.daily_floor(obs)
    outliers = []
    for key, days in floors.items():
        vals = [o["price_usd"] for o in days.values()]
        if len(vals) < 3:
            continue
        for d, o in days.items():
            others = sorted(x["price_usd"] for dd, x in days.items() if dd != d)
            med = others[len(others) // 2]
            if o["price_usd"] > med * D("2.5") or o["price_usd"] < med * D("0.4"):
                o["quality_flags"].append("OUTLIER_SUSPECTED")
                outliers.append(o)
    by_series = {}
    for o in obs:
        by_series.setdefault(o["series_key"], []).append(o)
    series = {}
    for key, days in floors.items():
        pts = [(d, o["price_usd"]) for d, o in days.items()]
        m = opportunity.enrich(pts, AS_OF)
        mem = opportunity.memory(pts)
        last = days[max(days)]
        sig, why = opportunity.signal(m, baggage_known="checked" in (last.get("baggage") or {}))
        comp = opportunity.comparability(days[m["historical_min_day"]], last, by_series.get(key, []))
        flags = [f for f in last["quality_flags"] if f != "CHECKOUT_UNVERIFIED"] + ([] if comp["comparable"] else ["FARE_NOT_COMPARABLE"])
        if not comp["comparable"]:
            why += " | minimum is a different product (" + "; ".join(comp["reasons"]) + "): compare with the same-flight track"
        conf = opportunity.confidence(m, flags=flags)
        series[key] = {"key": key, "m": m, "mem": mem, "last": last, "signal": sig, "why": why, "confidence": conf, "days": days,
                       "comparability": comp}
    t_series = time.perf_counter() - t0 - t_load
    return {"obs": obs, "metas": metas, "floors": floors, "floors_all": floors_all, "series": series, "outliers": outliers,
            "timing": {"load_s": t_load, "series_s": t_series}}


def corridors(cfg, an, ref):
    ap = cfg["airports"]
    brl_usd = brl_per_unit(ref, AS_OF).get("USD") or D("5.5593")
    lod = {c: v[cfg["lodging_usd"].get("default_tier", "budget")] for c, v in cfg["lodging_usd"]["cities"].items()}
    for c in cfg["lodging_usd"].get("hosted") or {}:
        lod[c] = 0                                     # standing rule: hosted, no lodging cost
    lod.setdefault("default", 60)
    edges = routegraph.edges_from_observations(an["obs"], ap)
    srh = cfg["constraints"]["stay_rules_hours"]
    out_c = {"name": "outbound MAD -> Beijing", "origin_city": "MADRID", "dest_city": "BEIJING",
             "hubs": ["BUDAPEST", "VIENNA", "PRAGUE", "WARSAW", "BELGRADE", "GENEVA", "ZURICH", "ISTANBUL", "ZAGREB", "KRAKOW"],
             "earliest_dep_utc": datetime(2027, 2, 12, 5, 35, tzinfo=UTC), "latest_arr_utc": datetime(2027, 2, 18, 23, 0, tzinfo=UTC),
             "start_ref": datetime(2027, 2, 11, 21, 35, tzinfo=UTC), "end_ref": datetime(2027, 2, 18, 12, 0, tzinfo=UTC),
             "stay_rules_hours": srh, "lodging_usd": lod}
    ret_c = {"name": "return Moscow -> Madrid", "origin_city": "MOSCOW", "dest_city": "MADRID", "hubs": ["ISTANBUL", "BELGRADE"],
             "earliest_dep_utc": datetime(2027, 3, 15, 0, 0, tzinfo=UTC), "latest_arr_utc": datetime(2027, 3, 25, 15, 30, tzinfo=UTC),
             "start_ref": datetime(2027, 3, 15, 0, 0, tzinfo=UTC), "end_ref": datetime(2027, 3, 25, 15, 30, tzinfo=UTC),
             "stay_rules_hours": srh, "lodging_usd": {**lod, "MOSCOW": 0}}
    res = {}
    for c in (out_c, ret_c):
        cands = routegraph.build_candidates(edges, c, cfg, brl_usd, AS_OF)
        front, labels = routegraph.pareto(cands)
        res[c["name"]] = {"corridor": c, "cands": cands, "front": front, "labels": labels}
    return res, edges, brl_usd


# ---------------------------------------------------------------- writers
def golden():
    return json.loads(GOLDEN.read_text(encoding="utf-8"))


def case_a_quotes(G):
    f = G["case_A_mad_bud"]["flight"]
    seg = {"origin": f["origin"], "destination": f["destination"], "date": f["date"], "dep": f["dep"], "arr": f["arr"]}
    return [dict(q, segments=[seg], operating_carrier=f["operating_carrier"], passengers=1, cabin="economy") for q in G["case_A_mad_bud"]["quotes_2026_11_29"]]


def fare_artifacts(out, G, ref, profile):
    rates_1129 = brl_per_unit(ref, "2026-11-29")
    conv = fares.to_brl_factory(rates_1129)
    Q = case_a_quotes(G)
    rows = []
    for kg in fares.BAG_LEVELS_KG:
        for r in fares.compare(Q, kg, conv, {"memberships": profile["memberships"]}):
            rows.append({"need_checked_kg": kg, "quote_id": r["quote_id"], "source": r["source"], "evidence_stage": r["evidence_stage"],
                         "currency": r["currency"], "base_total": r["base_total"], "baggage_add_on": r["baggage"], "baggage_reason": r["baggage_reason"],
                         "membership_overhead": r["membership"], "normalized_total": r["total"], "normalized_total_brl_ref": q2(r["total_brl"]),
                         "rank": r["rank"], "flags": r["flags"], "fx_ref": f"ECB {ref[sorted(d for d in ref if d <= '2026-11-29')[-1]]['rate_date']} EUR/BRL {q4(rates_1129.get('EUR'))}"})
    write_csv(out / "13_BAGGAGE_COMPARISON.csv", rows)
    eq = []
    for a in Q:
        for b in Q:
            if a["quote_id"] < b["quote_id"]:
                lvl, why = fares.equivalence(a, b)
                eq.append({"quote_a": a["quote_id"], "quote_b": b["quote_id"], "level": lvl, "reasons": why,
                           "fingerprint_a": fares.fingerprint(a), "fingerprint_b": fares.fingerprint(b)})
    write_csv(out / "14_FARE_EQUIVALENCE_MATRIX.csv", eq)
    mem = []
    for fee, label in ((None, "ACTUAL (fee UNKNOWN)"), (D(20), "SENSITIVITY (hypothetical fee)"), (D(40), "SENSITIVITY (hypothetical fee)"),
                       (D(60), "SENSITIVITY (hypothetical fee)")):
        for r in fares.membership_scenarios(D("27.39"), D("19.39"), fee):
            mem.append({"program": "wizz_discount_club", "scenario": label, "currency": "EUR", **r,
                        "break_even_bookings": q2(fares.membership_break_even(fee, D(8)))})
    write_csv(out / "15_MEMBERSHIP_BREAK_EVEN.csv", mem)
    src = []
    for q in Q:
        n = fares.normalize(q, 0)
        src.append({"observed_on": "2026-11-29", "source": q["source"], "quote_id": q["quote_id"], "price": n["base_total"], "currency": q["display_currency"],
                    "evidence_stage": q["evidence_stage"], "fare_family": q.get("fare_family"), "checked_kg_included": fares.included_checked_kg(q),
                    "member_only": q.get("membership_required"), "merchant_international": q.get("merchant_international"),
                    "price_brl_ref": q2(conv(n["base_total"], q["display_currency"])), "info_class": q.get("info_class", "USER_CONFIRMED")})
    for q in G["case_A_mad_bud"]["quotes_2026_11_30"]:
        src.append({"observed_on": "2026-11-30", "source": q["source"], "quote_id": None, "price": D(q["amount"]), "currency": q["currency"],
                    "evidence_stage": q["evidence_stage"], "checked_kg_included": None, "price_brl_ref": D(q["amount"]), "info_class": "USER_CONFIRMED"})
    write_csv(out / "16_SOURCE_COMPARISON.csv", src)
    ev = {"generated_at": AS_OF, "note": "No screenshots are stored in the repository. Golden observations are user reports (USER_CONFIRMED); "
          "quote-file observations are SEARCH_CARD with file+line+sha256.", "items": []}
    for q in Q:
        ev["items"].append({"id": q["quote_id"], "source": q["source"], "stage": q["evidence_stage"], "info_class": q.get("info_class", "USER_CONFIRMED"),
                            "evidence": "user report in brief 2026-11-30 (case A)", "screenshot": None, "checkout_notice": q.get("checkout_notice")})
    ev["items"].append({"id": "B-pkg-1129", "stage": "SEARCH_CARD", "info_class": "USER_CONFIRMED", "evidence": "user report (case B)", "screenshot": None})
    ev["items"].append({"id": "eticket-999-4894680648", "stage": "BOOKED", "info_class": "VERIFIED", "evidence": "ticket/out.txt (outside repo, git-ignored); total BRL 3209.80",
                        "screenshot": None})
    write_json(out / "17_CHECKOUT_EVIDENCE_MANIFEST.json", ev)
    return Q, conv


# (label, price, currency, merchant_international: True/False, or None = unknown -> both scenarios are evaluated, marked ASSUMED)
PURCHASES = [("Trip.com MAD-BUD 20kg (2026-11-29)", D("308.99"), "BRL", True),
             ("Wizz MAD-BUD Basic+20kg approx (2026-11-29)", D("56"), "EUR", True),
             ("MAD-PEK 14/02 Google Flights card (2026-11-30)", D("571"), "USD", None),
             ("Package MAD-BUD + IntercityHotel 3n (2026-11-30)", D("1600"), "BRL", None)]


def payment_rows(profile, ref):
    """-> (lots {lot_id: lot_costs}, payment route rows for PURCHASES). Shared by artifact 20 and GET /api/intel/payments."""
    L = finance.CashbackLedger(profile["cashback"])
    for e in profile["cashback"]:
        if e.get("linked_lot"):
            L.allocate(e["cashback_id"], e["linked_lot"])
    lots = {l["lot_id"]: finance.lot_costs(l, L) for l in profile["currency_lots"]}
    lot_rates = {"USD": lots["revolut-usd-2026-11-30"]["historical_rate"]}
    lot_balances = {"USD": lots["revolut-usd-2026-11-30"]["foreign_received"]}   # what is actually held (spending lowers it; not tracked yet)
    rates = brl_per_unit(ref, AS_OF)
    cross = ref[sorted(ref)[-1]]["per_usd"] if ref else {}
    pr = []
    for label, price, ccy, intl in PURCHASES:
        for merchant_intl in ([intl] if intl is not None else [True, False]):
            for r in finance.payment_routes(price, ccy, merchant_intl, profile, rates, cross, AS_OF, lot_rates, lot_balances):
                pr.append({"purchase": label, "merchant_international": merchant_intl if intl is not None else f"{merchant_intl} (ASSUMED scenario)", **r})
    return lots, pr


def finance_artifacts(out, G, ref, profile, Q):
    bench = []
    for o in profile["fx_observations"]:
        day = o["observed_at"][:10]
        r = brl_per_unit(ref, day).get(o["buy"])
        row = finance.benchmark_row(o, r)
        row["reference_source"] = f"ECB via Frankfurter, nearest published day <= {day}" if r else "UNKNOWN (date not recorded / no rate)"
        if o["fx_id"] == "brad-chatgpt":
            row["reference_rate"], row["markup_pct"], row["reference_source"] = None, None, "UNKNOWN: transaction date not recorded"
        bench.append(row)
    write_csv(out / "18_FX_BENCHMARK.csv", bench)
    write_csv(out / "19_PAYMENT_POLICY_MATRIX.csv", profile["payment_policies"],
              ["policy_id", "method", "parameter", "value", "unit", "valid_from", "valid_until", "info_class", "evidence"])
    lots, pr = payment_rows(profile, ref)
    usd_lot = lots["revolut-usd-2026-11-30"]
    rates = brl_per_unit(ref, AS_OF)
    cross = ref[sorted(ref)[-1]]["per_usd"]
    write_csv(out / "20_PAYMENT_ROUTE_COMPARISON.csv", pr)
    hv = finance.historical_vs_replacement(D("571"), usd_lot["historical_rate"], rates.get("USD"))
    calcs = [
        {"calc": "Revolut effective rate", "formula": "2000 / 359.32", "result": q4(usd_lot["historical_rate"]), "unit": "BRL/USD", "status": "VERIFIED"},
        {"calc": "Revolut rate incl. 1 monthly fee", "formula": "(2000 + 9.99) / 359.32", "result": q4(usd_lot["with_subscription_rate"]), "unit": "BRL/USD", "status": "VERIFIED"},
        {"calc": "Revolut projected rate (cashback PENDING)", "formula": "(2000 + 9.99 - 100) / 359.32", "result": q4(usd_lot["projected_cashback_adjusted_rate"]), "unit": "BRL/USD", "status": "ESTIMATED (cashback PENDING)"},
        {"calc": "Revolut realized cashback-adjusted rate", "formula": "(2000 + 9.99 - confirmed cashback 0) / 359.32", "result": q4(usd_lot["realized_cashback_adjusted_rate"]), "unit": "BRL/USD", "status": "VERIFIED"},
        {"calc": "Revolut markup vs ECB 2026-11-30", "formula": "5.5661 / ECB - 1", "result": q4(finance.fx_markup_pct(usd_lot["historical_rate"], rates.get("USD")) * 100), "unit": "%", "status": "VERIFIED"},
        {"calc": "MAD-PEK USD 571 from USD lot (historical)", "formula": "571 x 5.5661", "result": hv["historical_cost_brl"], "unit": "BRL", "status": "ESTIMATED (card acceptance unverified)"},
        {"calc": "MAD-PEK USD 571 replacement at ECB (lower bound)", "formula": "571 x ECB 2026-11-30", "result": hv["replacement_cost_brl"], "unit": "BRL", "status": "REFERENCE (no provider margin)"},
        {"calc": "Trip.com 20kg + Bradesco IOF 3.5%", "formula": "308.99 x 1.035", "result": q2(D("308.99") * D("1.035")), "unit": "BRL", "status": "ESTIMATED"},
        {"calc": "Wizz 20kg via ARQ EURc VET", "formula": "56 x 6.1744", "result": q2(D(56) * D("6.1744")), "unit": "BRL", "status": "ESTIMATED (approx EUR 56; ARQ card acceptance unknown)"},
        {"calc": "Wizz 20kg via Revolut USD lot -> EUR at ECB cross", "formula": "56 / EURperUSD x 5.5661", "result": q2(D(56) / cross["EUR"] * usd_lot["historical_rate"]), "unit": "BRL", "status": "ESTIMATED (Revolut cross margin unverified)"},
        {"calc": "Booking.com MAD-BUD base fare delta", "formula": "268 - 150", "result": D(118), "unit": "BRL", "status": "USER_CONFIRMED"},
        {"calc": "Booking.com MAD-BUD base fare delta %", "formula": "118 / 150", "result": q2(D(118) / D(150) * 100), "unit": "%", "status": "USER_CONFIRMED"},
        {"calc": "Package deterioration", "formula": "1600 - 1249", "result": D(351), "unit": "BRL", "status": "USER_CONFIRMED (1600 approx)"},
        {"calc": "Regional delta (case D)", "formula": "(120000 - 109000) / 109000", "result": q2(D(11000) / D(109000) * 100), "unit": "%", "status": "OBSERVED; cause UNKNOWN"},
        {"calc": "Trip.com charge vs e-ticket", "formula": "3311.19 - 3209.80", "result": D("101.39"), "unit": "BRL", "status": "UNKNOWN cause (SOURCE_CONFLICT)"},
    ]
    write_csv(out / "23_TOTAL_COST_CALCULATIONS.csv", calcs)
    md = ["# 21 — Contabilidade do cashback Revolut", "", f"Gerado por `python trip.py intel` em {AS_OF}.", "",
          "| Item | Valor | Status |", "|---|---|---|",
          "| Conversão | BRL 2.000,00 → USD 359,32 | VERIFIED (executada 30/11) |",
          "| Taxas/impostos informados | BRL 0,00 | VERIFIED (informado pelo app) |",
          "| Mensalidade atribuída (1×, ao lote) | BRL 9,99 | USER_CONFIRMED |",
          "| Cashback AFF_FX_BATCH_Q4_2026 | BRL 100,00 | **PENDING** (esperado até ~14/12/2026) |", "",
          "## Câmbios do lote", "", "| Medida | BRL/USD |", "|---|---|",
          f"| Histórico (nominal) | {q4(usd_lot['historical_rate'])} |",
          f"| Com 1 mensalidade | {q4(usd_lot['with_subscription_rate'])} |",
          f"| **Realizado** (só cashback confirmado = 0) | {q4(usd_lot['realized_cashback_adjusted_rate'])} |",
          f"| Projetado (se o cashback de 100 cair) | {q4(usd_lot['projected_cashback_adjusted_rate'])} |", "",
          "## Regras implementadas (`finance.CashbackLedger`)",
          "- Cashback só reduz custo depois de `CONFIRMED`; até lá aparece apenas como projeção.",
          "- Cada cashback é alocado a **um** alvo (este lote). Tentar alocar a uma passagem lança erro (TEST 04).",
          "- A mensalidade é atribuída uma vez ao lote; nunca é descontada de cada passagem.",
          "- Ao gastar USD do lote, o custo é mostrado duas vezes: histórico (5,5661) e reposição (câmbio atual).", "",
          "## Para confirmar", "Quando o crédito aparecer, edite `config/finance_profile.json` → `cashback[0].status = \"CONFIRMED\"`, `received_on`, e rode `python trip.py intel`."]
    (out / "21_REVOLUT_CASHBACK_ACCOUNTING.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return lots, pr


def history_artifacts(out, an, ref):
    rates_by_day = lambda d: brl_per_unit(ref, d).get("USD")
    hist = []
    for key, days in sorted(an["floors_all"].items()):
        for d, o in sorted(days.items()):
            hist.append({"series_key": key, "capture_day": d, "campaign_period": opportunity.campaign_period(d), "origin": o["origin"],
                         "destination": o["destination"], "flight_date": o["flight_date"], "dep_local": o["dep_local"], "carriers": o["carriers"],
                         "stops": o["stops"], "price": o["price"], "currency": o["currency"], "currency_source": o["currency_source"],
                         "price_usd": q2(o["price_usd"]), "reliable": o["reliable"], "quality_flags": sorted(set(o["quality_flags"])),
                         "evidence_stage": o["evidence_stage"], "evidence": f"{o['evidence']['path']}:{o['evidence']['line']}"})
    write_csv(out / "24_PRICE_HISTORY_NORMALIZED.csv", hist)
    deltas, decay, rev, rec = [], [], [], []
    for key, s in sorted(an["series"].items()):
        m, mem = s["m"], s["mem"]
        row = {"series_key": key, "n_obs": m["observation_count"], "first_day": m.get("first_reliable_day"), "first_usd": m.get("first_reliable_price"),
               "previous_day": m.get("previous_day"), "previous_usd": m.get("previous_price"), "latest_day": m.get("latest_day"),
               "latest_usd": m.get("latest_price"), "historical_min_usd": m.get("historical_min"), "historical_min_day": m.get("historical_min_day"),
               "historical_max_usd": m.get("historical_max"), "latest_delta_usd": m.get("latest_delta"),
               "latest_delta_pct": q2(m["latest_delta_pct"] * 100) if m.get("latest_delta_pct") is not None else None,
               "historical_delta_usd": m.get("historical_delta"), "historical_delta_pct": q2(m["historical_delta_pct"] * 100),
               "opportunity_decay_usd": m.get("opportunity_decay"), "opportunity_decay_pct": q2(m["opportunity_decay_pct"] * 100),
               "opportunity_decay_brl": q2(m["opportunity_decay"] * (rates_by_day(m["latest_day"]) or 0)) if rates_by_day(m["latest_day"]) else None,
               "recovery_from_peak_usd": m.get("recovery_from_peak"), "price_age_days": m.get("price_age_days"), "freshness": m.get("freshness"),
               "regime": m["regime"], "regimes": m["regimes"], "signal": s["signal"], "signal_reason": s["why"],
               "confidence": s["confidence"][1], "confidence_score": s["confidence"][0]}
        if m["observation_count"] >= 2:
            deltas.append(row)
            if m["opportunity_decay"] > 0:
                decay.append(row)
            if "PRICE_REVERSAL" in m["regimes"]:
                rev.append(row)
        if mem.get("losses") or mem.get("reappearances"):
            rec.append({"series_key": key, "best_usd": mem["best_price"], "best_day": mem["best_day"], "currently_open": mem["currently_open"],
                        "losses": mem["losses"], "reappearances": mem["reappearances"], "last_day": mem["last_day"], "last_usd": mem["last_price"],
                        "decay_usd": mem["decay"], "events": [f"{e['kind']}@{e['at']}:{e['price']}" for e in mem["events"]]})
    cols = list(deltas[0].keys())
    write_csv(out / "25_PRICE_DELTAS.csv", sorted(deltas, key=lambda r: -abs(r["latest_delta_usd"])), cols)
    write_csv(out / "26_OPPORTUNITY_DECAY.csv", sorted(decay, key=lambda r: -r["opportunity_decay_pct"]), cols)
    write_csv(out / "27_PRICE_REVERSALS.csv", rev, cols)
    write_csv(out / "28_RECOVERED_OPPORTUNITIES.csv", sorted(rec, key=lambda r: (-r["reappearances"], r["series_key"])),
              ["series_key", "best_usd", "best_day", "currently_open", "losses", "reappearances", "last_day", "last_usd", "decay_usd", "events"])
    flags = {}
    for o in an["obs"]:
        for f in set(o["quality_flags"]):
            flags[f] = flags.get(f, 0) + 1
    sus = []
    for key, days in an["floors_all"].items():
        for d, o in days.items():
            if not o["reliable"] or "OUTLIER_SUSPECTED" in o["quality_flags"]:
                later = an["floors"].get(key, {})
                ref_after = min((x["price_usd"] for dd, x in later.items() if dd > d), default=None)
                sus.append({"series_key": key, "capture_day": d, "price": o["price"], "currency": o["currency"], "currency_source": o["currency_source"],
                            "price_usd_normalized": q2(o["price_usd"]), "next_reliable_usd": ref_after,
                            "ratio_vs_next_reliable": q2(div(o["price_usd"], ref_after)) if ref_after else None,
                            "flags": sorted(set(o["quality_flags"])), "evidence": f"{o['evidence']['path']}:{o['evidence']['line']}",
                            "naive_usd_reading_in_old_report": o["price"] if o["currency"] == "BRL" else None})
    write_csv(out / "30_SUSPECTED_OBSERVATIONS.csv", sorted(sus, key=lambda r: (r["capture_day"], r["series_key"])))
    agree = [r for r in sus if r["ratio_vs_next_reliable"] is not None and r["currency"] == "BRL"]
    q = {"generated_at": AS_OF, "observations_total": len(an["obs"]), "observations_reliable": sum(o["reliable"] for o in an["obs"]),
         "files": [{k: m[k] for k in ("path", "day", "currency", "currency_source", "results_basis", "sha256")} for m in an["metas"]],
         "flag_counts": dict(sorted(flags.items())), "series_total": len(an["floors_all"]), "series_reliable": len(an["floors"]),
         "series_with_2plus_reliable_points": len(deltas), "outliers_suspected": len(an["outliers"]),
         "finding_currency_misread": {
             "description": "7 files dated 2026-11-09 have no '#!currency' header; their comment says BRL. The ad-hoc script that produced "
                            "ORBIX_PRICE_DELTAS_2026-11-30.md read them as USD, creating the '5-10x more expensive' readings of its section 6.",
             "brl_points_with_later_reliable_reading": len(agree),
             "median_ratio_after_conversion": str(sorted(r["ratio_vs_next_reliable"] for r in agree)[len(agree) // 2]) if agree else None,
             "status": "Readings kept as evidence, flagged CURRENCY_AMBIGUITY (blocking) and excluded from reliable baselines."},
         "checks": {"page_completeness": "results_basis per file (explicit_in_file | documented_routine | none)",
                    "currency_detection": "header > comment > default", "decimal_normalization": "money.parse_locale_amount",
                    "duplicate_detection": "obs_id sha1 of series|day|flight|price|currency", "outliers": "2.5x / 0.4x of series median (non-blocking)",
                    "stale": "price_age_days > 7 -> STALE", "passenger_count": "all quote files declare 1 adult", "date_validation": "flight dates parsed by importer"}}
    write_json(out / "29_DATA_QUALITY_REPORT.json", q)
    return deltas, decay, rev, rec


def route_artifacts(out, cfg, routes, edges):
    nodes = sorted({e["origin"] for e in edges} | {e["destination"] for e in edges})
    graph = {"generated_at": AS_OF, "note": "Edges = latest reliable capture day per series, up to 3 cheapest cards (SEARCH_CARD).",
             "nodes": [{"id": a, "city": cfg["airports"][a]["city"], "tz": cfg["airports"][a].get("tz")} for a in nodes],
             "edges": [{"obs_id": e["obs_id"], "from": e["origin"], "to": e["destination"], "flight_date": e["flight_date"], "dep_local": e["dep_local"],
                        "arr_local": e["arr_local"], "plus_days": e["plus_days"], "dep_utc": e["dep_utc"].isoformat(), "arr_utc": e["arr_utc"].isoformat(),
                        "price_usd": e["price_usd"], "stops": e["stops"], "carriers": e["carriers"], "capture_day": e["capture_day"]} for e in edges],
             "corridors": {k: {kk: (vv.isoformat() if isinstance(vv, datetime) else vv) for kk, vv in v["corridor"].items() if kk != "stay_rules_hours"}
                           for k, v in routes.items()}}
    write_json(out / "31_ROUTE_GRAPH.json", graph)
    cols = ["corridor", "itinerary_id", "hub", "segments", "travel_dates", "flight_total_usd", "flight_total_brl", "baggage_total_brl", "baggage_estimate_brl",
            "accommodation_total_brl", "nights_by_city", "transfer_total_brl", "fx_cost_brl", "taxes", "payment_fees_brl", "known_cost_brl",
            "estimated_total_brl", "total_cost_brl", "duration_h", "connection_minutes", "connection_risk", "connection_verdict", "tourism_value",
            "capture_days", "evidence_confidence", "unresolved_constraints"]
    allc, fr = [], []
    for name, r in routes.items():
        for c in sorted(r["cands"], key=lambda c: c["estimated_total_brl"]):
            allc.append({"corridor": name, **c})
        for c in sorted(r["front"], key=lambda c: c["estimated_total_brl"]):
            fr.append({"corridor": name, "archetypes": c.get("archetypes", []), **c})
    write_csv(out / "32_ITINERARY_CANDIDATES.csv", allc, cols)
    write_csv(out / "33_PARETO_FRONTIER.csv", fr, ["corridor", "archetypes"] + cols[1:])
    risk = []
    for mins in (60, 95, 150, 180, 240, 360, 720, 1440, 2880):
        for bag in (True, False):
            for chg in (False, True):
                r, v, why = routegraph.self_transfer_risk(mins, checked_bag=bag, airport_change=chg)
                risk.append({"connection_minutes": mins, "checked_bag": bag, "airport_change": chg, "risk": r, "verdict": v, "reasons": why})
    write_csv(out / "35_SELF_TRANSFER_RISK_MATRIX.csv", risk)
    return allc, fr


def package_artifacts(out, G, cfg, routes, brl_usd):
    B = G["case_B_package"]
    c = packages.compare(B["package_1129"])
    d = packages.deterioration(D(B["package_1129"]["total"]), D(B["package_1130_total"]))
    rows = [{"item": "IntercityHotel Budapest 12-15/02 + MAD-BUD 20kg (29/11)", **{k: c[k] for k in ("package_total", "advertised_standalone", "advertised_savings",
             "advertised_savings_pct", "verified_standalone", "verified_savings", "status")}, "gaps": c["gaps"], "currency": "BRL"},
            {"item": "Same package (30/11)", "package_total": D(B["package_1130_total"]), "status": "ADVERTISED_ONLY", "currency": "BRL",
             "gaps": [f"deterioration {d['delta']} BRL ({d['delta_pct']}%) vs 29/11"]}]
    # stopover increment: Budapest 3 nights vs direct, using the outbound frontier (lodging ESTIMATED)
    out_r = routes.get("outbound MAD -> Beijing")
    if out_r and out_r["cands"]:
        direct = min((x for x in out_r["cands"] if x["hub"] == "SINGLE_TICKET"), key=lambda x: x["flight_total_brl"], default=None)
        bud = min((x for x in out_r["cands"] if x["hub"] == "BUDAPEST"), key=lambda x: x["flight_total_brl"], default=None)
        if direct and bud:
            nightly = D(cfg["lodging_usd"]["cities"]["BUDAPEST"]["budget"]) * brl_usd
            s = packages.stopover_increment(bud["nights_by_city"].get("BUDAPEST", 0), nightly, bud["flight_total_brl"], direct["flight_total_brl"])
            rows.append({"item": f"Stopover Budapest ({bud['itinerary_id']}) vs direct ({direct['itinerary_id']}) - flights observed, lodging ESTIMATED",
                         "currency": "BRL", "status": "ESTIMATED", "package_total": None,
                         "gaps": [f"air saving {s['air_saving']}", f"extra lodging {s['extra_lodging']}", f"net (lodging only) {s['net_cost_of_stopover'] or s['net_cost_lodging_only']}",
                                  "local spend UNKNOWN"]})
    write_csv(out / "34_HOTEL_PACKAGE_COMPARISON.csv", rows, ["item", "currency", "package_total", "advertised_standalone", "advertised_savings",
                                                             "advertised_savings_pct", "verified_standalone", "verified_savings", "status", "gaps"])


def budget_artifacts(out, cfg, routes, an, brl_usd):
    fixed = D(cfg["fixed"]["purchased_ticket"]["total_brl"])
    # China -> Moscow: latest reliable floor per (origin city, date) in the arrival window
    exits = []
    for key, s in an["series"].items():
        o = s["last"]
        if o["dest_city"] == "MOSCOW" and "2027-03-08" <= o["flight_date"] <= "2027-03-16":
            exits.append(o)
    rows = []
    out_r, ret_r = routes.get("outbound MAD -> Beijing"), routes.get("return Moscow -> Madrid")
    mos = cfg["constraints"]["stay_rules_hours"]["MOSCOW"]
    ap = cfg["airports"]
    pool = [c for c in (ret_r["cands"] if ret_r else []) if c["connection_verdict"] != "REJECT"]
    # pair each China->Moscow exit with return departures that respect the Moscow stay rule (min..max hours)
    pairs = []
    for ex_o in exits:
        arr = routegraph._utc(ex_o["flight_date"], ex_o["arr_local"], ex_o["plus_days"], ex_o["destination"], ap)
        ok = [c for c in pool if timedelta(hours=mos["min"]) <= datetime.fromisoformat(c["dep_utc"]) - arr <= timedelta(hours=mos["max"])]
        for ra, key in (("MINIMUM_COST", lambda c: c["estimated_total_brl"]), ("LOWEST_CONNECTION_RISK", lambda c: (c["connection_risk"], c["estimated_total_brl"]))):
            if ok:
                pairs.append((ex_o, ra, min(ok, key=key)))
    best_pairs = {}
    for ex_o, ra, r in pairs:
        tot = ex_o["price_usd"] * brl_usd + r["estimated_total_brl"]
        if ra not in best_pairs or tot < best_pairs[ra][0]:
            best_pairs[ra] = (tot, ex_o, r)
    for oa in ("MINIMUM_COST", "BEST_VALUE", "LOWEST_CONNECTION_RISK", "MINIMUM_DURATION"):
        for ra, (_, exit_best, r) in best_pairs.items():
            o = out_r["labels"].get(oa) if out_r else None
            if not o:
                continue
            ex = q2(exit_best["price_usd"] * brl_usd)
            known = q2(fixed + o["known_cost_brl"] + r["known_cost_brl"] + (ex or 0))
            est = q2(fixed + o["estimated_total_brl"] + r["estimated_total_brl"] + (ex or 0))
            rows.append({"scenario": f"out:{oa} + ret:{ra}", "fixed_air_china_brl": fixed, "outbound": o["itinerary_id"] + " " + o["hub"],
                         "outbound_known_brl": o["known_cost_brl"], "china_to_moscow_floor": f"{exit_best['series_key']} USD {exit_best['price_usd']}" if exit_best else None,
                         "china_to_moscow_brl": ex, "return": r["itinerary_id"] + " " + r["hub"], "return_known_brl": r["known_cost_brl"],
                         "flights_known_total_brl": known, "with_estimates_total_brl": est,
                         "temporal_check": "Moscow stay between exit arrival and return departure validated against stay_rules_hours.MOSCOW; outbound->China exit NOT validated (China legs not modelled here)", "not_included": "China domestic legs, Singapore, lodging in China, transfers, visas, insurance, payment fees"})
    write_csv(out / "36_TRAVEL_BUDGET_SCENARIOS.csv", rows)
    return rows


def scan_artifacts(out, cfg, an):
    ap = cfg["airports"]
    pinned = {"MAD>BEIJING@2027-02-14": D(372), "MAD>BEIJING@2027-02-13": D(508), "MAD>BUDAPEST@2027-02-12": None}
    targets = {k: v for k, v in pinned.items() if v is not None}
    rows = []
    for key, s in an["series"].items():
        o = s["last"]
        rel = scanplan.relevance_for(o["block_origin"], o["dest_city"], cfg.get("stages", []), ap)
        sc, parts = scanplan.score(s["m"], rel, targets.get(key))
        rows.append({"series_key": key, "score": sc, **parts, "mode": scanplan.mode(sc, key in pinned), "pinned": key in pinned,
                     "target_usd": targets.get(key), "latest_usd": s["m"].get("latest_price"), "latest_day": s["m"].get("latest_day"),
                     "regime": s["m"]["regime"], "signal": s["signal"]})
    rows.sort(key=lambda r: (not r["pinned"], -r["score"]))
    write_csv(out / "46_SCAN_PRIORITY_MATRIX.csv", rows)
    focused = [r for r in rows if r["mode"] == "FOCUSED"]
    y = ["# ORBIX scan configuration (generated by python trip.py intel). All values are editable; none bypasses site protections.",
         f"generated_at: \"{AS_OF}\"", "schema_version: \"" + SCHEMA_VERSION + "\"", "collection:",
         "  method: manual_or_agent_browser   # Google Flights public results pages (gl=br); no SerpApi key configured",
         "  accept_page_only_when: \"N results returned\"", "  respect: [robots_and_terms, captcha_never_bypassed, no_login_walls, no_geo_spoofing]",
         "  quote_expiry_days: 7", "modes:", "  wide:", "    cadence: every_3_days        # full grid is ~350 route-dates; budget below caps it",
         "    max_searches_per_run: 60", "  focused:", "    cadence: daily", "    max_searches_per_run: 25", "    include_pinned: true",
         "  conditional:", "    trigger: [latest_within_5pct_of_target, opportunity_reappeared, availability_conflict]", "    max_searches_per_trigger: 5",
         "politeness:", "  min_seconds_between_searches: 20", "  jitter_seconds: [5, 25]", "  backoff_on_block: {initial_minutes: 30, factor: 2, max_hours: 24}",
         "  retry: {max_attempts: 2, only_on: [timeout, incomplete_page]}", "idempotency:", "  dedupe_key: obs_id   # sha1(series|capture_day|flight|price|currency)",
         "  checkpoint_file: data/queue/collection_checkpoint_<date>.json", "cost_budget:", "  serpapi_searches_per_day: 0   # set when a key exists",
         "thresholds:"] + [f"  {k}: {v}" for k, v in opportunity.THRESHOLDS.items()] + [
         "priority_weights:"] + [f"  {k}: {v}" for k, v in scanplan.WEIGHTS.items()] + [
         "pinned_series:"] + [f"  - {{series: \"{k}\", target_usd: {v if v is not None else 'null'}}}" for k, v in pinned.items()] + [
         "golden_watch:", "  - {route: MAD-BUD, date: 2027-02-12, basic_brl: [150, 170], with_20kg_brl: [309, 320], package_3n_brl: [1249, 1300], sources: [wizzair.com, trip.com, booking.com, expedia]}",
         "  - {route: MAD-PEK, date: 2027-02-14, reference_usd: 372, goal: detect_reappearance}",
         f"focused_now: {len(focused)}   # series currently in FOCUSED mode (see 46_SCAN_PRIORITY_MATRIX.csv)"]
    (out / "45_SCAN_CONFIGURATION.yaml").write_text("\n".join(y) + "\n", encoding="utf-8")
    return rows


def run_tests():
    loader = unittest.TestLoader()
    suite = loader.discover(str(ROOT / "tests"))
    res = []

    class R(unittest.TextTestResult):
        def addSuccess(self, t):
            super().addSuccess(t)
            res.append({"test": t.id(), "status": "PASS"})

        def addFailure(self, t, e):
            super().addFailure(t, e)
            res.append({"test": t.id(), "status": "FAIL", "detail": self._exc_info_to_string(e, t)[-800:]})

        def addError(self, t, e):
            super().addError(t, e)
            res.append({"test": t.id(), "status": "ERROR", "detail": self._exc_info_to_string(e, t)[-800:]})

    t0 = time.perf_counter()
    unittest.TextTestRunner(stream=io.StringIO(), resultclass=R).run(suite)
    return res, time.perf_counter() - t0


def brief_artifacts(out, an, routes, deltas, decay, rev, rec, lots, budget, scan_rows):
    s = an["series"]
    pek14 = s.get("MAD>BEIJING@2027-02-14")
    top_decay = sorted(decay, key=lambda r: -r["opportunity_decay_usd"])[:10]
    near = sorted((r for r in deltas if set(r["regimes"]) & {"NEW_HISTORICAL_LOW", "NEAR_HISTORICAL_LOW", "PROMOTIONAL_WINDOW"} and r["freshness"] in ("FRESH", "RECENT")),
                  key=lambda r: r["latest_usd"])
    L = ["# 48 — Daily Intelligence Brief (2026-11-30)", "",
         "Gerado por `python trip.py intel`. Fonte: `data/quotes/*.txt` (Google Flights, mercado BR, SEARCH_CARD) + casos do brief (USER_CONFIRMED).",
         "**Nenhum preço abaixo foi confirmado em checkout**; nenhum sinal é BUY_CANDIDATE porque falta evidência de checkout, bagagem e pagamento.", "",
         "## Resumo executivo", "",
         f"- Observações: {len(an['obs'])} ({sum(o['reliable'] for o in an['obs'])} confiáveis); séries rota×data: {len(an['floors_all'])}; com ≥2 leituras confiáveis: {len(deltas)}.",
         f"- **Achado de qualidade:** as leituras de 09/nov “5–10× mais caras” eram BRL lido como USD pelo script de deltas; convertidas, batem com as leituras seguintes (ver 30_SUSPECTED_OBSERVATIONS.csv).",
         f"- Reversões detectadas: {len(rev)}; séries com deterioração desde o mínimo confiável: {len(decay)}; séries com perda/reaparecimento registrados: {len(rec)}.",
         ]
    if pek14:
        m = pek14["m"]
        L.append(f"- **MAD→Pequim 14/02**: {m['first_reliable_price']} → {m['historical_min']} ({m['historical_min_day']}) → {m['latest_price']} USD. Δ total {m['historical_delta']:+} USD esconde "
                 f"Δ recente {m['latest_delta']:+} USD; deterioração {q2(m['opportunity_decay_pct'] * 100)}% desde o mínimo. Regime **{m['regime']}**, sinal **{pek14['signal']}**. "
                 "Se voltar para ≤ USD 391 (mínimo + 5%), o motor marca REAPPEARED.")
    L += ["- **MAD→Budapeste 12/02 (caso A)**: base Booking BRL 150 → 268 (+118; +78,67%). Com 20 kg: Trip.com BRL 308,99 (+IOF 3,5% ≈ 319,80 no Bradesco) vs Wizz direto ≈ EUR 56 "
          "(≈ BRL 339–346 conforme a rota de pagamento). Leituras de 29/11; preço de hoje com bagagem não observado.",
          "- **Pacote IntercityHotel (caso B)**: BRL 1.249 → ~1.600 (+351; +28,1%). Economia de 222 era *anunciada*, não verificada.",
          f"- **Câmbio**: lote Revolut USD a {q4(lots['revolut-usd-2026-11-30']['historical_rate'])} BRL/USD (realizado); {q4(lots['revolut-usd-2026-11-30']['projected_cashback_adjusted_rate'])} só se o cashback de BRL 100 (PENDING) cair.", "",
          "## Oportunidades perto do mínimo (frescas)", "",
          "| série | último USD | mínimo | regime | sinal | confiança |", "|---|---|---|---|---|---|"]
    for r in near[:12]:
        L.append(f"| {r['series_key']} | {r['latest_usd']} ({r['latest_day']}) | {r['historical_min_usd']} | {r['regime']} | {r['signal']} | {r['confidence']} |")
    L += ["", "## Maiores deteriorações (oportunidades perdidas)", "", "| série | mínimo (dia) | último | decay USD | decay % | regime |", "|---|---|---|---|---|---|"]
    for r in top_decay:
        L.append(f"| {r['series_key']} | {r['historical_min_usd']} ({r['historical_min_day']}) | {r['latest_usd']} | {r['opportunity_decay_usd']} | {r['opportunity_decay_pct']}% | {r['regime']} |")
    L += ["", "## Tabela de oportunidades (campos mínimos)", "",
          "| opportunity_id | route | flight_date | source | currency | current | hist_min | previous | latest_delta | decay | baggage | evidence_stage | flags | recommendation | confidence | last_verified_at |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    picks = [k for k in ("MAD>BEIJING@2027-02-14", "MAD>BEIJING@2027-02-13", "MAD>BEIJING@2027-02-12") if k in s] + [r["series_key"] for r in near[:5]]
    for k in dict.fromkeys(picks):
        x = s[k]
        m, o = x["m"], x["last"]
        L.append(f"| OPP-{hashlib.sha1(k.encode()).hexdigest()[:8]} | {o['origin']}>{o['dest_city']} | {o['flight_date']} | Google Flights (BR) | USD | {m['latest_price']} | {m['historical_min']} | "
                 f"{m.get('previous_price', '—')} | {m.get('latest_delta', '—')} | {m['opportunity_decay']} | {o['baggage'].get('checked', 'UNKNOWN')} | {o['evidence_stage']} | "
                 f"{', '.join(sorted(set(o['quality_flags'])))} | {x['signal']} | {x['confidence'][1]} | {m['latest_day']} |")
    L += ["", "## Validações pendentes", "Ver `49_PENDING_VALIDATIONS.md`. Prioridade: (1) reler MAD→Pequim 12–14/02 hoje; (2) checar MAD→BUD 20 kg na Wizz e Trip.com; "
          "(3) confirmar cashback Revolut; (4) taxa do Wizz Discount Club.", ""]
    (out / "48_DAILY_INTELLIGENCE_BRIEF.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    # 37: decision brief over the Pareto frontiers
    T = ["# 37 — Decision brief: itinerários de topo (fronteira de Pareto)", "",
         "Custos: voos = cards observados (USD × ECB 30/11); bagagem e hospedagem = **ESTIMATED** (config); transferes, taxas de pagamento = UNKNOWN.",
         "A fronteira não reduz tudo a uma métrica: cada arquétipo otimiza um critério. BEST_VALUE usa um peso explícito (BRL 150 por ponto turístico, editável).", ""]
    for name, r in routes.items():
        T += [f"## {name}", "", f"Candidatos válidos: {len(r['cands'])} (rejeitados por conexão: {sum(c['connection_verdict'] == 'REJECT' for c in r['cands'])}).", "",
              "| arquétipo | itinerário | voos BRL (obs.) | total c/ estimativas | duração h | risco | turismo | não resolvido |", "|---|---|---|---|---|---|---|---|"]
        for k, c in r["labels"].items():
            T.append(f"| {k} | {c['hub']}: {' + '.join(c['segments'])} | {c['known_cost_brl']} | {c['estimated_total_brl']} | {c['duration_h']} | {c['connection_risk']} ({c['connection_verdict']}) | "
                     f"{c['tourism_value']} | {len(c['unresolved_constraints'])} itens |")
        T.append("")
        for k, c in list(r["labels"].items())[:3]:
            T += [f"**{k} — {c['hub']}.** Relevante porque {('minimiza o custo conhecido' if k == 'MINIMUM_COST' else 'equilibra custo e valor turístico' if k == 'BEST_VALUE' else 'otimiza ' + k.lower().replace('_', ' '))}. "
                  f"Inclui só a tarifa do card do Google Flights (bagagem não incluída: {c['baggage_estimate_brl'] or 'conhecida'} estimado). "
                  f"Antes de comprar: {'; '.join(c['unresolved_constraints'][:3])}. Pagamento: tarifa em USD → saldo USD Revolut a 5,5661 é a rota de menor custo histórico "
                  "*se* o cartão for aceito (não verificado); a reposição custa o câmbio do dia.", ""]
    T += ["## Por que uma alternativa nominalmente mais cara pode ser melhor", "",
          "- Um stopover de 2–3 noites custa hospedagem (sempre contada), mas troca uma conexão curta e desprotegida por uma separação de bilhetes com folga de ≥24 h.",
          "- Uma tarifa 20 kg no site da companhia pode superar um card Basic barato quando a bagagem é necessária (caso A).",
          "- Um preço em BRL de comerciante internacional pode custar 3,5% a mais (IOF) do que parece."]
    (out / "37_TOP_ITINERARIES_DECISION_BRIEF.md").write_text("\n".join(T) + "\n", encoding="utf-8")


TRACE = [
    ("1 Context recovery", "00_REPOSITORY_AUDIT.md, 02_RECOVERED_TRAVEL_CONTEXT.md", "-", "DONE"),
    ("3 Golden cases A-E", "tests/fixtures/golden_cases.json", "test_intel_acceptance", "DONE"),
    ("4.1 Fare normalization", "intel/fares.py normalize/compare", "T01,T02,T14", "DONE"),
    ("4.2 Fare fingerprint + equivalence", "intel/fares.py fingerprint/equivalence", "T01,T11", "DONE"),
    ("4.3 Baggage normalization 0/10/20/23/26/32", "intel/fares.py baggage_cost; 13_BAGGAGE_COMPARISON.csv", "T02", "DONE"),
    ("4.4 Bundle optimizer", "intel/fares.py bundle_savings", "-", "DONE (function; no bundle data yet)"),
    ("4.5 Membership economics", "intel/fares.py membership_*; 15_MEMBERSHIP_BREAK_EVEN.csv", "T11", "DONE (fee UNKNOWN)"),
    ("5 Evidence stages + availability conflict", "intel/contracts.py; opportunity.confidence/signal", "T10,T20", "DONE"),
    ("5 Multi-source live collection", "-", "-", "NOT DONE (no live run; see 49)"),
    ("6 POS / regional pricing", "contracts.POS_CAUSES; case D test", "TRegionalPricing", "PARTIAL (model + golden; no experiment run)"),
    ("6.3 Russia payment feasibility", "finance_profile methods.accepted_in_russia = null", "-", "PARTIAL (constraint modelled as UNKNOWN)"),
    ("7.3 FX benchmark", "intel/finance.py; 18_FX_BENCHMARK.csv", "T05", "DONE"),
    ("7.4 Historical vs replacement", "finance.historical_vs_replacement/lot_costs", "T15", "DONE"),
    ("7.5 Payment route optimizer", "finance.payment_routes; 20_PAYMENT_ROUTE_COMPARISON.csv", "T12,T14", "DONE (acceptance flags UNKNOWN)"),
    ("7.6 China CNY payments", "finance_profile accepted_alipay_wechat = null", "-", "NOT DONE (no observations)"),
    ("8 Package intelligence", "intel/packages.py; 34_HOTEL_PACKAGE_COMPARISON.csv", "T07", "DONE"),
    ("8.3 Stopover tourism", "packages.stopover_increment; routegraph tourism_value", "-", "DONE (scores ESTIMATED)"),
    ("9 Route graph + Pareto", "intel/routegraph.py; 31-33", "T08,T13", "DONE (outbound + Moscow->Madrid corridors)"),
    ("9 Trains", "-", "-", "NOT DONE (no observed train fares)"),
    ("10 Opportunity metrics/regimes/signals/memory", "intel/opportunity.py; 25-28", "T06,T17,T19,T20", "DONE"),
    ("10.5 Campaign periods", "opportunity.campaign_period; 24 column", "-", "DONE (descriptive only)"),
    ("11 Scan strategy", "intel/scanplan.py; 45, 46", "-", "DONE (plan; collection stays manual)"),
    ("12 Data contracts", "intel/contracts.py; 09_DATA_CONTRACTS.json", "TContracts", "DONE"),
    ("13 Data quality", "intel/observations.py; 29, 30", "T09,T16", "DONE"),
    ("14 Statistics (descriptive only)", "opportunity.metrics; forecast_allowed", "T19", "DONE"),
    ("15 Frontend views", "-", "-", "NOT DONE (deferred; JSON/CSV ready for UI)"),
    ("16 Decision output", "37, 48", "-", "DONE"),
    ("17 Audit artifacts + ZIP", "this directory", "-", "DONE"),
    ("19 Phase 8 live run", "-", "-", "NOT DONE (no collection in this session)"),
]


def manifest(out, test_res):
    items = []
    for p in sorted(out.iterdir()):
        if p.is_file() and p.name not in ("MANIFEST.json",) and not p.name.endswith(".zip"):
            items.append({"artifact_name": p.name, "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "bytes": p.stat().st_size})
    write_json(out / "MANIFEST.json", {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"), "as_of": AS_OF, "schema_version": SCHEMA_VERSION,
        "generator": "python trip.py intel", "source_files": [{"path": m["path"], "sha256": m["sha256"]} for m in observations.load()[1]]
        + [{"path": p, "sha256": hashlib.sha256((ROOT / p).read_bytes()).hexdigest()} for p in ("config/trip.json", "config/finance_profile.json", "data/fx.json",
                                                                                                "tests/fixtures/golden_cases.json", "data/intel/reference_fx.json")
           if (ROOT / p).exists()],
        "implementation_status": {"implemented": [t[0] for t in TRACE if t[3].startswith("DONE")], "partial": [t[0] for t in TRACE if t[3].startswith("PARTIAL")],
                                  "not_implemented": [t[0] for t in TRACE if t[3].startswith("NOT")]},
        "test_status": {"total": len(test_res), "passed": sum(r["status"] == "PASS" for r in test_res),
                        "failed": [r["test"] for r in test_res if r["status"] != "PASS"]},
        "evidence_status": "Quote files = SEARCH_CARD (OBSERVED). Golden cases = user reports (USER_CONFIRMED). No checkout confirmed. No live run in this session.",
        "known_limitations": "see 44_KNOWN_LIMITATIONS.md", "artifacts": items})


def build_zip(out):
    z = out / "ORBIX_TRAVEL_INTELLIGENCE_AUDIT_2026-11-30.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in sorted(out.iterdir()):
            if p.is_file() and p.suffix != ".zip":
                zf.write(p, f"audit/{p.name}")
        for rel in ("src/flightintel/intel", "tests/test_intel_acceptance.py", "tests/fixtures/golden_cases.json", "config/finance_profile.json"):
            src = ROOT / rel
            for f in ([src] if src.is_file() else sorted(src.glob("*.py"))):
                zf.write(f, f"code/{f.relative_to(ROOT).as_posix()}")
    return z


def run(out=None, make_zip=True, with_tests=True):
    out = Path(out or OUT_DEFAULT)
    out.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    profile = finance.load_profile()
    G = golden()
    ref = reference_fx()
    t0 = time.perf_counter()
    an = analyse(cfg, ref)
    write_json(out / "09_DATA_CONTRACTS.json", contracts.as_json_schema())
    write_csv(out / "03_EXISTING_DATA_INVENTORY.csv",
              [{"path": m["path"], "kind": "bronze quote file", "capture_day": m["day"], "currency": m["currency"], "currency_source": m["currency_source"],
                "results_basis": m["results_basis"] or "UNCONFIRMED", "observations": sum(1 for o in an["obs"] if o["evidence"]["path"] == m["path"]),
                "sha256": m["sha256"]} for m in an["metas"]]
              + [{"path": p, "kind": k, "sha256": hashlib.sha256((ROOT / p).read_bytes()).hexdigest() if (ROOT / p).is_file() else None}
                 for p, k in (("data/quotes.sqlite", "silver: local SQLite (git-ignored)"), ("data/deploy/quotes.sqlite", "deploy SQLite (built)"),
                              ("data/precomputed/insights.json", "gold: precomputed insights"), ("data/fx.json", "daily FX (ECB/CBR)"),
                              ("config/trip.json", "trip constraints"), ("config/airports.json", "airports/tz"), ("config/cities.json", "city notes"),
                              ("reports/ORBIX_PRICE_DELTAS_2026-11-30.md", "previous delta report (preserved)"),
                              ("reports/ORBIX_PRICE_MOVEMENT_2026-11-30.md", "previous movement report"))])
    write_csv(out / "05_REQUIREMENTS_TRACEABILITY.csv", [{"requirement": a, "implementation": b, "tests": c, "status": d} for a, b, c, d in TRACE])
    Q, _ = fare_artifacts(out, G, ref, profile)
    lots, _ = finance_artifacts(out, G, ref, profile, Q)
    deltas, decay, rev, rec = history_artifacts(out, an, ref)
    routes, edges, brl_usd = corridors(cfg, an, ref)
    route_artifacts(out, cfg, routes, edges)
    package_artifacts(out, G, cfg, routes, brl_usd)
    budget = budget_artifacts(out, cfg, routes, an, brl_usd)
    scan_rows = scan_artifacts(out, cfg, an)
    brief_artifacts(out, an, routes, deltas, decay, rev, rec, lots, budget, scan_rows)
    write_json(out / "39_GOLDEN_CASES.json", G)
    total = time.perf_counter() - t0
    test_res, t_tests = run_tests() if with_tests else ([], 0)
    write_json(out / "40_TEST_RESULTS.json", {"run_at": datetime.now(UTC).isoformat(timespec="seconds"), "python": __import__("sys").version.split()[0],
                                             "duration_s": round(t_tests, 3), "total": len(test_res), "passed": sum(r["status"] == "PASS" for r in test_res),
                                             "results": test_res})
    perf = ["# 42 — Performance report", "", f"Medido em {datetime.now(UTC).isoformat(timespec='seconds')} (Python {__import__('sys').version.split()[0]}, Windows).", "",
            "| etapa | segundos |", "|---|---|", f"| carregar + normalizar {len(an['obs'])} observações (bronze→silver) | {an['timing']['load_s']:.3f} |",
            f"| métricas/regimes/sinais de {len(an['series'])} séries | {an['timing']['series_s']:.3f} |",
            f"| geração completa dos artefatos de dados | {total:.3f} |", f"| suíte de testes ({len(test_res)}) | {t_tests:.3f} |", "",
            f"Grafo: {len(edges)} arestas; candidatos: " + ", ".join(f"{k}: {len(v['cands'])}" for k, v in routes.items()) + ".",
            "Sem gargalos: tudo é linear no número de observações, exceto a combinação de 2 pernas por corredor (pares filtrados por cidade e janela)."]
    (out / "42_PERFORMANCE_REPORT.md").write_text("\n".join(perf) + "\n", encoding="utf-8")
    manifest(out, test_res)
    z = build_zip(out) if make_zip else None
    return {"out": out, "zip": z, "tests": test_res, "obs": len(an["obs"]), "series": len(an["series"]), "deltas": len(deltas),
            "reversals": len(rev), "routes": {k: len(v["cands"]) for k, v in routes.items()}}
