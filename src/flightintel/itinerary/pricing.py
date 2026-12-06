"""Price normalization and price kinds.

Kinds are separate and never promoted into each other:
  observed              a price read on a provider at a known moment (list or checkout stage), NOT a booking
  historical_reference  an observed price that is older than the freshness window, or whose timestamp is unknown
  estimated             a figure from a guide / rule of thumb (never from a provider)
  target                a price the user wants to pay (alert threshold)
  confirmed_booking     the amount of a reservation that exists
  actual_payment        money that has actually left an account

Normalization = per person and for the whole party, taxes flag, baggage vs the 20 kg rule, booking conditions, provider and observation
time, converted to the base currency and every comparison currency with the reference rate of the observation day (latest cached rate
for undated records). A missing rate or component is UNKNOWN (None), never zero; the result is then marked `lower_bound`.
Nothing here ever states that a fare is available now: `live_availability` is always False except for confirmed bookings."""
import json
from datetime import date as Date, datetime, timedelta, timezone
from decimal import Decimal

from ..intel.money import D, q2
from .manifest import ROOT

KINDS = ("observed", "historical_reference", "estimated", "target", "confirmed_booking", "actual_payment")
REF_FX = ROOT / "data" / "intel" / "reference_fx.json"
DAILY_FX = ROOT / "data" / "fx.json"


def load_rates(ref_path=REF_FX, daily_path=DAILY_FX):
    """{day: {ccy: Decimal per USD}} merged from the ECB reference cache (EUR/BRL/CNY/HUF) and the daily file (BRL/RUB)."""
    out = {}
    try:
        for day, r in json.loads(ref_path.read_text(encoding="utf-8")).items():
            out.setdefault(day, {}).update({k: D(v) for k, v in r["per_usd"].items()})
    except FileNotFoundError:
        pass
    try:
        for r in json.loads(daily_path.read_text(encoding="utf-8")):
            out.setdefault(r["day"], {}).setdefault(r["currency"], D(r["per_usd"]))
    except FileNotFoundError:
        pass
    return out


def rate(rates, ccy, day=None):
    """(per_usd, rate_day) for the nearest day <= `day` that has the currency; latest if day is None. (None, None) if unknown."""
    if ccy == "USD":
        return Decimal(1), day
    days = sorted(k for k, v in rates.items() if ccy in v and (day is None or k <= day))
    if not days:
        return None, None
    return rates[days[-1]][ccy], days[-1]


def convert(amount, src, dst, rates, day=None):
    amount = D(amount)
    if amount is None:
        return None
    a, _ = rate(rates, src, day)
    b, _ = rate(rates, dst, day)
    if a is None or b is None:
        return None
    return amount / a * b


def _q(x):
    return q2(x) if x is not None else None


def classify(rec, today=None, fresh_days=7):
    """Effective kind of a price record. An 'observed' price older than fresh_days (or undated) is a historical reference."""
    kind = rec.get("kind", "observed")
    if kind not in KINDS:
        raise ValueError(f"unknown price kind {kind!r}")
    if kind != "observed":
        return kind
    at = rec.get("observed_at")
    if not at:
        return "historical_reference"
    today = today or datetime.now(timezone.utc).date()
    seen = Date.fromisoformat(str(at)[:10])
    return "observed" if (today - seen) <= timedelta(days=fresh_days) else "historical_reference"


