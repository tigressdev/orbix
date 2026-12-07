"""Itinerary dependency validation: dates, nights, check-in/check-out continuity, connection times, buffers and the trip's
critical constraints. Pure functions over the manifest dict; nothing is fetched and nothing is assumed.

Severity: error (the plan is internally inconsistent), warning (a gap or open dependency the user must resolve),
unverified (a rule that cannot be checked yet because times are unknown; never reported as passed), info."""
from datetime import datetime, timedelta

from . import manifest as M


def _issue(sev, code, ids, msg):
    return {"severity": sev, "code": code, "ids": list(ids), "message": msg}


def _nights(a, b):
    return (M.d(b) - M.d(a)).days


def _connecting(m, a_id, b_id):
    return [lg for lg in M.legs(m) if list(lg.get("connects") or [])[:2] == [a_id, b_id] and lg["kind"] != "transfer"]


def _overnight(leg):
    return bool((leg.get("scheduled_local") or {}).get("arrive_next_day"))


def _depends(s):
    """A stay whose start is set by a leg (Beijing <- F03, Madrid <- F07): its gap/night coverage is a contingency, not an error."""
    return bool(s.get("arrival_depends_on"))


def check_stays(m):
    out = []
    ss = M.stays(m)
    for s in ss:
        if s.get("arrival") is None:
            out.append(_issue("unverified", "ARRIVAL_UNKNOWN", [s["id"]] + ([s["arrival_depends_on"]] if s.get("arrival_depends_on") else []),
                              f"{s['destination']}: arrival depends on {s.get('arrival_depends_on') or 'an open leg'}; nights not yet known"))
            continue
        n = _nights(s["arrival"], s["departure"])
        if n < 0:
            out.append(_issue("error", "STAY_NEGATIVE", [s["id"]], f"{s['destination']}: departure before arrival"))
        if s.get("nights") is not None and s["nights"] != n:
            out.append(_issue("error", "NIGHTS_MISMATCH", [s["id"]], f"{s['destination']}: nights={s['nights']} but dates give {n}"))
    for a, b in zip(ss, ss[1:]):
        conn = _connecting(m, a["id"], b["id"])
        if not conn:
            out.append(_issue("error", "NO_CONNECTING_LEG", [a["id"], b["id"]], f"no flight or train connects {a['destination']} -> {b['destination']}"))
        for lg in conn:
            dates = M.leg_dates(lg)
            if a["departure"] not in dates:
                out.append(_issue("error", "LEG_DATE_MISMATCH", [lg["id"], a["id"]], f"{lg['id']} does not run on {a['destination']} departure day {a['departure']} (dates {dates})"))
        if b.get("arrival") is None:
            continue
        gap = _nights(a["departure"], b["arrival"])
        if gap < 0:
            out.append(_issue("error", "STAY_OVERLAP", [a["id"], b["id"]], f"{b['destination']} starts before {a['destination']} ends"))
        elif gap >= 1 and _depends(b):
            out.append(_issue("warning", "ARRIVAL_CONTINGENCY", [a["id"], b["id"], b["arrival_depends_on"]],
                              f"{b['destination']} hotel anchor {b['arrival']} is {gap} day(s) after leaving {a['destination']}; "
                              f"the real arrival depends on {b['arrival_depends_on']} (see contingencies)"))
        elif gap == 1 and not any(_overnight(lg) for lg in conn):
            out.append(_issue("error", "UNCOVERED_NIGHT", [a["id"], b["id"]], f"night {a['departure']} between {a['destination']} and {b['destination']} is not covered by an overnight leg"))
        elif gap > 1:
            out.append(_issue("error", "STAY_GAP", [a["id"], b["id"]], f"{gap} days without a stay between {a['destination']} and {b['destination']}"))
    return out


