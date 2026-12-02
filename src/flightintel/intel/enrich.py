"""Stage 2 of the scan: selective booking-options enrichment (SerpApi google_flights with booking_token).

Status: IMPLEMENTED_NOT_LIVE_VALIDATED (written from https://serpapi.com/google-flights-booking-options and synthetic fixtures; no key).

Rules
  - Enrich only what can change a decision (`should_enrich`); never every observation.
  - Booking options are a seller list on Google's booking page: evidence stage FARE_SELECTION, never CHECKOUT_CONFIRMED.
  - `baggage_prices` is free text ("1st checked bag: 99", "1st checked bag up to 23 kg free", "No checked bags"). A checked bag counts as
    INCLUDED only when the text says free/included; a weight is known only when the text states it. Anything else stays UNKNOWN.
    "20 kg included" is never inferred from a generic policy.
  - The response currency must match the requested one, otherwise CURRENCY_AMBIGUITY.
"""
import re

from .money import D

NEED_KG_DEFAULT = 20
_PRICE = re.compile(r"(\d[\d.,]*)")


def tokens(itinerary):
    """Discovery result (one best_flights/other_flights item) -> identity + follow-up tokens + itinerary-level baggage hints."""
    segs = itinerary.get("flights") or []
    ext = [e for e in (itinerary.get("extensions") or []) if isinstance(e, str)]
    return {"booking_token": itinerary.get("booking_token"), "departure_token": itinerary.get("departure_token"),
            "flight_numbers": [s.get("flight_number") for s in segs if s.get("flight_number")] or None,
            "travel_class": next((s.get("travel_class") for s in segs if s.get("travel_class")), None),
            "baggage_hints": [e for e in ext if "bag" in e.lower()]}


def parse_baggage(texts, need_kg=NEED_KG_DEFAULT):
    """Baggage policy strings -> {checked: included|fee|not_included|unknown, checked_kg, checked_fee, carry_on, meets_need, source_text}."""
    out = {"checked": "unknown", "checked_kg": None, "checked_fee": None, "carry_on": "unknown", "meets_need": None, "source_text": list(texts or [])}
    for t in texts or []:
        s = t.lower()
        if "carry-on" in s or "carry on" in s:
            out["carry_on"] = "not_included" if re.search(r"\bno\b|not included|fee", s) and "free" not in s else "included" if "free" in s or "included" in s else out["carry_on"]
            continue
        if "checked" not in s:
            continue
        if s.startswith("no checked"):
            out["checked"] = "not_included"
            continue
        kg = re.search(r"(\d+)\s*kg", s)
        if "free" in s or "included" in s:
            out["checked"] = "included"
            out["checked_kg"] = int(kg.group(1)) if kg else None
        else:
            m = re.search(r":\s*([\d.,]+)(?:\s*-\s*([\d.,]+))?", t)
            if m:
                out["checked"] = "fee"
                lo = D(m.group(1).replace(",", ""))
                out["checked_fee"] = lo if not m.group(2) else None          # a range ("99-187") is not one known price
                out["checked_fee_range"] = [str(lo), m.group(2).replace(",", "")] if m.group(2) else None
            if kg:
                out["checked_kg"] = int(kg.group(1))
    if out["checked"] == "included":
        out["meets_need"] = None if out["checked_kg"] is None else out["checked_kg"] >= need_kg
    elif out["checked"] in ("fee", "not_included"):
        out["meets_need"] = False
    return out


