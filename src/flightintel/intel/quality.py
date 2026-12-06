"""ORBIX Quali-T travel quality engine (separate from TEAC).

Layer 1 eligibility -> Layer 2 burden -> Layer 3 quality -> (Layer 4 = TEAC, existing) -> Layer 5 Pareto + labelled picks.
An itinerary is a dict:
  {"id", "price", "currency", "segments": [{"from","to","dep","arr","carrier","flight"}], "ticketing": "single"|"separate"|None,
   "checked_kg": int|None, "source", "verified": bool, "exception_id": optional}
Segment times are LOCAL ISO strings of the respective airport (dep at 'from', arr at 'to'); layovers are measured at the
connecting airport, so both ends are in the same local time. Missing data never yields a favourable result."""
import json
from datetime import datetime, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
POLICY = ROOT / "config" / "profiles" / "qualit_personal.json"

STATUS = ("QUALIFIED", "REJECTED", "CONDITIONAL", "UNKNOWN", "ACCEPTED_EXCEPTION")
# minimal airport -> country map for exclusions; extend as routes appear (unknown airport => country unknown, never assumed safe)
AIRPORT_COUNTRY = {"AMM": "JO", "AQJ": "JO", "ADJ": "JO", "CMN": "MA", "RAK": "MA", "DOH": "QA", "AUH": "AE", "DXB": "AE", "IST": "TR",
                   "SAW": "TR", "BEG": "RS", "PEK": "CN", "PKX": "CN", "PVG": "CN", "SHA": "CN", "CAN": "CN", "SZX": "CN", "WUH": "CN",
                   "URC": "CN", "DLC": "CN", "CSX": "CN", "SWA": "CN", "ULN": "MN", "UBN": "MN", "MUC": "DE", "FRA": "DE", "BRU": "BE",
                   "ZRH": "CH", "WAW": "PL", "VIE": "AT", "MAD": "ES", "BUD": "HU", "SVO": "RU", "VKO": "RU", "DME": "RU", "CIT": "KZ",
                   "AMS": "NL", "CDG": "FR", "HEL": "FI", "ICN": "KR", "KIX": "JP", "NRT": "JP", "HND": "JP", "TPE": "TW", "HKG": "HK", "ALA": "KZ",
                   "TAS": "UZ", "HAN": "VN", "BKK": "TH", "KUL": "MY", "SIN": "SG", "XIY": "CN", "NGB": "CN", "CKG": "CN", "HGH": "CN", "NKG": "CN",
                   "TSN": "CN", "TAO": "CN", "CTU": "CN", "TFU": "CN"}


def load_policy(path=POLICY):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _t(s):
    return datetime.fromisoformat(s)


def _hhmm(s):
    h, m = s.split(":")
    return time(int(h), int(m))


