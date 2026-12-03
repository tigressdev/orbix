"""Temporal route graph for one corridor (origin city -> [hub stopover] -> destination city) built ONLY from observed fares.

Nodes are timed airport events; edges are observed flights (exact date and clock times from the card) plus the stay at the
hub between two separately ticketed flights. Two fares are combined only when the second departs after the first arrives
plus the self-transfer minimum (date compatibility, TEST 08). Route floors across dates are never combined.

Costs are kept in three layers:  observed (flights, from cards)  |  estimated (checked bags per separate ticket, lodging
from config, labeled ESTIMATED)  |  unknown (listed in unresolved_constraints). Nothing unknown is summed as zero.
"""
import hashlib
from datetime import datetime, timedelta

from ..core import to_utc
from .money import D, add, q2

DEFAULTS = {
    "min_self_transfer_min_with_bag": 180, "min_self_transfer_min_no_bag": 120, "long_layover_hours": 24,
    "value_per_tourism_point_brl": D(150),         # preference weight for BEST_VALUE (ESTIMATED, editable)
    "checked_bag_estimate_brl": D(250),            # config costs_brl.extra_checked_bag_per_separate_ticket (ESTIMATED)
    "tourism_scores": {"BUDAPEST": 8, "VIENNA": 8, "PRAGUE": 8, "ISTANBUL": 9, "WARSAW": 6, "BELGRADE": 6, "GENEVA": 7,
                       "ZURICH": 7, "ZAGREB": 6, "KRAKOW": 7},
}


def self_transfer_risk(conn_minutes, checked_bag=True, airport_change=False, immigration=True, protected=False, p=DEFAULTS):
    """-> (risk 0..1, verdict OK|FLAG|REJECT, reasons). Separate tickets: a missed second flight is not protected."""
    if protected:
        return D("0.05"), "OK", ["protected connection (single ticket)"]
    if conn_minutes is None:
        return D(1), "REJECT", ["connection time unknown"]
    reasons = ["separate tickets: no protection"]
    floor = p["min_self_transfer_min_with_bag"] if checked_bag else p["min_self_transfer_min_no_bag"]
    if airport_change:
        floor += 120
        reasons.append("airport change")
    if conn_minutes < floor:
        return D("0.95"), "REJECT", reasons + [f"{conn_minutes} min < minimum {floor} min (bag recheck{', immigration' if immigration else ''})"]
    h = conn_minutes / 60
    risk = D("0.10") if h >= p["long_layover_hours"] else D("0.35") if h >= 6 else D("0.60")
    if checked_bag:
        reasons.append("checked bag must be collected and re-checked")
    if immigration:
        reasons.append("immigration/exit control between tickets")
    return risk, ("OK" if h >= p["long_layover_hours"] else "FLAG"), reasons


def _utc(day, hhmm, plus, airport, airports):
    d = datetime.fromisoformat(day) + timedelta(days=plus)
    return to_utc(f"{d:%Y-%m-%d} {hhmm}", airport, airports)


def edges_from_observations(obs, airports, per_series=3):
    """Latest reliable capture day of each series -> up to `per_series` cheapest cards as timed edges."""
    by_series = {}
    for o in obs:
        if not o["reliable"] or o["price_usd"] is None or o["origin"] not in airports or o["destination"] not in airports:
            continue
        by_series.setdefault(o["series_key"], []).append(o)
    edges = []
    for key, rows in by_series.items():
        last = max(r["capture_day"] for r in rows)
        latest = sorted((r for r in rows if r["capture_day"] == last), key=lambda r: r["price_usd"])[:per_series]
        for r in latest:
            edges.append({**r, "from_city": airports[r["origin"]]["city"], "to_city": airports[r["destination"]]["city"],
                          "dep_utc": _utc(r["flight_date"], r["dep_local"], 0, r["origin"], airports),
                          "arr_utc": _utc(r["flight_date"], r["arr_local"], r["plus_days"], r["destination"], airports)})
    return edges