def parse_booking_options(resp, expected_currency, need_kg=NEED_KG_DEFAULT):
    """SerpApi booking-options response -> {status, flags, options[]}. status: OK | EMPTY | TOKEN_EXPIRED | PROVIDER_ERROR."""
    if not isinstance(resp, dict):
        return {"status": "PROVIDER_ERROR", "flags": ["PROVIDER_ERROR"], "options": []}
    if resp.get("error"):
        err = str(resp["error"])[:200]
        status = "TOKEN_EXPIRED" if re.search(r"token", err, re.I) and re.search(r"expired|invalid", err, re.I) else "PROVIDER_ERROR"
        return {"status": status, "flags": [status], "options": [], "error": err}
    got_ccy = ((resp.get("search_parameters") or {}).get("currency") or expected_currency).upper()
    flags = [] if got_ccy == expected_currency.upper() else ["CURRENCY_AMBIGUITY"]
    top_bags = resp.get("baggage_prices") or {}
    opts, seen = [], set()
    for b in resp.get("booking_options") or []:
        sep = bool(b.get("separate_tickets"))
        parts = [("together", b.get("together"))] if not sep else [("departing", b.get("departing")), ("returning", b.get("returning"))]
        for part, o in parts:
            if not o:
                continue
            price = o.get("price")
            key = (o.get("book_with"), price, o.get("option_title"), part)
            if key in seen:
                continue                                    # duplicate seller rows
            seen.add(key)
            bag_text = o.get("baggage_prices") or (top_bags.get(part) if isinstance(top_bags, dict) else None) or []
            bags = parse_baggage(bag_text, need_kg)
            o_flags = list(flags) + (["BAGGAGE_UNKNOWN"] if bags["checked"] == "unknown" else []) + ["CHECKOUT_UNVERIFIED"]
            if price is None:
                o_flags.append("PRICE_UNKNOWN")
            opts.append({"part": part, "separate_tickets": sep, "seller": o.get("book_with"), "seller_is_airline": o.get("airline"),
                         "marketed_as": o.get("marketed_as"), "option_title": o.get("option_title"), "extensions": o.get("extensions") or [],
                         "price": None if price is None else D(price), "currency": got_ccy,
                         "local_prices": [{"currency": lp.get("currency"), "price": D(lp["price"])} for lp in o.get("local_prices") or [] if lp.get("price") is not None],
                         "baggage": bags, "booking_url_present": bool((o.get("booking_request") or {}).get("url")),
                         "evidence_stage": "FARE_SELECTION", "evidence_source": "serpapi_booking_options", "quality_flags": o_flags})
    status = "OK" if opts else "EMPTY"
    known = [o for o in opts if o["price"] is not None]
    return {"status": status, "flags": flags + ([] if opts else ["INCOMPLETE_PAGE"]), "options": opts,
            "cheapest": min(known, key=lambda o: o["price"]) if known else None,
            "cheapest_meeting_bag_need": min((o for o in known if o["baggage"]["meets_need"] is True), key=lambda o: o["price"], default=None)}


TRIGGERS = {"NEW_HISTORICAL_LOW", "NEAR_HISTORICAL_LOW", "PROMOTIONAL_WINDOW", "RAPID_DECREASE"}


def should_enrich(series, priority_class, on_frontier=False, target_usd=None, baggage_needed=True, source_conflict=False):
    """-> (bool, reasons). series: one /api/intel/opportunities row. P3 never enriches on its own."""
    why = []
    regimes = set(series.get("regimes") or [])
    mem = series.get("memory") or {}
    if regimes & TRIGGERS:
        why.append("near/at reliable minimum: " + ",".join(sorted(regimes & TRIGGERS)))
    if any(e.get("kind") == "REAPPEARED" for e in mem.get("events") or []):
        why.append("opportunity reappeared")
    latest = (series.get("metrics") or {}).get("latest_price")
    if target_usd is not None and latest is not None and D(latest) <= D(target_usd):
        why.append(f"latest {latest} <= target {target_usd}")
    if on_frontier:
        why.append("itinerary on the Pareto frontier")
    if source_conflict:
        why.append("sources disagree")
    if not why:
        return False, []
    if priority_class == "P3":
        return False, why + ["P3: discovery only, no enrichment budget"]
    if baggage_needed:
        why.append("checked baggage unknown and needed")
    return True, why
