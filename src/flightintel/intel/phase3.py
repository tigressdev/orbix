"""Phase III: Package Intelligence, Destination Time Yield, migration window, Double Package Optimizer, Pareto.
Inputs: data/packages/tripcom_*.json (real browser observations). Money is Decimal; None = UNKNOWN (never zero).
Estimates are always labelled; nothing here invents a fare."""
import csv
import hashlib
import json
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from .money import D, add, div, q2, sub

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "data" / "packages"

# ---- assumptions (ESTIMATES, not confirmed facts) ----
TRANSFER_H = Decimal("1.0")          # airport <-> city centre, each way
PREDEP_BUFFER_H = Decimal("3.0")     # at airport before an international departure
SLEEP = (23, 7)                      # hours not counted as tourism time
CHINA_VISA_FREE_DAYS = 30            # Brazil, policy reported extended to 31/12/2028 (official text: PENDING verification)
IOF_CARD_BRL = Decimal("0.035")      # observed in the Air China purchase via Trip.com (IOF 111.97 on 3199.22)
REVOLUT_HIST_BRL_PER_USD = Decimal("5.5661")
REVOLUT_USD_BALANCE = Decimal("358.32")   # estimate; must be confirmed by the user
MOSCOW_STAY_H = (96, 168)
MAD_FINAL_DEP = datetime(2027, 3, 25, 22, 30)
MAD_ARRIVAL = datetime(2027, 2, 11, 22, 35)


def load(path=None):
    files = [Path(path)] if path else sorted(DATA.glob("tripcom_*.json"))
    flights, packages, meta = {}, [], {}
    for f in files:
        doc = json.loads(f.read_text(encoding="utf-8"))
        meta = {k: v for k, v in doc.items() if k not in ("flights", "packages")}
        for fl in doc["flights"]:
            flights[fl["id"]] = fl
        for p in doc["packages"]:
            packages.append(dict(p, capture_date=doc["capture_date"], source_file=f.name))
    return flights, packages, meta


def _dt(s):
    return datetime.fromisoformat(s)


def nights(p):
    return (date.fromisoformat(p["check_out"]) - date.fromisoformat(p["check_in"])).days


def fingerprint(p, flight):
    key = "|".join(str(x) for x in (flight.get("airline"), flight.get("dep"), flight.get("arr"), p["hotel"], p["room"], 1,
                                     p["check_in"], p["check_out"], flight.get("checked_kg"), p.get("breakfast"),
                                     p.get("free_cancel"), "en-XX", "BRL"))
    return hashlib.sha256(key.encode()).hexdigest()[:16]


MIN_CHECKED_KG = 20   # HARD_CONSTRAINT (user, 2026-12-01): every leg must carry 20-23kg checked baggage


def baggage_fare(flight, min_kg=MIN_CHECKED_KG):
    """(delta_brl, checked_kg, label) of the cheapest fare that meets the baggage rule; None if not verifiable.
    Unknown kg is never assumed to comply."""
    kg = flight.get("checked_kg")
    if kg is not None and kg >= min_kg:
        return Decimal(0), kg, "as packaged"
    ups = [u for u in flight.get("fare_upgrades", []) if u.get("checked_kg") is not None and u["checked_kg"] >= min_kg]
    if not ups:
        return None
    u = min(ups, key=lambda u: D(u["delta_brl"]))
    return D(u["delta_brl"]), u["checked_kg"], f"upgrade '{u['name']}' +{u['delta_brl']}"


def package_total(p):
    """Known total = package price + amount payable at hotel. None if the at-hotel amount is unknown."""
    return add(p["package"], p.get("at_hotel"))


# ---------------- Destination Time Yield ----------------
def _awake_hours(start, end):
    """Hours in [start, end) outside the sleep window."""
    if end <= start:
        return Decimal(0)
    total, t = Decimal(0), start
    while t < end:
        nxt = min(end, (t + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0))
        if SLEEP[1] <= t.hour < SLEEP[0]:
            total += D((nxt - t).total_seconds()) / 3600
        t = nxt
    return total


def time_yield(arrival, departure, hotel_nights=None, breakfasts=None):
    """arrival/departure: datetimes at the stopover city (confirmed schedule times). Usable hours are an ESTIMATE."""
    if arrival is None or departure is None:
        return None
    gross = D((departure - arrival).total_seconds()) / 3600
    start = arrival + timedelta(hours=float(TRANSFER_H))
    end = departure - timedelta(hours=float(TRANSFER_H + PREDEP_BUFFER_H))
    usable = _awake_hours(start, end)
    late = arrival.hour >= 21 or arrival.hour < 5
    calendar_nights = (departure.date() - arrival.date()).days
    return {"gross_destination_hours": q2(gross), "estimated_airport_transfer_hours": q2(TRANSFER_H * 2),
            "airport_predeparture_buffer": q2(PREDEP_BUFFER_H), "sleep_hours_excluded": q2(_sleep_between(start, end)),
            "usable_daylight_hours": None,  # no verifiable sunrise/sunset source loaded
            "usable_tourism_hours": q2(usable), "hotel_nights": hotel_nights,
            "unused_hotel_nights": None if hotel_nights is None else max(0, hotel_nights - calendar_nights),
            "available_breakfasts": breakfasts, "late_arrival_penalty": late, "early_arrival_penalty": arrival.hour < 9,
            "luggage_storage_required": departure.hour >= 14, "basis": "ESTIMATE (transfer 1h each way, 3h pre-departure, sleep 23-07)"}