def build_candidates(edges, corridor, cfg, brl_per_usd, as_of, p=DEFAULTS):
    """corridor = {origin_city, dest_city, hubs:[cities], earliest_dep_utc, latest_arr_utc, start_ref, end_ref,
    stay_rules_hours, lodging_usd:{city: usd/night}}. -> list of itinerary_candidate dicts."""
    oc, dc = corridor["origin_city"], corridor["dest_city"]
    e0, e1 = corridor["earliest_dep_utc"], corridor["latest_arr_utc"]
    ok = [e for e in edges if e0 <= e["dep_utc"] and e["arr_utc"] <= e1]
    first = [e for e in ok if e["from_city"] == oc]
    cands = []
    for a in first:
        if a["to_city"] == dc:
            cands.append(_candidate([a], corridor, brl_per_usd, as_of, p))
        elif a["to_city"] in corridor["hubs"]:
            rule = corridor["stay_rules_hours"].get(a["to_city"], corridor["stay_rules_hours"]["default"])
            for b in ok:
                if b["from_city"] != a["to_city"] or b["to_city"] != dc:
                    continue
                gap_h = (b["dep_utc"] - a["arr_utc"]).total_seconds() / 3600
                if gap_h < 0 or gap_h > rule["max"]:
                    continue                          # date-incompatible or longer than the allowed stay
                c = _candidate([a, b], corridor, brl_per_usd, as_of, p)
                if gap_h < rule["min"] and c["connection_verdict"] != "REJECT":
                    c["unresolved_constraints"].append(f"stay {gap_h:.0f}h below preferred minimum {rule['min']}h at {a['to_city']}")
                cands.append(c)
    return cands


