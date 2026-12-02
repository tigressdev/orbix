"""Fare intelligence: normalization to a traveller need, fingerprint/equivalence, baggage optimizer, bundles, membership.

A fare is only comparable to another after it is normalized to the SAME need (e.g. one 20 kg checked bag) and the same
currency. Unknown parts stay None: a fare whose baggage price is unknown has an UNKNOWN normalized total, never base+0.
"""
import hashlib
import json

from .money import D, add, div, mul, q2, sub

BAG_LEVELS_KG = (0, 10, 20, 23, 26, 32)
_EXTRA_KINDS = {"booking_fee", "payment_fee", "fx_fee", "carrier_charges", "airport_charges", "taxes"}


# ---------------------------------------------------------------- baggage
def baggage_cost(quote, need_kg, need_pieces=1):
    """Cheapest way, in the quote's currency, to carry `need_pieces` checked bag(s) of at least `need_kg`.
    -> (amount|None, option|None, reason). amount None + reason 'UNKNOWN_PRICE' / 'NO_OPTION' / 'BAGGAGE_UNKNOWN'."""
    if not need_kg:
        return D(0), None, "NOT_NEEDED"
    opts = [o for o in quote.get("baggage_options", []) if o.get("kind") == "checked"]
    if not opts:
        return None, None, "BAGGAGE_UNKNOWN"
    fits = [o for o in opts if o.get("kg") is not None and D(o["kg"]) >= D(need_kg) and int(o.get("pieces", 1)) >= need_pieces]
    if not fits:
        return None, None, "NO_OPTION"
    for o in fits:
        if o.get("included"):
            return D(0), o, "INCLUDED"
    priced = [o for o in fits if o.get("price") is not None]
    if not priced:
        return None, None, "UNKNOWN_PRICE"
    best = min(priced, key=lambda o: D(o["price"]))
    return D(best["price"]), best, "ADD_ON"


def _components_total(quote):
    """Sum of base fare + mandatory charges in the display currency; None when a mandatory part is unknown."""
    comps = quote.get("components", [])
    if not any(c["kind"] == "base_fare" for c in comps):
        return None
    vals = []
    for c in comps:
        if c["kind"] in ("cashback", "seat_selection", "priority_boarding", "membership_cost"):
            continue                                       # cashback is never netted here; optional extras are not mandatory
        if c.get("status") in ("included", "not_applicable"):
            continue
        amt = c.get("amount")
        if c["kind"] in ("membership_discount", "coupon"):
            vals.append(-D(amt) if amt is not None else None)
        else:
            vals.append(amt)
    return add(*vals)


def membership_overhead(quote, ctx):
    """Incremental membership cost attributable to THIS fare: 0 if already a member, fee/expected_trips otherwise, None if unknown."""
    prog = quote.get("membership_required")
    if not prog:
        return D(0)
    m = (ctx or {}).get("memberships", {}).get(prog, {})
    if m.get("is_member"):
        return D(0)
    return div(m.get("fee"), m.get("expected_eligible_bookings") or 1)


def normalize(quote, need_kg=0, ctx=None):
    """-> dict(total, currency, base_total, baggage, membership, reason, flags). total None = not computable (UNKNOWN)."""
    flags = []
    base = _components_total(quote)
    bag, opt, why = baggage_cost(quote, need_kg)
    if bag is None:
        flags.append("BAGGAGE_UNKNOWN" if why in ("BAGGAGE_UNKNOWN", "UNKNOWN_PRICE") else "FARE_NOT_COMPARABLE")
    mem = membership_overhead(quote, ctx)
    if quote.get("membership_required") and mem is None:
        flags.append("FARE_NOT_COMPARABLE")
    unknown_extra = [c["kind"] for c in quote.get("components", []) if c["kind"] in _EXTRA_KINDS and c.get("status") == "unknown"]
    if unknown_extra:
        flags.append("CHECKOUT_UNVERIFIED")
    return {"quote_id": quote.get("quote_id"), "currency": quote.get("display_currency"), "base_total": base,
            "baggage": bag, "baggage_reason": why, "membership": mem, "total": add(base, bag, mem),
            "unknown_components": unknown_extra, "flags": sorted(set(flags)), "need_kg": need_kg}


def compare(quotes, need_kg, to_brl, ctx=None):
    """Rank quotes by normalized BRL total for the need. `to_brl(amount, currency)` -> Decimal|None.
    Quotes with an unknown total are returned (rank None) but never ranked ahead of a known one."""
    rows = []
    for q in quotes:
        n = normalize(q, need_kg, ctx)
        n["total_brl"] = None if n["total"] is None else to_brl(n["total"], n["currency"])
        n["source"] = q.get("source")
        n["evidence_stage"] = q.get("evidence_stage")
        rows.append(n)
    known = sorted((r for r in rows if r["total_brl"] is not None), key=lambda r: r["total_brl"])
    for i, r in enumerate(known, 1):
        r["rank"] = i
    for r in rows:
        r.setdefault("rank", None)
    return known + [r for r in rows if r["total_brl"] is None]