def _sleep_between(a, b):
    return max(Decimal(0), D((b - a).total_seconds()) / 3600 - _awake_hours(a, b)) if b > a else Decimal(0)


def incremental_cost_per_hour(cost_a, cost_b, hours_a, hours_b):
    dh = sub(hours_a, hours_b)
    return None if dh is None or dh == 0 else q2(div(sub(cost_a, cost_b), dh))


def destination_time_yield(usable_hours, incremental_stopover_cost):
    c = D(incremental_stopover_cost)
    return None if c is None or c <= 0 else q2(div(usable_hours, c))


# ---------------- Migration (China visa-free) ----------------
def china_stay(entry, exit_, limit=CHINA_VISA_FREE_DAYS):
    """Counting rule assumed: from 00:00 of the day after entry (=> days = exit - entry). Official text PENDING verification."""
    days = (exit_ - entry).days
    margin = limit - days
    status = "VIOLATION" if margin < 0 else ("NO_MARGIN" if margin == 0 else "OK")
    return {"entry": entry.isoformat(), "exit": exit_.isoformat(), "days_counted": days, "limit": limit, "margin_days": margin,
            "status": status, "constraint": "HARD_CONSTRAINT", "rule_source": "PENDING official verification"}


def china_window_class(arrival_date):
    d = arrival_date.day if arrival_date.month == 2 else None
    if d in (14, 15):
        return "PREFERRED_WINDOW"
    if d in (16, 17):
        return "EXCEPTIONAL_ALTERNATIVE"
    return "OUT_OF_WINDOW"


# ---------------- Double Package Optimizer ----------------
def double_packages(flights, packages):
    A = [p for p in packages if p["leg"] == "A"]
    B = [p for p in packages if p["leg"] == "B"]
    out = []
    for a in A:
        fa = flights[a["flight"]]
        for b in B:
            fb = flights[b["flight"]]
            dep_b, arr_b = _dt(fb["dep"]), _dt(fb["arr"])
            # temporal rules: European checkout on/before flight day; Beijing check-in on arrival date (no early check-in assumed)
            if date.fromisoformat(a["check_out"]) != dep_b.date() or date.fromisoformat(b["check_in"]) != arr_b.date():
                continue
            bag_a, bag_b = baggage_fare(fa), baggage_fare(fb)
            if bag_a is None or bag_b is None:          # HARD: baggage rule not verifiably met -> excluded
                continue
            ty = time_yield(_dt(fa["arr"]), dep_b, nights(a), nights(a) if a.get("breakfast") else None)
            cost = add(package_total(a), package_total(b), bag_a[0], bag_b[0])
            sep = add(a.get("separate"), b.get("separate"))
            kg = [bag_a[1], bag_b[1]]
            out.append({
                "corridor": f"MAD-{fa['dest']}-{fb['dest']}", "feeder": f"{fa['airline']} {fa['dep'][11:]}", "eu_hotel": a["hotel"],
                "eu_nights": nights(a), "intercontinental": f"{fb['airline']} {fb['dep'][:10]} {fb['dep'][11:]}", "bj_hotel": b["hotel"],
                "bj_district": b.get("district"), "bj_nights": nights(b), "package_a_brl": package_total(a), "package_b_brl": package_total(b),
                "total_known_brl": cost, "separate_advertised_brl": sep, "advertised_saving_brl": sub(sep, add(a["package"], b["package"])),
                "china_arrival": fb["arr"], "china_window": china_window_class(arr_b.date()),
                "min_checked_kg": None if None in kg else min(kg), "baggage_flag": "23kg_consistent" if set(kg) == {23} else "mixed>=20kg",
                "baggage_fare_a": bag_a[2], "baggage_upgrade_brl": bag_a[0] + bag_b[0],
                "usable_tourism_hours": ty["usable_tourism_hours"], "gross_destination_hours": ty["gross_destination_hours"],
                "late_arrival": ty["late_arrival_penalty"], "stops_total": fa["stops"] + fb["stops"],
                "wellness": bool(b.get("pool") or b.get("spa")) + bool(a.get("pool") or a.get("spa")),
                "bj_rating": b.get("rating"), "eu_rating": a.get("rating"),
                "preferred_airline": fb["airline"] == "Air China" and fb["stops"] == 0,
                "evidence": f"{a['evidence']} + {b['evidence']}", "evidence_stage": "LIST_PRICE (no checkout)"})
    return out


# ---------------- Pareto ----------------
OBJECTIVES = {"MINIMUM_TOTAL_COST": ("total_known_brl", min), "MAXIMUM_TOURISM_TIME": ("usable_tourism_hours", max),
              "BEST_WELLNESS_EXPERIENCE": ("wellness", max), "LOWEST_LOGISTICAL_RISK": ("stops_total", min),
              "BEST_BEIJING_RATING": ("bj_rating", max)}


def pareto(rows):
    def dominates(x, y):
        better = False
        for f, sense in OBJECTIVES.values():
            a, b = x[f], y[f]
            if a is None or b is None:
                return False
            if (a < b if sense is min else a > b):
                better = True
            elif a != b:
                return False
        return better
    front = [r for r in rows if r["total_known_brl"] is not None and not any(dominates(o, r) for o in rows if o is not r)]
    for r in front:
        r["wins"] = ";".join(k for k, (f, sense) in OBJECTIVES.items()
                             if r[f] is not None and r[f] == sense(x[f] for x in rows if x[f] is not None))
    return sorted(front, key=lambda r: r["total_known_brl"])
