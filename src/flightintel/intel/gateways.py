"""Asian Gateway Intelligence: BUD one-way on 14/15 Feb 2027 to Chinese and nearby Asian gateways, with the onward journey to Beijing.

Reuses the Quali-T policy engine (quality.eligibility / quality.burden); nothing here relaxes a hard constraint. An itinerary that
needs a separate ticket for the onward leg is REJECTED (UNPROTECTED_SELF_TRANSFER) and listed with the reason, so the user can decide
whether to accept an explicit exception.

Effective acquisition cost (USD) = fare + onward fare + extra checked bag (separate tickets) + extra hotel night + airport transfers.
Only the fare is an observation; hotel, bag and transfer figures are ESTIMATES from config/trip.json and are labelled as such.
A component that is not known (e.g. the checked-bag allowance) is listed in `unknown_components`, never counted as zero, and the cost is
then a lower bound. Quality-adjusted cost = effective cost + burden points x value_usd_per_burden_point.
"""
import json
from datetime import datetime, timedelta
from decimal import Decimal

from ..core import ROOT
from . import quality as Q
from .money import D, q2

DATA = ROOT / "data" / "gateways" / "asian_gateways_2026-12-05.json"      # latest snapshot; earlier ones are kept
TRIP = ROOT / "config" / "trip.json"
TZ = {"BUD": 1, "MUC": 1, "FRA": 1, "WAW": 1, "AMS": 1, "CDG": 1, "IST": 3, "DXB": 4, "PEK": 8, "PKX": 8, "PVG": 8, "SHA": 8, "BJN": 8, "CAN": 8,
      "HKG": 8, "TPE": 8, "UBN": 8, "TFU": 8, "ICN": 9, "NRT": 9, "TAS": 5, "ALA": 5, "BKK": 7}
BEIJING = ("PEK", "PKX", "BJN")
CHINA_ENTRY_TARGET = "2027-02-15"
SOFT_ARRIVAL_POINTS = 2.0          # burden points for landing outside the preferred 07:00-15:00 window (profile soft.preferred_arrival_local)
EARLY_ARRIVAL = "07:00"            # before this a hotel night is added so the room is available


def load(path=DATA):
    return json.loads(path.read_text(encoding="utf-8"))


def _rates(ref, day):
    days = sorted(d for d in ref if d <= day)
    return ref[days[-1]]["per_usd"] if days else None


def to_usd(fare, ref, day):
    """{'usd': Decimal|None, 'native': str}: USD as is, other currencies at the ECB reference rate of the day (nearest earlier cached)."""
    amt, ccy = D(fare["amount"]), fare["currency"]
    if ccy == "USD":
        return amt
    pu = _rates(ref, day)
    if not pu or ccy not in pu:
        return None
    return amt / pu[ccy]


def _utc(local, airport):
    return datetime.fromisoformat(local) - timedelta(hours=TZ[airport])


def estimates(rates):
    trip = json.loads(TRIP.read_text(encoding="utf-8"))
    cities, costs = trip["lodging_usd"]["cities"], trip["costs_brl"]
    brl = rates["BRL"]
    return {"hotel_night_beijing": D(cities["BEIJING"]["budget"]), "hotel_night_budapest": D(cities["BUDAPEST"]["budget"]),
            "transfer_per_arrival": D(costs["airport_transfer_per_arrival"]) / brl, "extra_bag_separate_ticket": D(costs["extra_checked_bag_per_separate_ticket"]) / brl,
            "basis": "config/trip.json estimates (budget tier, BRL converted at the ECB rate); not live prices"}


