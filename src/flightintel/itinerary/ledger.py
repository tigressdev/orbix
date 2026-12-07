"""Hotel payment ownership and the Helen x Dmitriy balance (manifest `financial_ledger`).

Four views, never merged:
  actual_paid            money that has left an account (payment_status == "paid")
  confirmed_commitments  confirmed bookings (deferred payments included: a confirmed booking paid later is still owed)
  projected_shared_costs confirmed + `planned` hotels + shortlisted hotels that carry a price (historical references such as
                         Fenghuang and Guangzhou): the partial projection of the manifest snapshot. A projection, never a debt.
  ownership_target       the agreed split of who books what, including every shortlisted hotel (payer is a proposal; prices are
                         historical references or unknown); `target_share` = view total x split. A target, never a debt.

Only shared costs count (`shared_cost: true`); solo costs and gifts (`exclude_from_equalization`, e.g. Hotel National as a possible
gift from Dmitriy to Helen) are listed apart. Unknown prices are excluded and the view is flagged incomplete (never zero).
balance_formula: equalization = (Helen_shared_total - Dmitriy_shared_total) / 2 -> what the person who carries less would move to reach
the 50/50 target. It is illustrative (`illustrative_not_debt`) in every view; only a complete, verified actual_paid view is a debt.
FX: the manifest planning FX (financial_ledger.snapshot, BRL pivot) through costs.to_planning; cached rates only as a fallback.
Amounts are exact Decimals; rounding (half up, 2 places) happens only in the output."""
from decimal import ROUND_HALF_UP, Decimal

from ..intel.money import D
from . import manifest as M
from .pricing import convert

VIEWS = ("actual_paid", "confirmed_commitments", "projected_shared_costs", "ownership_target")


