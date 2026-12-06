"""Flight vs rail alternatives on door-to-door duration, luggage, price and connection risk.

Door-to-door = access + pre-departure buffer + in-vehicle + post-arrival + egress (minutes, from manifest.mode_profiles).
A recommendation is only made on the dimensions that are known; a missing price is reported as missing, never as zero."""
from ..intel.money import D

RISK = {"low": 1, "medium": 2, "high": 3}


def door_to_door(p):
    parts = [p.get(k) for k in ("access_min", "pre_departure_min", "in_vehicle_min", "post_arrival_min", "egress_min")]
    return None if any(x is None for x in parts) else sum(parts)


def compare_group(m, group, prices=None, bag_fee_eur=None):
    """prices: {leg_id: per-person EUR Decimal or None}. bag_fee_eur: estimated checked-bag fee when not included (None = unknown)."""
    prof = ((m.get("mode_profiles") or {}).get(group)) or {}
    prices = prices or {}
    opts = []
    for leg_id, p in prof.items():
        if leg_id.startswith("_"):
            continue
        price = D(prices.get(leg_id)) if prices.get(leg_id) is not None else None
        bag = p.get("checked_bag_included")
        extra_bag = D(0) if bag else (D(bag_fee_eur) if (bag is False and bag_fee_eur is not None) else None)
        total = price + extra_bag if (price is not None and extra_bag is not None) else None
        opts.append({"id": leg_id, "mode": p["mode"], "door_to_door_min": door_to_door(p), "in_vehicle_min": p.get("in_vehicle_min"),
                     "luggage": "included" if bag else ("extra fee" if bag is False else "unknown"), "luggage_rule": p.get("luggage_rule"),
                     "connection_risk": p.get("connection_risk"), "risk_notes": p.get("risk_notes", []),
                     "price_pp_eur": price, "price_with_luggage_pp_eur": total, "estimate_basis": p.get("estimate_basis")})
    missing = sorted({f"{o['id']}:price" for o in opts if o["price_with_luggage_pp_eur"] is None} |
                     {f"{o['id']}:duration" for o in opts if o["door_to_door_min"] is None})
    verdict = {}
    known = [o for o in opts if o["door_to_door_min"] is not None]
    if len(known) >= 2:
        f = min(known, key=lambda o: o["door_to_door_min"])
        verdict["fastest"] = f["id"]
        verdict["time_saved_min"] = sorted(o["door_to_door_min"] for o in known)[1] - f["door_to_door_min"]
    priced = [o for o in opts if o["price_with_luggage_pp_eur"] is not None]
    if len(priced) >= 2:
        verdict["cheapest"] = min(priced, key=lambda o: o["price_with_luggage_pp_eur"])["id"]
    risk = [o for o in opts if o["connection_risk"] in RISK]
    if len(risk) >= 2:
        verdict["lowest_risk"] = min(risk, key=lambda o: RISK[o["connection_risk"]])["id"]
    verdict["recommendation"] = (None if missing else
                                 (verdict.get("cheapest") if verdict.get("cheapest") == verdict.get("lowest_risk") else "user decision"))
    return {"group": group, "options": opts, "verdict": verdict, "missing": missing,
            "note": "durations are estimates until a schedule is observed" if any(o["estimate_basis"] for o in opts) else None}