def check_hotels(m):
    """Hotels inside their stay, guests = travelers of the stay, every night covered once; undecided placeholders flagged."""
    out = []
    by_stay = {s["id"]: s for s in M.stays(m)}
    hs = M.hotels(m)
    for h in hs:
        s = by_stay.get(h.get("stay"))
        if not s:
            out.append(_issue("error", "HOTEL_WITHOUT_STAY", [h["id"]], f"{h['id']} is not attached to a stay"))
            continue
        if (s["arrival"] and h["checkin"] < s["arrival"]) or h["checkout"] > s["departure"]:
            out.append(_issue("error", "HOTEL_OUTSIDE_STAY", [h["id"], s["id"]],
                              f"{h['id']} {h['checkin']}..{h['checkout']} outside {s['destination']} {s['arrival']}..{s['departure']}"))
        if h.get("nights") is not None and h["nights"] != _nights(h["checkin"], h["checkout"]):
            out.append(_issue("error", "HOTEL_NIGHTS_MISMATCH", [h["id"]], f"{h['id']}: nights field disagrees with dates"))
        if h.get("guests") is not None and s.get("travelers") and h["guests"] != len(s["travelers"]):
            out.append(_issue("warning", "GUESTS_MISMATCH", [h["id"], s["id"]],
                              f"{h['id']}: {h['guests']} guest(s) but {s['destination']} lists {', '.join(s['travelers'])}"))
        if h.get("booking_status") == "undecided":
            out.append(_issue("warning", "HOTEL_UNDECIDED", [h["id"], s["id"]],
                              f"{s['destination']} {h['checkin']}..{h['checkout']}: lodging not chosen yet"
                              + (f" ({h['accommodation_type']})" if h.get("accommodation_type") else "")))
    for s in M.stays(m):
        if s.get("hosted") or s.get("arrival") is None:
            continue
        nights = {}
        for h in hs:
            if h.get("stay") != s["id"]:
                continue
            for k in range(_nights(h["checkin"], h["checkout"])):
                day = (M.d(h["checkin"]) + timedelta(days=k)).isoformat()
                nights.setdefault(day, []).append(h["id"])
        uncovered = [(M.d(s["arrival"]) + timedelta(days=k)).isoformat() for k in range(_nights(s["arrival"], s["departure"]))
                     if (M.d(s["arrival"]) + timedelta(days=k)).isoformat() not in nights]
        for day, who in sorted(nights.items()):
            if len(who) > 1:
                out.append(_issue("error", "HOTEL_DOUBLE_BOOKED", who, f"night {day} in {s['destination']} booked twice: {', '.join(who)}"))
        if uncovered:
            out.append(_issue("warning", "NIGHTS_WITHOUT_HOTEL", [s["id"]], f"{s['destination']}: no hotel record for night(s) {', '.join(uncovered)}"))
    return out


def _dt(leg, field):
    v = leg.get(field)
    return datetime.fromisoformat(v) if v and len(v) > 10 else None


def check_connections(m):
    """Same-day chains (leg -> required onward transfer) and anchors with real times. Unknown times are UNVERIFIED."""
    out = []
    buf = m.get("buffers") or {}
    legs = {lg["id"]: lg for lg in M.legs(m)}
    for lg in legs.values():
        nxt = legs.get(lg.get("onward_transfer"))
        if nxt is None:
            continue
        arr, dep = _dt(lg, "arrive_local"), _dt(nxt, "depart_local")
        if arr is None or dep is None:
            out.append(_issue("unverified", "CONNECTION_TIME_UNKNOWN", [lg["id"], nxt["id"]],
                              f"{lg['id']} -> {nxt['id']}: times unknown; check before booking"))
        elif (dep - arr) < timedelta(minutes=0):
            out.append(_issue("error", "CONNECTION_IMPOSSIBLE", [lg["id"], nxt["id"]], f"{nxt['id']} leaves before {lg['id']} arrives"))
    anchors = [a for a in m.get("anchors", []) if a.get("arrive_local")]
    for a in anchors:
        for b in anchors:
            arr, dep = _dt(a, "arrive_local"), _dt(b, "depart_local")
            if a is b or not arr or not dep or not (timedelta(0) < dep - arr < timedelta(hours=36)):
                continue
            if (dep - arr) < timedelta(minutes=buf.get("self_transfer_min", 180)):
                out.append(_issue("error", "SHORT_SELF_TRANSFER", [a["id"], b["id"]], f"{a['id']} -> {b['id']}: {(dep - arr)} < self-transfer buffer"))
    for lg in legs.values():
        if lg["kind"] in ("flight", "rail") and not lg.get("anchor") and not lg.get("depart_local") and not lg.get("scheduled_local"):
            out.append(_issue("unverified", "TIMES_UNKNOWN", [lg["id"]], f"{lg['id']}: no scheduled times yet; buffers checked once a schedule is chosen"))
    return out


