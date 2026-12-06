"""Read-only JSON views of the Travel Intelligence layer for the web app (GET /api/intel/*).

Nothing here writes a file or touches the network: reference FX comes from the cache (data/intel/reference_fx.json) only.
Serialization contract (`jsonable`): Decimal -> string (exact, e.g. "571.00"), None -> null meaning UNKNOWN (never zero),
datetime -> ISO-8601. Every price carries a `value_basis`:
  OBSERVED   read from a source as is (a Google Flights card: evidence stage SEARCH_CARD, unconfirmed at checkout)
  CONVERTED  an observed price converted with a dated FX rate (derived; shows the calculation)
  ESTIMATED  a planning estimate from config (lodging, baggage), never an observation
  UNKNOWN    the value is not known; the field is null
"""
import json
import threading
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from ..core import ROOT, load_config
from . import SCHEMA_VERSION, audit, finance, observations, opportunity
from .money import q2, q4

_lock = threading.Lock()
_cache = {}


def jsonable(v):
    if isinstance(v, Decimal):
        return f"{v:f}"
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, dict):
        return {str(k): jsonable(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [jsonable(x) for x in v]
    return v


def _inputs():
    files = sorted(observations.QUOTE_DIR.glob("browser_quotes_*.txt")) if observations.QUOTE_DIR.exists() else []
    fx = ROOT / "data/fx.json"
    if not files or not fx.exists():
        raise PermissionError("Travel Intelligence needs data/quotes/browser_quotes_*.txt and data/fx.json, which this deployment does not include.")
    extra = [fx, audit.REF_CACHE, finance.PROFILE_PATH, ROOT / "config/trip.json", ROOT / "config/airports.json"]
    return tuple((p.name, p.stat().st_mtime_ns) for p in files + [p for p in extra if p.exists()])


def _analysis():
    """audit.analyse + corridors, recomputed only when a quote file, FX table, profile or config changed."""
    stamp = _inputs()
    with _lock:
        if _cache.get("stamp") == stamp:
            return _cache["data"]
        cfg = load_config()
        ref = audit.reference_fx(fetch=False)
        an = audit.analyse(cfg, ref)
        routes, edges, brl_usd = audit.corridors(cfg, an, ref)
        fx_rows = json.loads((ROOT / "data/fx.json").read_text(encoding="utf-8"))
        data = {"cfg": cfg, "ref": ref, "an": an, "routes": routes, "edges": edges, "brl_usd": brl_usd,
                "rate": observations.fx_per_usd(fx_rows)}
        _cache.update(stamp=stamp, data=data)
        return data


# ---------------------------------------------------------------- opportunities
def _point(o, rate, in_metrics, min_day):
    ccy, day = o["currency"], o["capture_day"]
    per_usd = rate(ccy, day)
    if o["price_usd"] is None:
        calc, basis = f"{o['price']} {ccy}: no {ccy}/USD rate on or before {day} -> USD UNKNOWN", "UNKNOWN"
    elif ccy == "USD":
        calc, basis = f"{o['price']} USD as shown on the card (no conversion)", "OBSERVED"
    else:
        calc, basis = f"{o['price']} {ccy} / {per_usd} {ccy} per USD (data/fx.json, nearest day <= {day}) = {q2(o['price_usd'])} USD", "CONVERTED"
    blocking = sorted(set(o["quality_flags"]) & observations.BLOCKING_FLAGS)
    if in_metrics:
        reason = f"cheapest reliable card captured on {day}; used for the series metrics"
        if day == min_day:
            reason += " and it is the reliable minimum"
    else:
        reason = "excluded from metrics: blocking flag(s) " + ", ".join(blocking) if blocking else "excluded from metrics"
    ev = o["evidence"]
    return {"obs_id": o["obs_id"], "capture_day": day, "captured_at": o["captured_at"],
            "price": o["price"], "currency": ccy, "currency_source": o["currency_source"], "price_usd": q2(o["price_usd"]),
            "value_basis": basis, "reliable": o["reliable"], "in_metrics": in_metrics, "is_reliable_min": in_metrics and day == min_day,
            "flight": {"origin": o["origin"], "destination": o["destination"], "flight_date": o["flight_date"], "dep_local": o["dep_local"],
                       "arr_local": o["arr_local"], "plus_days": o["plus_days"], "stops": o["stops"], "duration_min": o["duration_min"],
                       "carriers": o["carriers"], "baggage": o["baggage"]},
            "evidence": {"source": o["source"], "point_of_sale": o["point_of_sale"], "stage": o["evidence_stage"],
                         "info_class": ev["info_class"], "path": ev["path"], "line": ev["line"], "sha256": ev["sha256"],
                         "quality_flags": list(o["quality_flags"]), "blocking_flags": blocking, "calculation": calc, "reason": reason}}


def opportunities():
    d = _analysis()
    an, rate = d["an"], d["rate"]
    out = []
    for key in sorted(set(an["floors_all"]) | set(an["series"])):
        s = an["series"].get(key)
        reliable_days = s["days"] if s else {}
        min_day = s["m"].get("historical_min_day") if s else None
        pts = [_point(o, rate, True, min_day) for _, o in sorted(reliable_days.items())]
        for day, o in sorted(an["floors_all"].get(key, {}).items()):
            if not o["reliable"] and (day not in reliable_days or o["obs_id"] != reliable_days[day]["obs_id"]):
                pts.append(_point(o, rate, False, min_day))       # the day's cheapest card was unreliable: shown, never counted
        pts.sort(key=lambda p: (p["capture_day"], not p["in_metrics"]))
        first = next(iter(an["floors_all"].get(key, {}).values()), None) or (s["last"] if s else None)
        row = {"series_key": key, "origin": first["block_origin"] if first else None, "dest_city": first["dest_city"] if first else None,
               "flight_date": first["flight_date"] if first else None, "points": pts}
        if s:
            m = {k: v for k, v in s["m"].items() if not k.startswith("_") and k not in ("regime", "regimes")}
            for k in ("historical_delta_pct", "opportunity_decay_pct", "latest_delta_pct"):
                if m.get(k) is not None:
                    m[k] = q4(m[k] * 100)                        # ratio -> percent
            for k, v in list(m.items()):
                if isinstance(v, Decimal) and not k.endswith("_pct"):
                    m[k] = q2(v)
            mem = s["mem"]
            row.update({"metrics": m, "regime": s["m"]["regime"], "regimes": s["m"]["regimes"], "signal": s["signal"], "signal_reason": s["why"],
                        "confidence": {"score": s["confidence"][0], "label": s["confidence"][1]},
                        "comparability": {"same_flight": s["comparability"]["same_flight"], "comparable": s["comparability"]["comparable"],
                                          "reasons": s["comparability"]["reasons"],
                                          "latest_flight_track": [{"capture_day": dd, "price_usd": q2(v)} for dd, v in s["comparability"]["latest_flight_track"]]},
                        "memory": {"best_price_usd": q2(mem["best_price"]), "best_day": mem["best_day"], "currently_open": mem["currently_open"],
                                   "window_days_observed": mem["window_days_observed"], "losses": mem["losses"], "reappearances": mem["reappearances"],
                                   "decay_usd": q2(mem["decay"]),
                                   "events": [{"kind": e["kind"], "at": e["at"], "price_usd": q2(e["price"]), "reference_usd": q2(e["reference"])}
                                              for e in mem["events"]]}})
        else:
            row.update({"metrics": {"observation_count": 0}, "regime": "INSUFFICIENT_DATA", "regimes": ["INSUFFICIENT_DATA"],
                        "signal": "INSUFFICIENT_EVIDENCE", "signal_reason": "no reliable observation: every capture carries a blocking flag",
                        "confidence": {"score": None, "label": "UNKNOWN"}, "memory": None, "comparability": None})
        out.append(row)
    return jsonable({"schema_version": SCHEMA_VERSION, "as_of": audit.AS_OF, "currency": "USD", "series": out,
                     "captured_at_basis": "capture time is not recorded in the quote files: day from the file name, 12:00 BRT assumed",
                     "files": [{"path": m["path"], "capture_day": m["day"], "currency": m["currency"], "currency_source": m["currency_source"],
                                "results_basis": m["results_basis"], "sha256": m["sha256"]} for m in an["metas"]],
                     "thresholds": opportunity.THRESHOLDS, "blocking_flags": sorted(observations.BLOCKING_FLAGS),
                     "note": "Descriptive statistics of SEARCH_CARD prices (Google Flights, BR point of sale). No forecast. "
                             "A BUY_CANDIDATE needs checkout, baggage, total and payment evidence; none exists for these series."})


# ---------------------------------------------------------------- pareto
VALUE_BASIS = {"flight_total_usd": "OBSERVED", "flight_total_brl": "CONVERTED", "known_cost_brl": "CONVERTED",
               "baggage_total_brl": "UNKNOWN when null", "baggage_estimate_brl": "ESTIMATED", "accommodation_total_brl": "ESTIMATED",
               "estimated_total_brl": "ESTIMATED", "total_cost_brl": "UNKNOWN when null", "transfer_total_brl": "UNKNOWN when null",
               "fx_cost_brl": "UNKNOWN when null", "payment_fees_brl": "UNKNOWN when null", "tourism_value": "ESTIMATED (preference score)"}


CANDIDATE_FIELDS = ("itinerary_id", "hub", "travel_dates", "flight_total_brl", "estimated_total_brl", "total_cost_brl", "duration_h",
                    "connection_risk", "connection_verdict", "tourism_value", "evidence_confidence")


def pareto():
    """Every candidate in compact form plus the full record of each frontier member (sorted by estimated total)."""
    d = _analysis()
    out = []
    for name, r in d["routes"].items():
        front_ids = {c["itinerary_id"] for c in r["front"]}
        c = r["corridor"]
        cands = sorted(r["cands"], key=lambda x: (x["estimated_total_brl"], x["duration_h"]))
        out.append({"name": name, "origin_city": c["origin_city"], "dest_city": c["dest_city"], "hubs": c["hubs"],
                    "window": {"earliest_dep_utc": c["earliest_dep_utc"], "latest_arr_utc": c["latest_arr_utc"]},
                    "candidate_count": len(cands), "frontier_count": len(front_ids),
                    "labels": {k: v["itinerary_id"] for k, v in r["labels"].items()},
                    "frontier": [{**x, "archetypes": x.get("archetypes", [])} for x in cands if x["itinerary_id"] in front_ids],
                    "candidates": [{k: x[k] for k in CANDIDATE_FIELDS} | {"on_frontier": x["itinerary_id"] in front_ids} for x in cands]})
    return jsonable({"schema_version": SCHEMA_VERSION, "as_of": audit.AS_OF, "brl_per_usd": d["brl_usd"], "value_basis": VALUE_BASIS,
                     "edges": len(d["edges"]), "corridors": out,
                     "note": "Built only from the latest reliable capture of each series. REJECTed self-transfers never reach the frontier. "
                             "total_cost_brl stays null (UNKNOWN) while baggage, transfers or payment fees are unknown."})


# ---------------------------------------------------------------- payments
def payments():
    ref = audit.reference_fx(fetch=False)
    profile = finance.load_profile()
    lots, rows = audit.payment_rows(profile, ref)
    days = sorted(dd for dd in ref if dd <= audit.AS_OF)
    return jsonable({"schema_version": SCHEMA_VERSION, "as_of": audit.AS_OF,
                     "reference": {"day": days[-1], "rate_date": ref[days[-1]]["rate_date"], "source": ref[days[-1]]["source"],
                                   "brl_per_unit": {k: q4(v) for k, v in audit.brl_per_unit(ref, audit.AS_OF).items()}} if days else None,
                     "purchases": [{"label": l, "price": p, "currency": c, "merchant_international": i} for l, p, c, i in audit.PURCHASES],
                     "routes": rows, "lots": list(lots.values()),
                     "note": "Nothing is executed. cost_brl null = UNKNOWN (a fee or rate is missing). PAYMENT_UNVERIFIED: acceptance of the "
                             "method at checkout was not observed."})


# ---------------------------------------------------------------- Quali-T flight concierge
STATUS_ORDER = ("QUALIFIED", "CONDITIONAL", "ACCEPTED_EXCEPTION", "UNKNOWN", "REJECTED")
PICK_LABELS = {"best_direct": "Best direct flight", "lowest_burden": "Best comfort (lowest travel burden)",
               "fastest_qualified": "Fastest qualified", "cheapest_qualified": "Cheapest qualified",
               "best_protected_connection": "Best protected connection", "best_value": "Best overall value"}


def _why(kind, r, policy):
    rate = policy.get("value_usd_per_burden_point", 10)
    base = {"best_direct": "Nonstop: no connection, no transfer risk.",
            "lowest_burden": f"Lowest travel burden on this route ({r['burden']} points).",
            "fastest_qualified": f"Shortest total journey ({r['elapsed_h']} h) among options that pass the policy.",
            "cheapest_qualified": "Lowest price among options that pass the hard constraints.",
            "best_protected_connection": "Cheapest connection sold on a single protected ticket.",
            "best_value": f"Lowest price + USD {rate} per burden point on the price/burden/confidence frontier."}[kind]
    if r.get("pick_basis") == "CONDITIONAL_ONLY" or r["status"] == "CONDITIONAL":
        base += " Conditional: " + ", ".join(x.split(":")[0].replace("_", " ").lower() for x in r["reasons"]) + "."
    return base


def concierge():
    """Quali-T Flight Concierge: eligibility, burden, quality premium and labelled picks per benchmark route.
    Source: latest data/benchmarks/qualit_routes_*.json (real browser reads) + config/profiles/qualit_personal.json."""
    import csv as _csv
    from . import quality as Q
    files = sorted((ROOT / "data" / "benchmarks").glob("qualit_routes_*.json"))
    if not files:
        return {"routes": [], "note": "no benchmark data"}
    policy = Q.load_policy()
    its = json.loads(files[-1].read_text(encoding="utf-8"))["itineraries"]
    rows = Q.evaluate(its, policy)
    by_id = {i["id"]: i for i in its}
    routes = []
    for route in dict.fromkeys(i["route"] for i in its if "(hist)" not in i["route"]):   # historical regressions stay in tests only
        rr = [r for r in rows if by_id[r["id"]]["route"] == route]
        for r in rr:
            it = by_id[r["id"]]
            r.update({"dep": it.get("dep"), "arr": it.get("arr"), "layovers": it.get("layovers") or [], "checked_kg": it.get("checked_kg"),
                      "note": it.get("note", ""), "verified": it.get("verified", False)})
        rr.sort(key=lambda r: (STATUS_ORDER.index(r["status"]), r["price"]))
        picks = Q.picks(rr)
        pk = [{"kind": k, "label": PICK_LABELS[k], "id": v["id"], "price": v["price"], "basis": v.get("pick_basis", "QUALIFIED"),
               "why": _why(k, v, policy)} for k, v in picks.items()]
        premium = None
        direct = picks.get("best_direct")
        conns = [r for r in rr if not r["nonstop"] and r["status"] in ("QUALIFIED", "CONDITIONAL")]
        # compare with the connection that offers the best value (price + rate x burden), qualified or conditional
        rate = policy.get("value_usd_per_burden_point", 10)
        alt = min(conns, key=lambda r: r["price"] + rate * r["burden"]) if conns else None
        if direct and alt:
            a, b = by_id[direct["id"]], by_id[alt["id"]]
            key = "-".join(route.split()[0].split("-")[:2])
            stay = (policy.get("segment_overrides", {}).get(key, {}) or {}).get("origin_is_stay", False)
            preserved = max(0.0, (datetime.fromisoformat(a["dep"]) - datetime.fromisoformat(b["dep"])).total_seconds() / 3600) if stay else 0.0
            premium = {"better": direct["id"], "versus": alt["id"], "versus_status": alt["status"],
                       **Q.quality_premium(a, b, policy, round(preserved, 2))}
        routes.append({"route": route, "counts": {s: sum(r["status"] == s for r in rr) for s in STATUS_ORDER}, "picks": pk,
                       "premium": premium, "options": rr})
    cov_file = ROOT / "artifacts" / "audit" / "2026-12-03_qualit" / "03_SOURCE_COVERAGE_BENCHMARK.csv"
    coverage = list(_csv.DictReader(cov_file.open(encoding="utf-8"))) if cov_file.exists() else []
    h = policy["hard"]
    return jsonable({"profile": policy["profile"], "version": policy["version"], "data_file": files[-1].name,
                     "policy": {"max_total_h": h["max_total_duration_min"] / 60, "max_connections": h["max_connections_international"],
                                "max_connection_h": h.get("max_connection_minutes", 0) / 60, "min_checked_kg": h["min_checked_kg_international"],
                                "excluded_countries": h["excluded_transit_countries"], "excluded_airports": h["excluded_transit_airports"],
                                "no_overnight_layover": h["reject_overnight_airport_layover"], "no_self_transfer": h["reject_unprotected_self_transfer"],
                                "wtp_usd_per_hour": policy["willingness_to_pay"]["usd_per_hour_saved"]},
                     "routes": routes, "coverage": coverage,
                     "note": "Prices are list prices from browser reads (not checkout-verified). Missing data lowers confidence; it never helps a score."})


# ---------------------------------------------------------------- Journey master plan
def plan():
    """Defined trip plan (stops, inbound legs, booking status, payer). No amounts."""
    from .plan import view
    return jsonable(view())


# ---------------------------------------------------------------- Quali-T Explore
def explore():
    """Explore catalog joined with the itinerary: relations, hotel observations, collections, bundles, southern scenarios."""
    from .explore import build
    return jsonable(build())


# ---------------------------------------------------------------- Price Pulse market dimensions
def pulse():
    """Intraday movement, departure-date spread and quality premium from the observation log (config/pulse.json)."""
    from .pulse import build
    return jsonable(build())


# ---------------------------------------------------------------- CA720 on the Air China Hungary storefront
def ca720_official():
    """Native HUF fares, USD/EUR/BRL normalization, direct vs OTA spread, Premium Economy upgrade, 14 vs 15 Feb. Reads the cache only."""
    from .ca720_hu import build
    return jsonable(build())


# ---------------------------------------------------------------- Asian gateway intelligence
def gateways():
    """Ranked alternatives to CA720 through Chinese and nearby Asian gateways, 14/15 Feb 2027. Reads data + cached FX only."""
    from .gateways import build
    return jsonable(build())


# ---------------------------------------------------------------- Itinerary manifest (canonical plan, ORBIX 3)
def itinerary():
    """Chronological itinerary, validation, booking status, rail windows, hotel ownership/balance, price history, decisions."""
    from ..itinerary.view import build
    return jsonable(build())


def itinerary_share():
    """Presentation view of the itinerary without private booking identifiers or payment details beyond the shared ledger."""
    from ..itinerary.view import build
    return jsonable(build(share_view=True))


# ---------------------------------------------------------------- Travel Cost Intelligence (single engine: itinerary/costs.py)
def itinerary_finance(assumptions=None, overrides=None):
    """Per-traveler costs (EUR/BRL/USD/RUB), lodging and transport metrics, cashflows and settlement. `overrides` = what-if scenario
    (never persisted, never changes bookings, payments or the manifest)."""
    from datetime import timezone
    from ..itinerary import costs, manifest as M
    from ..itinerary.pricing import load_rates
    from ..itinerary.view import build
    m = M.load()
    v = build(m=m)
    today = datetime.now(timezone.utc).date()
    return jsonable(costs.build(v, m, load_config().get("fixed") or {}, load_rates(), today, assumptions, overrides))
