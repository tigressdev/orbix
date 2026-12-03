"""Quali-T Explore: catalog (config/explore.json) joined with the defined itinerary (intel.plan) and the booking register.

Relationship to the itinerary is derived, never typed by hand: CONFIRMED / PLANNED / FLEXIBLE_WINDOW / NEARBY_EXCURSION /
SPECIAL_OCCASION / OPPORTUNISTIC / INCOMPATIBLE. Prices keep their original currency, nights and conditions; a nightly
headline is never compared with a stay total. Unknown stays null. Nothing here books or changes the itinerary."""
import json
from pathlib import Path

from ..core import ROOT
from . import plan as plan_mod

CATALOG = ROOT / "config" / "explore.json"
FLEX = "Southern China"
VERIFIED_LEVELS = ("VERIFIED",)


def load(path=CATALOG):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def relation(dest, stops):
    """Relationship of a destination to the defined itinerary."""
    if dest.get("opportunistic"):
        return "OPPORTUNISTIC"
    pc = dest.get("plan_city")
    if not pc:
        return "INCOMPATIBLE"
    stop = next((s for s in stops if s["city"] == pc), None)
    if stop is None:
        return "INCOMPATIBLE"
    if pc == FLEX:
        return "FLEXIBLE_WINDOW"
    if dest["name"].split(" ")[0] != pc and not dest["name"].startswith(pc):
        return "NEARBY_EXCURSION"
    if stop.get("birthday"):
        return "SPECIAL_OCCASION"
    return "CONFIRMED" if stop["inbound"]["status"] in ("PURCHASED", "VERIFIED", "COMPLETED") else "PLANNED"


def observation_view(o, eurusd):
    """Normalise one price observation: per-night and total kept apart; USD only where a stated basis exists."""
    nights = o.get("nights")
    total = o.get("total")
    per_night = o.get("per_night")
    if per_night is None and total is not None and nights:
        per_night = round(total / nights, 2)
    usd = None
    if o.get("currency") == "EUR" and eurusd:
        usd = {"total": None if total is None else round(total * eurusd, 2), "per_night": None if per_night is None else round(per_night * eurusd, 2)}
    elif o.get("currency") == "USD":
        usd = {"total": total, "per_night": per_night}
    return {**o, "per_night": per_night, "usd": usd,
            "price_basis": "STAY_TOTAL" if total is not None else ("NIGHTLY_HEADLINE" if per_night is not None else "UNKNOWN"),
            "verified": o.get("verified", "VERIFIED" if o.get("kind") == "public" and "ORBIX" in o.get("source", "") or "not signed in" in o.get("source", "") else "USER_REPORTED")}


REQ_KEYS = {"night skyline view": "panoramic_view", "panoramic windows": "panoramic_view", "private bathtub or jacuzzi": "bathtub",
            "tub near the window (preferred)": "tub_by_window"}


def requirement_fit(hotel, requirements):
    """Per requirement: VERIFIED / USER_REPORTED / UNKNOWN at ROOM level. Property-level tags never satisfy a room requirement."""
    out = []
    ra = hotel.get("room_amenities") or {}
    for req in requirements:
        key = REQ_KEYS.get(req)
        if key is None:
            continue
        v = str(ra.get(key, "UNKNOWN"))
        level = "VERIFIED" if v.startswith("VERIFIED") else "USER_REPORTED" if "USER_REPORTED" in v else "UNKNOWN"
        out.append({"requirement": req, "level": level})
    return {"criteria": out, "verified": sum(c["level"] == "VERIFIED" for c in out), "reported": sum(c["level"] == "USER_REPORTED" for c in out),
            "unknown": sum(c["level"] == "UNKNOWN" for c in out),
            "summary": "Room-level evidence: " + ", ".join(f"{c['requirement']} {c['level'].lower().replace('_', ' ')}" for c in out) if out else "No room-level requirement mapped"}


def scenario_metrics(sc, window):
    bases = sc["bases"]
    nights = sum(b["nights"] for b in bases)
    return {"hotel_changes": len(bases) - 1, "intercity_transfers": len(bases) + 1, "nights_per_base": {b["city"]: b["nights"] for b in bases},
            "nights_total": nights, "fits_window": nights == window["nights"], "recovery_bases": sum(b["nights"] >= 4 for b in bases),
            "transfer_time": None, "transfer_time_basis": "UNVERIFIED (not researched)", "cost_range": None, "cost_basis": "UNKNOWN (no hotel observations yet)",
            "shanghai_arrival": f"transfer to {window['exit_to']} on {window['to']} (mode and duration unverified)",
            "shenzhen_two_full_days": any(b["city"].startswith("Shenzhen") and b["nights"] >= 3 for b in bases)}


def bundle_view(b, hotels, pax=2):
    known = {}
    unknown = []
    for c in b["components"]:
        if c.get("amount") is None:
            unknown.append(c["label"])
        else:
            known[c["currency"]] = known.get(c["currency"], 0) + c["amount"]
    return {**b, "known_total_by_currency": known, "unknown_components": unknown, "pax": pax,
            "per_traveller_known": {k: round(v / pax, 2) for k, v in known.items()},
            "complete": not unknown}


def build(catalog=None):
    cat = catalog or load()
    pv = plan_mod.view()
    stops = pv["stops"]
    eurusd = (cat.get("fx_reference") or {}).get("EURUSD")
    dests = [{**d, "relation": relation(d, stops)} for d in cat["destinations"]]
    hotels = []
    for h in cat["hotels"]:
        obs = [observation_view(o, eurusd) for o in h.get("observations", [])]
        hotels.append({**h, "observations": obs, "fit": requirement_fit(h, cat.get("birthday", {}).get("requirements", []))})
    by_id = {h["id"]: h for h in hotels}
    sc = cat.get("southern_scenarios")
    scenarios = [{**s, "metrics": scenario_metrics(s, sc["window"])} for s in sc["scenarios"]] if sc else []
    return {"version": cat.get("version"), "fx_reference": cat.get("fx_reference"), "destinations": dests, "experiences": cat["experiences"],
            "hotels": hotels, "watchlist_only": cat.get("watchlist_only", []), "collections": cat["collections"], "birthday": cat.get("birthday"),
            "bundles": [bundle_view(b, by_id) for b in cat.get("bundles", [])],
            "southern": {"window": sc["window"], "note": sc["note"], "scenarios": scenarios} if sc else None,
            "itinerary": [{"city": s["city"], "from": s["from"], "to": s["to"], "nights": s["nights"], "status": s["inbound"]["status"],
                           "birthday": s.get("birthday")} for s in stops],
            "note": cat["_doc"]}