def check_constraints(m):
    out = []
    cc = m.get("critical_constraints") or {}
    by_city = {s["destination"]: s for s in M.stays(m)}
    for city, n in (cc.get("exact_nights") or {}).items():
        s = by_city.get(city)
        if not s or _nights(s["arrival"], s["departure"]) != n:
            out.append(_issue("error", "EXACT_NIGHTS", [s["id"]] if s else [], f"{city} must be exactly {n} nights"))
    for city, n in (cc.get("provisional_nights") or {}).items():
        s = by_city.get(city)
        if s and _nights(s["arrival"], s["departure"]) != n:
            out.append(_issue("warning", "PROVISIONAL_NIGHTS", [s["id"]], f"{city} provisionally {n} nights"))
        elif s:
            out.append(_issue("info", "PROVISIONAL_ALLOCATION", [s["id"]], f"{city}: {n} nights is provisional"))
    for city, day in (cc.get("event_dates") or {}).items():
        s = by_city.get(city)
        if not s or not (s["arrival"] <= day < s["departure"]):
            out.append(_issue("error", "EVENT_NOT_IN_STAY", [s["id"]] if s else [], f"{city} event {day} falls outside the stay"))
    for city, day in (cc.get("fixed_arrival") or {}).items():
        if by_city.get(city, {}).get("arrival") != day:
            out.append(_issue("error", "FIXED_ARRIVAL", [], f"{city} arrival must be {day}"))
    for city, day in (cc.get("fixed_departure") or {}).items():
        if by_city.get(city, {}).get("departure") != day:
            out.append(_issue("error", "FIXED_DEPARTURE", [], f"{city} departure must be {day}"))
    b = cc.get("birthday")
    if b:
        s = by_city.get(b["city"])
        if not s or not (s["arrival"] <= b["date"] < s["departure"]):
            out.append(_issue("error", "BIRTHDAY_NOT_IN_CITY", [], f"birthday {b['date']} must be in {b['city']}"))
        for lg in M.legs(m):
            if b["date"] in M.leg_dates(lg):
                out.append(_issue("error", "TRAVEL_ON_BIRTHDAY", [lg["id"]], f"{lg['id']} travels on the birthday {b['date']}"))
    hotels = {h["id"]: h for h in M.hotels(m)}
    for hid, (ci, co) in (cc.get("hotel_window") or {}).items():
        h = hotels.get(hid)
        if not h or (h["checkin"], h["checkout"]) != (ci, co):
            out.append(_issue("error", "HOTEL_WINDOW", [hid], f"{hid} must be {ci}..{co}"))
    return out


def check_excluded(m):
    out = []
    for s in M.stays(m):
        if M.is_excluded(m, s["destination"]):
            out.append(_issue("error", "EXCLUDED_STAY", [s["id"]], f"{s['destination']} is excluded"))
    for lg in M.legs(m):
        if M.is_excluded(m, *(lg.get("origin") if isinstance(lg.get("origin"), list) else [lg.get("origin")]),
                         *(lg.get("destination") if isinstance(lg.get("destination"), list) else [lg.get("destination")])):
            out.append(_issue("error", "EXCLUDED_LEG", [lg["id"]], f"{lg['id']} touches an excluded destination"))
    for h in M.hotels(m):
        if M.is_excluded(m, h.get("city")):
            out.append(_issue("error", "EXCLUDED_HOTEL", [h["id"]], f"{h['id']} is in an excluded destination"))
    return out


def _covered(hs):
    out = set()
    for h in hs:
        out |= {(M.d(h["checkin"]) + timedelta(days=k)).isoformat() for k in range(_nights(h["checkin"], h["checkout"]))}
    return out


def _days(a, b):
    return [(M.d(a) + timedelta(days=k)).isoformat() for k in range(max(0, _nights(a, b)))]


def _leg(m, i):
    return next((lg for lg in M.legs(m) if lg["id"] == i), None)


def beijing_scenarios(m):
    """Beijing arrival depends on F03: one scenario per candidate date, with the nights each would leave without a hotel record
    in Beijing (arriving before the Anjia check-in) and in Budapest (leaving after the Budapest checkout)."""
    f03 = _leg(m, "F03")
    by = {s["id"]: s for s in M.stays(m)}
    s01, s02 = by.get("S01"), by.get("S02")
    if not f03 or not s02 or not s01:
        return []
    bj = _covered([h for h in M.hotels(m) if h.get("stay") == "S02"])
    bud = _covered([h for h in M.hotels(m) if h.get("stay") == "S01"])
    out = []
    for day in M.leg_dates(f03):
        arrive = (M.d(day) + timedelta(days=1 if _overnight(f03) else 0)).isoformat()
        nights = _days(arrive, s02["departure"])
        bud_nights = _days(s01["arrival"], day)
        out.append({"flight_date": day, "beijing_arrival": arrive, "nights": len(nights), "budapest_nights": len(bud_nights),
                    "uncovered_nights": [n for n in nights if n not in bj],
                    "budapest_uncovered_nights": [n for n in bud_nights if n not in bud],
                    "booked_nights_unused": sorted(b for b in bj if b not in nights)})
    return out