def layovers(it):
    """Explicit it["layovers"] ([{airport, minutes, next_from?, arr?, dep?}]) wins; otherwise derived from segments."""
    if it.get("layovers") is not None:
        return [dict(l, next_from=l.get("next_from", l["airport"])) for l in it["layovers"]]
    segs = it.get("segments") or []
    out = []
    for a, b in zip(segs, segs[1:]):
        out.append({"airport": a["to"], "next_from": b["from"], "arr": a["arr"], "dep": b["dep"],
                    "minutes": int((_t(b["dep"]) - _t(a["arr"])).total_seconds() // 60)})
    return out


def total_minutes(it):
    """Elapsed minutes. Needs tz offsets to be exact across zones; if the itinerary supplies total_duration_min (from the
    source), that value wins, because local dep/arr times of different airports cannot be subtracted."""
    if it.get("total_duration_min") is not None:
        return int(it["total_duration_min"])
    s = it.get("segments") or []
    if not s:
        return None
    if all("+" in x["dep"][10:] or "-" in x["dep"][10:] for x in s):     # offset-aware strings
        return int((_t(s[-1]["arr"]) - _t(s[0]["dep"])).total_seconds() // 60)
    return None


def _overnight(lay, window, min_minutes):
    """True/False when the airport wait (local time) overlaps the night window for >= min_minutes; None if times unknown."""
    if not lay.get("arr") or not lay.get("dep"):
        return None if lay["minutes"] >= min_minutes else False
    start, end = _t(lay["arr"]).replace(tzinfo=None), _t(lay["dep"]).replace(tzinfo=None)
    ws, we = _hhmm(window[0]), _hhmm(window[1])
    overlap = 0
    d = start.date()
    while datetime.combine(d, ws) < end:
        a, b = max(start, datetime.combine(d, ws)), min(end, datetime.combine(d, we))
        if b > a:
            overlap += (b - a).total_seconds() / 60
        d = d.fromordinal(d.toordinal() + 1)
    return overlap >= min_minutes


def eligibility(it, policy=None):
    """-> (status, [reason codes]). Hard constraints only. An accepted exception is reported, never silently relaxed."""
    p = policy or load_policy()
    h = p["hard"]
    reasons, unknown = [], []
    exc = {e["id"]: e for e in p.get("accepted_exceptions", [])}
    dur = total_minutes(it)
    if dur is None:
        unknown.append("DURATION_UNKNOWN")
    elif dur > h["max_total_duration_min"]:
        reasons.append("MAX_DURATION_EXCEEDED")
    lays = layovers(it)
    if len(lays) > h["max_connections_international"]:
        reasons.append("TOO_MANY_CONNECTIONS")
    for lay in lays:
        ap = lay["airport"]
        if ap in h["excluded_transit_airports"]:
            reasons.append("EXCLUDED_TRANSIT_AIRPORT")
        c = AIRPORT_COUNTRY.get(ap)
        if c is None:
            unknown.append(f"TRANSIT_COUNTRY_UNKNOWN:{ap}")
        elif c in h["excluded_transit_countries"]:
            reasons.append("EXCLUDED_TRANSIT_COUNTRY")
        if lay["next_from"] != ap and h["reject_airport_change"]:
            reasons.append("AIRPORT_CHANGE_REQUIRED")
        ov = None if lay["minutes"] is None else _overnight(lay, h["overnight_window_local"], h["overnight_layover_min_minutes"])
        if h["reject_overnight_airport_layover"] and ov:
            reasons.append("OVERNIGHT_AIRPORT_LAYOVER")
        elif ov is None:
            unknown.append(f"OVERNIGHT_LAYOVER_UNKNOWN:{ap}")
        if lay["minutes"] is None:
            unknown.append(f"CONNECTION_TIME_UNKNOWN:{ap}")
            continue
        if lay["minutes"] > h.get("max_connection_minutes", 10 ** 6):
            reasons.append("EXCESSIVE_CONNECTION_TIME")
        elif lay["minutes"] > p["connections"]["max_reasonable_minutes"]:
            unknown.append(f"LONG_CONNECTION:{ap}")
        if lay["minutes"] < p["connections"]["min_protected_minutes"]:
            reasons.append("CONNECTION_TIME_RISK")
    if lays:
        if it.get("ticketing") == "separate" and h["reject_unprotected_self_transfer"]:
            reasons.append("UNPROTECTED_SELF_TRANSFER")
        elif it.get("ticketing") is None:
            unknown.append("TICKETING_UNKNOWN")
    kg = it.get("checked_kg")
    if kg is None:
        unknown.append("BAGGAGE_UNKNOWN")
    elif kg < h["min_checked_kg_international"]:
        reasons.append("INSUFFICIENT_BAGGAGE")
    if not it.get("verified", False):
        unknown.append("UNVERIFIED_FARE")
    reasons = sorted(set(reasons))
    if it.get("exception_id") in exc:
        return "ACCEPTED_EXCEPTION", reasons + [f"EXCEPTION:{it['exception_id']}"]
    hard = [r for r in reasons if r != "CONNECTION_TIME_RISK"]
    if hard:
        return "REJECTED", reasons + unknown
    if "CONNECTION_TIME_RISK" in reasons:
        return "CONDITIONAL", reasons + unknown
    if any(u.startswith(("DURATION_UNKNOWN", "TRANSIT_COUNTRY_UNKNOWN")) for u in unknown):
        return "UNKNOWN", unknown
    if unknown:
        return "CONDITIONAL", unknown
    return "QUALIFIED", []


def burden(it, policy=None):
    """Burden points (higher = worse) + confidence (0..1). Missing fields reduce confidence, never the burden."""
    p = policy or load_policy()
    w = p["burden_weights"]
    dur = total_minutes(it)
    lays = layovers(it)
    missing = 0
    pts = 0.0
    if dur is None:
        missing += 1
    else:
        pts += w["per_elapsed_hour"] * dur / 60
    transit = sum(max(0, l["minutes"] or 0) for l in lays)
    missing += sum(l["minutes"] is None for l in lays)
    pts += w["per_transit_hour"] * transit / 60 + w["per_connection"] * len(lays)
    pts += w["airport_change"] * sum(l["next_from"] != l["airport"] for l in lays)
    if it.get("ticketing") == "separate" and lays:
        pts += w["separate_ticket"] + w["baggage_recheck"]
    elif it.get("ticketing") is None and lays:
        missing += 1
    dep0 = _t(it.get("dep") or it["segments"][0]["dep"]).time()
    if time(0, 0) <= dep0 < time(6, 0):
        pts += w["sleep_disruption_departure_00_06"]
    arr = _t(it.get("arr") or it["segments"][-1]["arr"]).time()
    if arr >= time(23, 0) or arr < time(5, 0):
        pts += w["late_arrival_after_23"]
    if it.get("checked_kg") is None:
        missing += 1
    conf = max(0.0, 1.0 - 0.2 * missing - (0.0 if it.get("verified") else 0.2))
    return {"burden": round(pts, 1), "elapsed_h": None if dur is None else round(dur / 60, 2), "transit_h": round(transit / 60, 2),
            "connections": len(lays), "confidence": round(conf, 2)}


def quality_premium(better, cheaper, policy=None, destination_hours_preserved=0.0):
    """Premium of `better` (e.g. nonstop) over `cheaper` in the same currency. destination_hours_preserved = usable hours at
    origin/destination kept by the better schedule (e.g. a 19:35 departure vs 10:00). None for fields that cannot be computed."""
    p = policy or load_policy()
    prem = better["price"] - cheaper["price"]
    db, dc = total_minutes(better), total_minutes(cheaper)
    transit_saved = None if db is None or dc is None else (dc - db) / 60
    saved_h = None if transit_saved is None else transit_saved + destination_hours_preserved
    per_h = None if not saved_h or saved_h <= 0 else round(prem / saved_h, 2)
    conns = len(layovers(cheaper)) - len(layovers(better))
    wtp = p["willingness_to_pay"]
    worth = None
    if prem <= 0:
        worth = True
    elif per_h is not None:
        worth = per_h <= wtp["usd_per_hour_saved"] or prem <= conns * wtp["usd_per_connection_removed"]
    return {"premium": round(prem, 2), "premium_pct": round(prem / cheaper["price"] * 100, 1),
            "transit_hours_saved": None if transit_saved is None else round(transit_saved, 2), "destination_hours_preserved": destination_hours_preserved,
            "hours_saved": None if saved_h is None else round(saved_h, 2),
            "usd_per_hour_saved": per_h, "connections_removed": conns, "within_default_wtp": worth}


def evaluate(its, policy=None):
    p = policy or load_policy()
    rows = []
    for it in its:
        st, rs = eligibility(it, p)
        b = burden(it, p)
        rows.append({"id": it["id"], "status": st, "reasons": rs, "price": it["price"], "currency": it.get("currency"), **b,
                     "nonstop": len(layovers(it)) == 0, "ticketing": it.get("ticketing"), "source": it.get("source")})
    return rows


def pareto(rows):
    """Non-dominated set over (price min, burden min, confidence max) among QUALIFIED/CONDITIONAL rows passed in."""
    c = [r for r in rows if r["status"] in ("QUALIFIED", "CONDITIONAL")]
    def dom(a, b):
        return (a["price"] <= b["price"] and a["burden"] <= b["burden"] and a["confidence"] >= b["confidence"]
                and (a["price"] < b["price"] or a["burden"] < b["burden"] or a["confidence"] > b["confidence"]))
    return [r for r in c if not any(dom(o, r) for o in c if o is not r)]


def picks(rows):
    """Labelled picks. Uses QUALIFIED rows when any exist, else CONDITIONAL rows (then every pick is marked conditional)."""
    q = [r for r in rows if r["status"] == "QUALIFIED"]
    c = q or [r for r in rows if r["status"] == "CONDITIONAL"]
    if not c:
        return {}
    out = {"cheapest_qualified": min(c, key=lambda r: r["price"]),
           "fastest_qualified": min((r for r in c if r["elapsed_h"] is not None), key=lambda r: r["elapsed_h"], default=None),
           "lowest_burden": min(c, key=lambda r: r["burden"]),
           "best_direct": min((r for r in c if r["nonstop"]), key=lambda r: r["price"], default=None)}
    prot = [r for r in c if r["connections"] and r.get("ticketing") == "single"]
    if prot:
        out["best_protected_connection"] = min(prot, key=lambda r: r["price"])
    front = pareto([r for r in rows if r in c])
    if front:
        rate = (load_policy().get("value_usd_per_burden_point") or 10)
        out["best_value"] = min(front, key=lambda r: r["price"] + rate * r["burden"])   # transparent: price + rate x burden points
    out = {k: v for k, v in out.items() if v}
    if not q:
        out = {k: dict(v, pick_basis="CONDITIONAL_ONLY") for k, v in out.items()}
    return out