def r2(x):
    return None if x is None else str(Decimal(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def to_base(amount, ccy, base, m, rates):
    """Ledger conversion: the manifest's planning FX reference first (EUR/BRL 6.1604 on 2026-12-04), then cached rates."""
    if amount is None or ccy is None:
        return None, None
    if ccy == base:
        return D(amount), None
    from .costs import planning_fx, to_planning
    pf = planning_fx(m)
    v = to_planning(amount, ccy, base, fx=pf)
    if v is not None:
        return v, {"pivot": "BRL", "rates": {c: str(pf[c]) for c in (ccy, base) if c != "BRL"}, "kind": "planning_reference",
                   "as_of": ((m.get("financial_ledger") or {}).get("snapshot") or {}).get("as_of")}
    fx = (m.get("financial_ledger") or {}).get("fx_reference") or {}
    if fx.get("base") == base and fx.get("quote") == ccy and fx.get("rate"):
        return D(amount) / D(fx["rate"]), {"rate": fx["rate"], "as_of": fx.get("as_of"), "kind": fx.get("kind"), "provider": fx.get("provider")}
    v = convert(D(amount), ccy, base, rates)
    return v, ({"rate": "cached reference_fx", "kind": "planning_reference"} if v is not None else None)


def _in_view(h, view):
    st, pay = h.get("booking_status"), h.get("payment_status")
    if view == "actual_paid":
        return pay == "paid"
    if view == "confirmed_commitments":
        return st in ("confirmed", "paid")
    if view == "projected_shared_costs":
        return st in ("confirmed", "paid", "planned") or (st == "shortlisted" and h.get("_eur") is not None)
    return st in ("confirmed", "paid", "planned", "shortlisted")       # ownership_target


def balance(m, rates, base=None):
    base = base or m.get("base_currency", "EUR")
    split = {k: D(v) for k, v in ((m.get("monitoring") or {}).get("payment_split") or {"Helen": 0.5, "Dmitriy": 0.5}).items()}
    if sum(split.values()) != 1:
        raise ValueError("payment_split must sum to 1")
    people = list(split)
    rows, solo, gifts = [], [], []
    for h in M.hotels(m):
        amt = h.get("amount", h.get("observed_price", h.get("observed_price_eur")))
        ccy = h.get("currency") or ("EUR" if "observed_price_eur" in h else None)
        eur, fx = to_base(amt, ccy, base, m, rates)
        row = {"id": h["id"], "name": h.get("name"), "city": h["city"], "checkin": h["checkin"], "checkout": h["checkout"],
               "payer": h.get("payer"), "booking_status": h.get("booking_status"), "payment_status": h.get("payment_status"),
               "payment_date": h.get("payment_date"), "price_kind": h.get("price_kind"), "native": {"amount": amt, "currency": ccy},
               base: r2(eur), "fx": fx, "shared_cost": h.get("shared_cost", True),
               "payer_is_proposal": h.get("booking_status") == "shortlisted" and bool((m.get("financial_ledger") or {}).get("payer_assignment_is_proposed_for_shortlists")),
               "_eur": eur}
        if h.get("possible_gift_from") or h.get("exclude_from_equalization"):
            gifts.append(row | {"gift_from": h.get("possible_gift_from"), "gift_to": h.get("gift_recipient"), "optional": h.get("gift_optional")})
        elif h.get("shared_cost") is False:
            solo.append(row)
        rows.append(row)
    gift_ids = {g["id"] for g in gifts}
    shared = [r for r in rows if r["shared_cost"] and r["id"] not in gift_ids]
    out = {"base_currency": base, "split": {k: str(v) for k, v in split.items()}, "formula": "(Helen_shared_total - Dmitriy_shared_total) / 2",
           "planned_is_not_debt": True}
    for view in VIEWS:
        sel = [r for r in shared if _in_view(r, view)]
        by = {p: Decimal(0) for p in people}
        unknown, unassigned, counted = [], [], []
        for r in sel:
            if r["payer"] is not None and r["payer"] not in split:
                raise ValueError(f"{r['id']}: payer {r['payer']!r} not in split_target")
            if r["payer"] is None:
                unassigned.append(r["id"])
            elif r["_eur"] is None:
                unknown.append(r["id"])
            else:
                by[r["payer"]] += r["_eur"]
                counted.append(r["id"])
        total = sum(by.values())
        unverified = [r["id"] for r in shared if view == "actual_paid" and r["booking_status"] in ("confirmed", "paid")
                      and r["payment_status"] in (None, "unknown")]
        bal = {p: by[p] - total * split[p] for p in people}
        creditor = max(bal, key=lambda p: bal[p])
        debtor = min(bal, key=lambda p: bal[p])
        eq = bal[creditor]
        if unverified:                                  # unknown payment status is not zero: no cash settlement can be stated
            eq = None
        out[view] = {"hotels": counted, "shared_by": {p: r2(x) for p, x in by.items()}, "total": r2(total),
                     "difference": r2(abs(by.get("Helen", 0) - by.get("Dmitriy", 0))) if {"Helen", "Dmitriy"} <= set(people) else None,
                     "equalization": r2(eq), "settlement": None if not eq else {"from": debtor, "to": creditor, "amount": r2(eq)},
                     "unknown_amount": unknown, "unassigned_payer": unassigned, "unverified_payment": unverified,
                     "complete": not unknown and not unassigned and not unverified,
                     "target_share": {p: r2(total * split[p]) for p in people},
                     "is_debt": view == "actual_paid" and not unknown and not unassigned and not unverified,
                     "kind": "verified_cash" if view == "actual_paid" else "illustrative_not_debt"}
    out["deferred_payments"] = [{"id": r["id"], "name": r["name"], "payer": r["payer"], "payment_status": r["payment_status"],
                                 "payment_date": r["payment_date"], base: r[base], "native": r["native"]}
                                for r in rows if r["booking_status"] in ("confirmed", "planned") and r["payment_status"] != "paid"]
    out["solo_costs"] = [{k: v for k, v in r.items() if k != "_eur"} for r in solo]
    out["gifts"] = [{k: v for k, v in r.items() if k != "_eur"} for r in gifts]
    out["hotels"] = [{k: v for k, v in r.items() if k != "_eur"} for r in rows]
    # backwards-compatible aliases used by older callers
    out["committed"], out["projected"] = out["confirmed_commitments"], out["projected_shared_costs"]
    return out