def contingencies(m):
    """Evaluate the manifest's contingencies (C01..C04) against the current data. Derives, never changes, anything."""
    by = {s["id"]: s for s in M.stays(m)}
    out = []
    sc = beijing_scenarios(m)
    f07 = _leg(m, "F07")
    for c in m.get("contingencies", []):
        r = {"id": c["id"], "condition": c["condition"], "action": c["action"], "state": "open", "derived": []}
        if c["id"] == "C01":
            r["derived"] = [{"flight_date": x["flight_date"], "beijing_arrival": x["beijing_arrival"], "uncovered_nights": x["uncovered_nights"]}
                            for x in sc if x["uncovered_nights"]]
            r["state"] = "triggered_if_" + "_or_".join(x["flight_date"] for x in r["derived"]) if r["derived"] else "not_triggered"
        elif c["id"] == "C02":
            r["derived"] = [{"flight_date": x["flight_date"], "budapest_extension_nights": x["budapest_uncovered_nights"]}
                            for x in sc if x["budapest_uncovered_nights"]]
            r["state"] = "triggered_if_" + "_or_".join(x["flight_date"] for x in r["derived"]) if r["derived"] else "not_triggered"
        elif c["id"] == "C03":
            s02 = by.get("S02") or {}
            inbound = [lg for lg in M.legs(m) if "Dmitriy" in (lg.get("travelers") or []) and (lg.get("connects") or [None, None])[1] == "S02"]
            r["state"] = "resolved" if s02.get("meeting_date_confirmed") and inbound else "open"
            r["derived"] = [{"meeting_date_confirmed": bool(s02.get("meeting_date_confirmed")), "dmitriy_inbound_leg": [x["id"] for x in inbound] or None,
                             "first_stay_with_dmitriy": next((s["id"] for s in M.stays(m) if "Dmitriy" in (s.get("travelers") or [])), None)}]
        elif c["id"] == "C04" and f07:
            s11, s12 = by.get("S11"), by.get("S12")
            mos = _covered([h for h in M.hotels(m) if h.get("stay") == "S11"])
            f08 = _leg(m, "F08")
            for day in M.leg_dates(f07):
                r["derived"].append({"flight_date": day, "moscow_uncovered_nights": [n for n in _days(s11["arrival"], day) if n not in mos] if s11 else None,
                                     "madrid_nights": _days(day, s12["departure"]) if s12 else None})
            r["state"] = "pending_f07" if f07.get("booking_status") != "confirmed" else "triggered"
            if f08 and f08.get("verify_full_ticket_routing"):
                r["f08_ticket_routing"] = "unverified"
        out.append(r)
    return out


def check_ledger(m, led):
    """The manifest states its own ledger snapshot (financial_ledger.snapshot; earlier: current_projection_eur); the engine must reproduce it."""
    out = []
    if ((m.get("financial_ledger") or {}).get("snapshot") or {}).get("confirmed_commitments"):
        from .costs import accommodation_ledger, check_snapshot
        for msg in check_snapshot(m, accommodation_ledger(m, rates={})):      # snapshot rows are BRL/EUR/RUB: planning FX only
            out.append(_issue("error", "LEDGER_SNAPSHOT_MISMATCH", [], msg))
    cp = (m.get("financial_ledger") or {}).get("current_projection_eur")      # schema 2.0 of 2026-12-06 (archived)
    if not cp:
        return out
    pv = led["projected"]
    got = {"Helen": pv["shared_by"].get("Helen"), "Dmitriy": pv["shared_by"].get("Dmitriy"), "equalization_estimate": pv["equalization"]}
    for k, v in got.items():
        if v is not None and abs(float(v) - float(cp[k])) > 0.005:
            out.append(_issue("error", "LEDGER_PROJECTION_MISMATCH", [], f"projected {k}: engine {v} vs manifest {cp[k]}"))
    return out


def validate(m, led=None):
    M.ids(m)                                     # raises on malformed/duplicate ids
    issues = check_stays(m) + check_hotels(m) + check_connections(m) + check_constraints(m) + check_excluded(m)
    if led is None and m.get("financial_ledger"):
        from . import ledger
        from .pricing import load_rates
        led = ledger.balance(m, load_rates())
    if led is not None:
        issues += check_ledger(m, led)
    for sc in beijing_scenarios(m):
        if sc["uncovered_nights"]:
            issues.append(_issue("warning", "BEIJING_DEPENDENCY", ["F03", "S02"],
                                 f"if F03 flies {sc['flight_date']}: Beijing arrival {sc['beijing_arrival']}, night(s) {', '.join(sc['uncovered_nights'])} without hotel (Anjia unchanged)"))
        if sc["budapest_uncovered_nights"]:
            issues.append(_issue("warning", "BUDAPEST_EXTENSION", ["F03", "S01"],
                                 f"if F03 flies {sc['flight_date']}: Budapest needs night(s) {', '.join(sc['budapest_uncovered_nights'])}"))
    counts = {}
    for i in issues:
        counts[i["severity"]] = counts.get(i["severity"], 0) + 1
    return {"ok": counts.get("error", 0) == 0, "counts": counts, "issues": issues}