def _candidate(legs, corridor, brl_per_usd, as_of, p):
    unresolved, est_parts = [], []
    flight_usd = sum((D(l["price_usd"]) for l in legs), D(0))
    flight_brl = flight_usd * D(brl_per_usd)
    bags_known = all("checked" in (l.get("baggage") or {}) for l in legs)
    bag_brl = None if not bags_known else D(0)
    if not bags_known:
        unresolved.append("checked-bag price unknown on " + ", ".join(f"{l['origin']}>{l['destination']}" for l in legs if "checked" not in (l.get("baggage") or {})))
        est_bag = p["checked_bag_estimate_brl"] * len(legs)
        est_parts.append(("baggage (ESTIMATED)", est_bag))
    # lodging from start_ref to end_ref in whichever city the traveller is (normalizes different dates)
    start, end = corridor["start_ref"], corridor["end_ref"]
    lodging_usd = D(0)
    nights_by_city = {}
    timeline = [(corridor["origin_city"], start)]
    for l in legs:
        timeline.append((l["to_city"], l["arr_utc"]))
    for i, (city, since) in enumerate(timeline):
        until = timeline[i + 1][1] if i + 1 < len(timeline) else end
        since = max(since, start)
        nights = max(0, (until.date() - since.date()).days)
        if nights:
            nights_by_city[city] = nights_by_city.get(city, 0) + nights
            lodging_usd += D(nights) * D(corridor["lodging_usd"].get(city, corridor["lodging_usd"].get("default", 60)))
    lodging_brl = lodging_usd * D(brl_per_usd)
    est_parts.append(("lodging (ESTIMATED, config lodging_usd)", lodging_brl))
    conn_min, verdict, risk, reasons = None, "OK", D("0.05"), ["single flight / protected"]
    if len(legs) == 2:
        conn_min = int((legs[1]["dep_utc"] - legs[0]["arr_utc"]).total_seconds() // 60)
        risk, verdict, reasons = self_transfer_risk(conn_min, checked_bag=True, airport_change=legs[0]["destination"] != legs[1]["origin"],
                                                    immigration=True)
    elif legs[0]["stops"]:
        reasons = [f"{legs[0]['stops']} stop(s) on one card; protection depends on ticket type (UNKNOWN)"]
        risk = D("0.15")
        unresolved.append("ticket type of connecting itinerary not verified (single PNR assumed by Google Flights card)")
    hub = legs[0]["to_city"] if len(legs) == 2 else None
    stay_days = D(conn_min) / D(1440) if conn_min else D(0)
    tourism = D(p["tourism_scores"].get(hub, 0)) * min(D(1), stay_days / D(3)) if hub else D(0)
    duration_h = D(int((legs[-1]["arr_utc"] - legs[0]["dep_utc"]).total_seconds() // 60)) / D(60)
    est_total = add(flight_brl, *[v for _, v in est_parts])
    sid = hashlib.sha1("|".join(l["obs_id"] for l in legs).encode()).hexdigest()[:10]
    stale = [l["capture_day"] for l in legs if l["capture_day"] < as_of]
    return {"itinerary_id": f"IT-{sid}", "segments": [f"{l['origin']}>{l['destination']} {l['flight_date']} {l['dep_local']} ({l['carriers'] or '?'})" for l in legs],
            "travel_dates": " / ".join(l["flight_date"] for l in legs), "hub": hub or "SINGLE_TICKET",
            "dep_utc": legs[0]["dep_utc"].isoformat(), "arr_utc": legs[-1]["arr_utc"].isoformat(),
            "flight_total_usd": q2(flight_usd), "flight_total_brl": q2(flight_brl), "baggage_total_brl": q2(bag_brl),
            "baggage_estimate_brl": q2(dict(est_parts).get("baggage (ESTIMATED)")), "accommodation_total_brl": q2(lodging_brl),
            "nights_by_city": nights_by_city, "transfer_total_brl": None, "fx_cost_brl": None, "taxes": "included in card price (Google Flights)",
            "payment_fees_brl": None, "known_cost_brl": q2(flight_brl), "estimated_total_brl": q2(est_total), "total_cost_brl": None,
            "duration_h": q2(duration_h), "connection_minutes": conn_min, "connection_risk": risk, "connection_verdict": verdict,
            "connection_reasons": reasons, "tourism_value": q2(tourism), "capture_days": sorted({l["capture_day"] for l in legs}),
            "evidence_confidence": "LOW" if stale or not bags_known else "MEDIUM",
            "unresolved_constraints": unresolved + ["airport transfer cost unknown", "payment route not chosen (see 20_PAYMENT_ROUTE_COMPARISON)"]
            + ([f"fare read on {', '.join(sorted(set(stale)))} (not today)"] if stale else []),
            "obs_ids": [l["obs_id"] for l in legs]}


def pareto(cands, p=DEFAULTS):
    """Non-dominated set on (estimated_total min, duration min, risk min, tourism max), excluding REJECTed connections,
    plus archetype labels. No single arbitrary metric decides the ranking; BEST_VALUE uses an explicit, editable weight."""
    pool = [c for c in cands if c["connection_verdict"] != "REJECT"]

    def dom(a, b):
        ka = (a["estimated_total_brl"], a["duration_h"], a["connection_risk"], -a["tourism_value"])
        kb = (b["estimated_total_brl"], b["duration_h"], b["connection_risk"], -b["tourism_value"])
        return all(x <= y for x, y in zip(ka, kb)) and ka != kb
    front = [c for c in pool if not any(dom(o, c) for o in pool if o is not c)]
    labels = {}
    if pool:
        labels["MINIMUM_COST"] = min(pool, key=lambda c: (c["estimated_total_brl"], c["duration_h"]))
        labels["MINIMUM_DURATION"] = min(pool, key=lambda c: (c["duration_h"], c["estimated_total_brl"]))
        labels["LOWEST_CONNECTION_RISK"] = min(pool, key=lambda c: (c["connection_risk"], c["estimated_total_brl"]))
        labels["BEST_STOPOVER_EXPERIENCE"] = max(pool, key=lambda c: (c["tourism_value"], -c["estimated_total_brl"]))
        labels["BEST_VALUE"] = min(pool, key=lambda c: c["estimated_total_brl"] - c["tourism_value"] * p["value_per_tourism_point_brl"])
    for v in labels.values():
        if not any(v is c for c in front):
            front.append(v)                         # an archetype tie-break winner always appears on the frontier table
    for c in front:
        c["archetypes"] = [k for k, v in labels.items() if v is c]
    return front, labels