def cheapest_satisfying(quotes, need_kg, to_brl, ctx=None):
    ranked = compare(quotes, need_kg, to_brl, ctx)
    return ranked[0] if ranked and ranked[0]["rank"] == 1 else None


# ---------------------------------------------------------------- fingerprint / equivalence
_IDENTITY = ("segments", "operating_carrier")
_CONDITIONS = ("cabin", "fare_family", "checked_kg", "refundable", "change_rules", "membership_required")


def _seg_key(s):
    return (s.get("origin"), s.get("destination"), s.get("date"), s.get("dep"), s.get("arr"))


def included_checked_kg(quote):
    inc = [D(o["kg"]) for o in quote.get("baggage_options", []) if o.get("kind") == "checked" and o.get("included") and o.get("kg") is not None]
    if inc:
        return max(inc)
    if any(o.get("kind") == "checked" for o in quote.get("baggage_options", [])):
        return D(0)
    return None                                         # nothing known about checked baggage


def product_fields(quote):
    return {"segments": [list(_seg_key(s)) for s in quote.get("segments", [])] or None,
            "operating_carrier": quote.get("operating_carrier"), "cabin": quote.get("cabin"), "fare_family": quote.get("fare_family"),
            "checked_kg": None if included_checked_kg(quote) is None else str(included_checked_kg(quote)),
            "refundable": quote.get("refundable"), "change_rules": quote.get("change_rules"),
            "passengers": quote.get("passengers", 1), "ticket_type": quote.get("ticket_type"),
            "membership_required": quote.get("membership_required")}


def fingerprint(quote, with_currency=False):
    """Canonical product id. Same fingerprint = same product (flight + conditions). Currency is part of the OFFER id only."""
    f = product_fields(quote)
    if with_currency:
        f["currency"] = quote.get("display_currency")
    return hashlib.sha1(json.dumps(f, sort_keys=True, default=str).encode()).hexdigest()[:16]


def equivalence(a, b):
    """-> (level, reasons). Basic is never equivalent to a 20 kg fare."""
    fa, fb = product_fields(a), product_fields(b)
    reasons = []
    for k in _IDENTITY:
        if fa[k] is None or fb[k] is None:
            return "INSUFFICIENT_EVIDENCE", [f"{k} unknown"]
        if fa[k] != fb[k]:
            return "NOT_COMPARABLE", [f"{k} differs"]
    if fa["passengers"] != fb["passengers"]:
        return "NOT_COMPARABLE", ["passengers differ"]
    unknown = False
    for k in _CONDITIONS:
        if fa[k] is None and fb[k] is None and k in ("membership_required",):
            continue
        if fa[k] is None or fb[k] is None:
            if k in ("checked_kg", "refundable", "change_rules", "cabin"):
                unknown = True
                reasons.append(f"{k} unknown")
            continue
        if fa[k] != fb[k]:
            if k == "fare_family":
                reasons.append("fare family name differs")
                continue
            return "PARTIAL_MATCH", reasons + [f"{k} differs ({fa[k]} vs {fb[k]})"]
    if unknown:
        return "PARTIAL_MATCH", reasons
    if reasons or a.get("display_currency") != b.get("display_currency"):
        return "FUNCTIONALLY_EQUIVALENT", reasons + (["currency differs"] if a.get("display_currency") != b.get("display_currency") else [])
    return "EXACT_MATCH", []


# ---------------------------------------------------------------- bundles and memberships
def bundle_savings(bundle_total, needed_components):
    """bundle_savings = equivalent_unbundled_total - bundle_total, counting ONLY services the traveller needs.
    needed_components: list of amounts (None = unknown). Unknown -> None (no fictitious saving)."""
    unbundled = add(*needed_components)
    return {"unbundled_total": unbundled, "bundle_total": D(bundle_total), "savings": sub(unbundled, bundle_total)}


def membership_break_even(fee, saving_per_booking):
    """Bookings needed for the program to pay for itself. None when the fee or the saving is unknown."""
    if fee is None or saving_per_booking is None or D(saving_per_booking) <= 0:
        return None
    return D(fee) / D(saving_per_booking)


def membership_scenarios(regular, member, fee, bookings=(1, 2, 3, 4, 6), pax=1):
    """Rows for artifact 15: effective per-booking cost when the fee is spread over N bookings."""
    out = []
    saving = sub(regular, member)
    for n in bookings:
        eff = add(member, div(fee, n * pax)) if fee is not None else None
        out.append({"bookings": n, "regular": q2(regular), "member_price": q2(member), "fee": q2(fee),
                    "effective_member_cost": q2(eff), "net_saving_per_booking": q2(sub(regular, eff)),
                    "saving_gross_per_booking": q2(saving)})
    return out


def to_brl_factory(brl_per_unit):
    """Convenience: converter from a {currency: BRL per unit} map (None/missing = unknown)."""
    def conv(amount, currency):
        if currency == "BRL":
            return D(amount)
        r = brl_per_unit.get(currency)
        return mul(amount, r) if r is not None else None
    return conv