def normalize(rec, rates, travelers=2, base="EUR", currencies=("EUR", "USD", "BRL", "RUB", "CNY"), baggage_kg_required=20,
              today=None, fresh_days=7):
    """Normalize one price record.

    rec: {amount, currency, kind, observed_at, provider, pax_basis: 'per_person'|'total'|'per_room', travelers_covered,
          includes_taxes, baggage_kg, item_kind: 'flight'|'rail'|'hotel'|'transfer', nights, conditions: {...}}
    """
    amount = D(rec.get("amount"))
    ccy = rec.get("currency")
    item = rec.get("item_kind", "flight")
    basis = rec.get("pax_basis") or ("per_room" if item == "hotel" else "per_person")
    covered = int(rec.get("travelers_covered") or (1 if basis == "per_person" else travelers))
    unknown = []
    if amount is None:
        unknown.append("amount")
    if rec.get("includes_taxes") is None:
        unknown.append("taxes")
    elif rec.get("includes_taxes") is False:
        unknown.append("taxes_excluded")
    if item == "flight":
        kg = rec.get("baggage_kg")
        if kg is None:
            unknown.append("checked_baggage")
        elif kg < baggage_kg_required:
            unknown.append("checked_baggage_upgrade")
    if basis == "per_person":
        per_person, party = amount, (amount * travelers if amount is not None else None)
    else:                                                   # total / per_room: the price is for the whole party (one room)
        per_person = amount / covered if amount is not None else None
        party = amount
    day = str(rec.get("observed_at") or "")[:10] or None
    kind = classify(rec, today, fresh_days)
    conv = {c: _q(convert(party, ccy, c, rates, day)) for c in currencies}
    _, rate_day = rate(rates, ccy, day)
    base_party = conv.get(base) if base in conv else _q(convert(party, ccy, base, rates, day))
    base_pp = _q(convert(per_person, ccy, base, rates, day))
    if base_party is None and amount is not None:
        unknown.append("fx_rate")
    nights = rec.get("nights")
    return {
        "kind": kind, "declared_kind": rec.get("manifest_kind") or rec.get("kind", "observed"),
        "native": {"amount": q2(amount) if amount is not None else None, "currency": ccy, "basis": basis},
        "per_person": {"native": q2(per_person) if per_person is not None else None, base: base_pp},
        "party_total": conv | {base: base_party},
        "per_night": {base: q2(base_party / nights) if (base_party is not None and nights) else None},
        "travelers": travelers, "observed_at": rec.get("observed_at"), "provider": rec.get("provider"),
        "fx_rate_day": rate_day, "includes_taxes": rec.get("includes_taxes"), "baggage_kg": rec.get("baggage_kg"),
        "conditions": rec.get("conditions") or {},
        "unknown_components": unknown, "completeness": "complete" if not unknown else "lower_bound",
        "live_availability": kind == "confirmed_booking",
    }


def hotel_price_records(h):
    """Price records implied by a manifest hotel entry, each with its own kind (booking, payment, observation)."""
    recs = []
    nights = (Date.fromisoformat(h["checkout"]) - Date.fromisoformat(h["checkin"])).days
    common = {"item_kind": "hotel", "pax_basis": "per_room", "nights": nights, "provider": h.get("provider"), "includes_taxes": None,
              "conditions": {k: h[k] for k in ("prepayment_required", "cancellation_window_minutes", "requires_requote") if k in h}}
    amt = h.get("amount", h.get("observed_price", h.get("observed_price_eur")))
    ccy = h.get("currency") or ("EUR" if "observed_price_eur" in h else None)
    if amt is None:
        return recs
    if h.get("booking_status") == "confirmed":
        recs.append(dict(common, kind="confirmed_booking", amount=amt, currency=ccy))
        if h.get("payment_status") == "paid":
            recs.append(dict(common, kind="actual_payment", amount=h.get("paid_amount", amt), currency=h.get("paid_currency", ccy),
                             observed_at=h.get("paid_at")))
    else:
        declared = h.get("price_kind") or "observed"
        kind = declared if declared in KINDS and declared not in ("confirmed_booking", "actual_payment") else "observed"
        recs.append(dict(common, kind=kind, amount=amt, currency=ccy, observed_at=h.get("observed_at"), manifest_kind=declared))
    return recs


def apply_offer(hotel, offer):
    """Attach a new hotel offer WITHOUT touching a confirmed reservation.

    A confirmed (or paid) hotel keeps its booking amount, currency, dates and status; the offer is appended to `offers` as an
    observed/estimated record. Only a non-confirmed hotel may take the offer as its current observed price."""
    if offer.get("kind") in ("confirmed_booking", "actual_payment"):
        raise ValueError("an offer cannot create a booking or a payment; record those explicitly")
    h = dict(hotel)
    h["offers"] = list(hotel.get("offers") or []) + [dict(offer)]
    if hotel.get("booking_status") in ("confirmed", "paid"):
        return h
    for k in ("amount", "currency", "observed_at", "provider"):
        if k in offer:
            h[k] = offer[k]
    h["price_kind"] = offer.get("kind", "observed")
    return h
