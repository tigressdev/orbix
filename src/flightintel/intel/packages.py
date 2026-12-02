"""Flight + hotel packages vs separate purchase. Advertised savings (platform claim) are kept apart from savings verified by
ORBIX, which require the standalone parts to be observed and equivalent (dates, occupancy, baggage, room, hotel)."""
from .money import D, add, div, q2, sub

_EQUIV_KEYS = (("hotel", "hotel_id"), ("hotel", "check_in"), ("hotel", "check_out"), ("hotel", "room_type"), ("hotel", "occupancy"),
               ("flight", "date"), ("flight", "dep"), ("flight", "checked_kg"), ("", "passengers"))


def _get(d, sect, key):
    return (d.get(sect) or {}).get(key) if sect else d.get(key)


def equivalence_gaps(package, flight, hotel):
    """List of reasons the standalone parts are not proven equivalent to the package ([] = equivalent)."""
    gaps = []
    standalone = {"flight": flight or {}, "hotel": hotel or {}, "passengers": (flight or {}).get("passengers")}
    for sect, key in _EQUIV_KEYS:
        a, b = _get(package, sect, key), _get(standalone, sect, key)
        if a is None or b is None:
            gaps.append(f"{sect + '.' if sect else ''}{key} unknown")
        elif str(a) != str(b):
            gaps.append(f"{sect + '.' if sect else ''}{key} differs ({a} vs {b})")
    return gaps


def compare(package, flight=None, hotel=None):
    """package_savings = standalone_flight + standalone_hotel - package_total (only when verified-equivalent)."""
    total = D(package["total"])
    adv_standalone = D(package.get("advertised_standalone")) if package.get("advertised_standalone") is not None else None
    adv = sub(adv_standalone, total)
    if not flight or not hotel:
        gaps = [f"standalone {p} not observed for the same dates/occupancy/baggage" for p, x in (("flight", flight), ("hotel", hotel)) if not x]
    else:
        gaps = equivalence_gaps(package, flight, hotel)
    standalone = add((flight or {}).get("total"), (hotel or {}).get("total")) if flight and hotel else None
    verified = sub(standalone, total) if standalone is not None and not gaps else None
    return {"package_id": package["package_id"], "currency": package["currency"], "package_total": q2(total),
            "advertised_standalone": q2(adv_standalone), "advertised_savings": q2(adv),
            "advertised_savings_pct": q2(None if adv is None else div(adv, adv_standalone) * 100),
            "verified_standalone": q2(standalone), "verified_savings": q2(verified),
            "verified_savings_pct": q2(None if verified is None else div(verified, standalone) * 100),
            "status": "VERIFIED" if verified is not None else "ADVERTISED_ONLY", "gaps": gaps,
            "evidence_stage": package.get("evidence_stage")}


def deterioration(prev_total, new_total):
    d = sub(new_total, prev_total)
    return {"previous": q2(prev_total), "latest": q2(new_total), "delta": q2(d), "delta_pct": q2(div(d, prev_total) * 100),
            "deteriorated": d is not None and d > 0}


def stopover_increment(extra_nights, nightly, flight_corridor_cost, direct_cost, extra_local=None):
    """Turning a connection into a stopover: incremental lodging (+ local costs, None=unknown) vs the airfare difference.
    Extra days are never free: lodging is always counted; local spend stays UNKNOWN unless given."""
    lodging = D(extra_nights) * D(nightly)
    air_saving = sub(direct_cost, flight_corridor_cost)
    return {"extra_lodging": q2(lodging), "local_spend": q2(extra_local), "air_saving": q2(air_saving),
            "net_cost_of_stopover": q2(sub(add(lodging, extra_local), air_saving)) if extra_local is not None else None,
            "net_cost_lodging_only": q2(sub(lodging, air_saving))}