def itinerary(c, ref, day):
    """Quali-T itinerary dict + the cost parts of a candidate."""
    fare = to_usd(c["fare"], ref, c["fare"]["observed_at"][:10] if c["fare"]["currency"] != "USD" else day)
    parts = {"fare": fare, "onward": None}
    lays = [dict(l) for l in c.get("layovers", c.get("inbound_layovers", []))]
    if c["kind"] == "GATEWAY_ONWARD":
        o, gw = c["onward"], c["gateway"]
        parts["onward"] = to_usd(o["fare"], ref, day)
        dep_utc, arr_utc = _utc(c["dep"], "BUD"), _utc(o["arr"], "BJN" if o["mode"] == "RAIL" else "PEK")
        total = int((arr_utc - dep_utc).total_seconds() // 60)
        wait = int((datetime.fromisoformat(o["dep"]) - datetime.fromisoformat(c["gateway_arr"])).total_seconds() // 60)   # both in gateway local time
        lays.append({"airport": gw, "next_from": "SHA" if o["mode"] == "RAIL" else gw, "minutes": wait, "arr": c["gateway_arr"], "dep": o["dep"]})
        segs = [{"from": "BUD", "to": gw, "dep": c["dep"], "arr": c["gateway_arr"], "carrier": c["carriers"], "flight": ""},
                {"from": gw, "to": "PEK", "dep": o["dep"], "arr": o["arr"], "carrier": o["mode"], "flight": ""}]
        arr = o["arr"]
    else:
        total, arr = c["total_duration_min"], c["arr"]
        segs = [{"from": "BUD", "to": c["gateway"], "dep": c["dep"], "arr": arr, "carrier": c["carriers"], "flight": c["flights"]}]
    it = {"id": c["id"], "price": float(fare) if fare is not None else 0.0, "currency": "USD", "segments": segs, "layovers": lays, "total_duration_min": total,
          "dep": c["dep"], "arr": arr, "ticketing": c["ticketing"], "checked_kg": c.get("checked_kg"), "verified": c.get("verified", False), "source": c["fare"]["source"]}
    return it, parts, total, arr


def modifies(c, arr):
    out = []
    if c["dep_date"] != "2027-02-14":
        out.append("DEPARTURE_MOVED_TO_15_FEB: Budapest stay becomes 3 nights (12-15 Feb)")
    if c["arr_date_in_china"] != CHINA_ENTRY_TARGET:
        out.append(f"CHINA_ENTRY_{c['arr_date_in_china']}: after the 15 Feb entry target; Beijing stay and the 14-15 Feb entry window change")
    if c["gateway"] not in BEIJING + ("PVG",) and c["kind"] == "SINGLE_TICKET":
        out.append("ENTERS_AT_OTHER_GATEWAY: reorders the itinerary (Nanjing anchor 19 Feb)")
    return out


def evaluate(c, ref, day, est, policy):
    it, parts, total, arr = itinerary(c, ref, day)
    status, reasons = Q.eligibility(it, policy)
    b = Q.burden(it, policy)
    arr_t = datetime.fromisoformat(arr).strftime("%H:%M")
    soft = SOFT_ARRIVAL_POINTS if not ("07:00" <= arr_t <= "15:00") else 0.0
    comps, unknown = {"fare_usd": parts["fare"], "onward_fare_usd": parts["onward"]}, []
    if parts["fare"] is None:
        unknown.append("fare conversion")
    sep_flights = 1 if (c["kind"] == "GATEWAY_ONWARD" and c["onward"]["mode"] == "FLIGHT") else 0
    comps["extra_checked_bag_usd"] = est["extra_bag_separate_ticket"] * sep_flights
    if c.get("checked_kg") is None:
        unknown.append("checked-bag allowance of the main ticket")
    hotel = Decimal(0)
    if arr_t < EARLY_ARRIVAL:
        hotel += est["hotel_night_beijing"]
    if c["dep_date"] != "2027-02-14":
        hotel += est["hotel_night_budapest"]
    comps["extra_hotel_usd"] = hotel
    comps["transfers_usd"] = est["transfer_per_arrival"] * (2 if c["kind"] == "GATEWAY_ONWARD" else 1)
    known = sum((v for v in comps.values() if v is not None), Decimal(0))
    other = c.get("other_seller_min_usd")
    outlier = bool(other) and parts["fare"] is not None and parts["fare"] < D(other) * Decimal("0.7")
    if outlier:                                   # one seller 30%+ below every other seller: not a comparable fare, never ranked
        status, reasons = "UNVERIFIED_OUTLIER", ["SINGLE_SELLER_OUTLIER"] + list(reasons)
    pts = b["burden"] + soft
    return {"id": c["id"], "label": c["label"], "gateway": c["gateway"], "kind": c["kind"], "dep_date": c["dep_date"], "carriers": c["carriers"], "flights": c.get("flights"),
            "status": status, "reasons": reasons, "modifies_itinerary": modifies(c, arr), "ticketing": c["ticketing"], "checked_kg": c.get("checked_kg"), "bag_note": c.get("bag_note", ""),
            "fare_native": c["fare"]["amount"] + " " + c["fare"]["currency"], "fare_source": c["fare"]["source"], "seller": c.get("seller"), "other_seller_min_usd": other, "observed_at": c["fare"]["observed_at"],
            "fare_usd": q2(parts["fare"]) if parts["fare"] is not None else None, "onward_usd": q2(parts["onward"]) if parts["onward"] is not None else None,
            "components": {k: (q2(v) if v is not None else None) for k, v in comps.items()}, "effective_usd": q2(known), "unknown_components": unknown,
            "lower_bound": bool(unknown), "estimates_basis": "hotel, extra bag and transfers are config estimates",
            "dep": c["dep"], "arrives": arr, "elapsed_h": round(total / 60, 2), "connections": b["connections"], "burden": b["burden"], "soft_arrival_points": soft,
            "quality_adjusted_usd": q2(known + Decimal(str(pts)) * D(policy["value_usd_per_burden_point"])), "confidence": b["confidence"]}


def build(data=None, ref=None, policy=None):
    from . import audit
    data = data or load()
    ref = ref if ref is not None else audit.reference_fx(days=(), fetch=False)
    if not ref:
        return {"status": "NO_DATA", "note": "no cached reference rates"}
    policy = policy or Q.load_policy()
    day = max(ref)
    rates = _rates(ref, day)
    est = estimates(rates)
    rows = [evaluate(c, ref, day, est, policy) for c in data["candidates"]]
    base = next(r for r in rows if r["id"] == data["reference"]["id"])
    for r in rows:
        r["vs_reference"] = {"effective_usd": q2(r["effective_usd"] - base["effective_usd"]), "elapsed_h": round(r["elapsed_h"] - base["elapsed_h"], 2),
                             "quality_adjusted_usd": q2(r["quality_adjusted_usd"] - base["quality_adjusted_usd"])}
    alts = [r for r in rows if r["id"] != base["id"]]
    ok = sorted((r for r in alts if r["status"] in ("QUALIFIED", "CONDITIONAL")), key=lambda r: (r["quality_adjusted_usd"], r["effective_usd"]))
    rejected = sorted((r for r in alts if r["status"] not in ("QUALIFIED", "CONDITIONAL")), key=lambda r: r["effective_usd"])
    for i, r in enumerate(ok, 1):
        r["rank"] = i
    return {"status": "OK", "day": day, "fx_basis": data["fx_basis"], "estimates": {k: (q2(v) if isinstance(v, Decimal) else v) for k, v in est.items()},
            "reference": base, "ranking": ok[:10], "more_qualified": len(ok) - min(10, len(ok)), "rejected": rejected, "scan": data["scan"], "entry": data["entry"], "reads": data["reads"],
            "value_usd_per_burden_point": policy["value_usd_per_burden_point"],
            "notes": ["Quality-adjusted cost = effective cost + burden points x USD per point (policy value_usd_per_burden_point).",
                      "Fares to cities behind Beijing that route through PEK are cheaper than the Beijing fare itself (e.g. SZX 514 vs PEK 533): leaving the flight at PEK is hidden-city ticketing, which violates carrier rules, so it is not ranked.",
                      "Rejected itineraries are listed with the reason; a self-transfer can only be accepted as an explicit exception in the policy file."]}


def observations(data=None):
    """Fare observations for the append-only log (one per candidate fare and onward fare)."""
    data = data or load()
    base = dict(collection_method="assistant_browser_read", timestamp_precision="approx_30min", verification_status="OBSERVED", checkout_stage="list", final_price=None,
                booking_class=None, source_evidence_type="page_text (asian_gateways_2026-12-04.json)", price_role="SALE")
    rows = []
    for c in data["candidates"]:
        f = c["fare"]
        prov = "Air China HU (airchina.hu)" if f["currency"] == "HUF" else "Google Flights"
        rows.append(dict(base, provider=prov, observed_at=f["observed_at"], product=f"{c['id']} BUD-{c['gateway']} {c['dep_date']} {c['dep'][11:]} {c['label']}",
                         currency=f["currency"], price=f["amount"], fare_family="Economy (lowest shown)", cabin="ECONOMY"))
    return rows
