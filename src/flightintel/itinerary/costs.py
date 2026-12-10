"""Travel Cost Intelligence: one normalized expense per economic obligation, and every finance measure derived from it.

Single calculation layer for GET /api/intel/itinerary/finance and the scenario calculator (same function, explicit overrides).
Rules (FINANCE_CONTRACT.md):
  * Decimal arithmetic on unrounded values; amounts leave as 2-decimal strings, unknown = None (never 0).
  * A bundled ticket (GRU-MAD-GRU) is ONE expense linked to its legs; no per-segment price is invented.
  * Mutually exclusive alternatives (F05 flight vs T07 train) never add up: only the selected member enters the baseline.
  * The optional National gift and user cost assumptions never enter the baseline unless a scenario selects them.
  * Consumption (who benefits), payment responsibility (who is assigned to pay), actual cash (payments made) and the settlement
    (hotel equalization, owned by ledger.py) are separate measures. A settlement is internal to the pair: it never adds to spend.
  * Observed fares are not purchases; targets are not market evidence (target totals live in a separate scenario only).
  * Five payment states stay apart on every expense (`payment_states`): observed price, target, confirmed commitment, authorized
    payment (card authorization, e.g. Turkish F03 BRL 2768.63 incl. the inferred 3.5% IOF) and settled payment (null until
    verified). An authorization is never a settlement and never a ticket. A multi-segment ticket is ONE expense; the IOF inside an
    authorization is shown as a component and never added again.
"""
from copy import deepcopy
from datetime import date as Date
from decimal import ROUND_HALF_UP, Decimal

from ..intel.money import D
from . import manifest as M
from .pricing import rate

CURRENCIES = ("EUR", "BRL", "USD", "RUB")
STALE_DAYS = 14
CONFIRMED = {"confirmed", "paid", "purchased", "reported_booked", "confirmed_booking"}
ASSUMPTION_CATEGORIES = ("food", "local_transport", "experiences", "insurance", "visa", "fees", "contingency", "other")
ASSUMPTION_BASES = ("total", "per_person", "per_day", "per_person_day")


def s2(x):
    return None if x is None else str(Decimal(x).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# ----------------------------------------------------------------------------------------------------------------- FX
def fx_snapshot(rates, today, overrides=None):
    """Reporting snapshot: the latest cached per-USD rate of each currency, with its own as-of date and staleness.
    A currency without a cached rate is null (shown as unavailable), never derived from another currency by assumption."""
    snap = {"base": "EUR", "orientation": "per_usd", "what_if": bool(overrides), "currencies": {}}
    for c in CURRENCIES + ("CNY", "HUF"):
        r, day = rate(rates, c)
        stale = None if day is None else (today - Date.fromisoformat(day)).days > STALE_DAYS
        snap["currencies"][c] = {"per_usd": r, "as_of": day if c != "USD" else None, "stale": stale if c != "USD" else False,
                                 "source": "data/intel/reference_fx.json + data/fx.json (cached, no network)"}
    for c, v in (overrides or {}).items():
        if c not in snap["currencies"]:
            raise ValueError(f"unknown currency {c!r}")
        if v is None or D(v) <= 0:
            raise ValueError(f"{c}: what-if rate must be positive")
        snap["currencies"][c] = {"per_usd": D(v), "as_of": "what-if", "stale": False, "source": "scenario assumption"}
    return snap


def per_usd(snap, c):
    x = snap["currencies"].get(c)
    return x["per_usd"] if x else None


def to_eur(amount, ccy, snap):
    if amount is None or ccy is None:
        return None
    if ccy == "EUR":
        return D(amount)
    a, e = per_usd(snap, ccy), per_usd(snap, "EUR")
    return None if a is None or e is None else D(amount) / a * e


def money(eur, snap):
    """{EUR, BRL, USD, RUB} display strings from an unrounded EUR amount; a currency without a rate is null on its own."""
    out = {}
    e = per_usd(snap, "EUR")
    for c in CURRENCIES:
        r = per_usd(snap, c)
        out[c] = None if eur is None or r is None or e is None else s2(D(eur) / e * r)
    return out


# ----------------------------------------------------------------------------------------------------------------- planning FX
LEDGER_CURRENCIES = ("BRL", "EUR", "RUB")


def planning_fx(m):
    """The manifest's planning FX for the Helen x Dmitriy accommodation ledger: {currency: BRL per unit}, BRL as the pivot.
    Source: financial_ledger.snapshot.fx (EUR_BRL ECB 2026-12-04, RUB_BRL 2026-12-07; mixed-date planning estimates, not
    settlement rates), falling back to the older fx_reference (EUR/BRL). A currency without a rate is absent (never assumed)."""
    fl = m.get("financial_ledger") or {}
    out = {"BRL": Decimal(1)}
    for k, x in ((fl.get("snapshot") or {}).get("fx") or {}).items():
        if isinstance(x, dict) and k.endswith("_BRL") and x.get("rate"):
            out[k[:-4]] = D(x["rate"])
    ref = fl.get("fx_reference") or {}
    if ref.get("quote") == "BRL" and ref.get("rate") and ref.get("base") not in out:
        out[ref["base"]] = D(ref["rate"])
    return out


def planning_fx_meta(m):
    fl = m.get("financial_ledger") or {}
    snap = fl.get("snapshot") or {}
    return {"pivot": "BRL", "as_of": snap.get("as_of"), "rates": {k: {kk: x.get(kk) for kk in ("rate", "date", "source")}
                                                                    for k, x in (snap.get("fx") or {}).items() if isinstance(x, dict)},
            "note": (snap.get("fx") or {}).get("cross_rates") or "planning reference, not settlement rates", "fallback": fl.get("fx_reference")}


def to_planning(amount, ccy, target, m=None, fx=None):
    """Exact Decimal conversion through BRL with the manifest planning FX; None when the amount or a rate is unknown."""
    if amount is None or ccy is None:
        return None
    if ccy == target:
        return D(amount)
    fx = fx if fx is not None else planning_fx(m)
    if ccy not in fx or target not in fx:
        return None
    return D(amount) * fx[ccy] / fx[target]


def accommodation_ledger(m, rates=None):
    """Shared accommodation commitments in BRL, EUR and RUB from the original currencies (planning FX, Decimal, rounded only here).

    rows                 every shared, non-gift hotel with a price or a booking (confirmed ones first)
    confirmed_commitments totals, per-person contributions, equal share, room-night and guest-night means, illustrative equalization
    actual_paid_verified  only payment_status == "paid" (vouchers); a person with nothing verified is null, never 0
    views                 the four balance views of ledger.py (paid / confirmed / projected / target) in each ledger currency
    The equalization is a planning figure (`illustrative_not_debt`): no view turns a projection or a target into a debt."""
    from . import ledger as LG
    from .pricing import load_rates
    rates = rates if rates is not None else load_rates()
    fx = planning_fx(m)
    split = {k: D(v) for k, v in ((m.get("monitoring") or {}).get("payment_split") or {"Helen": 0.5, "Dmitriy": 0.5}).items()}
    people = list(split)
    money3 = lambda x: {c: (None if x is None or x.get(c) is None else s2(x[c])) for c in LEDGER_CURRENCIES}  # noqa: E731
    rows, conf = [], []
    for h in M.hotels(m):
        if h.get("possible_gift_from") or h.get("exclude_from_equalization") or h.get("shared_cost") is False:
            continue
        amt, ccy = h.get("amount"), h.get("currency")
        n = h.get("nights") or ((M.d(h["checkout"]) - M.d(h["checkin"])).days if h.get("checkin") and h.get("checkout") else None)
        g = h.get("guests")
        norm = None if amt is None else {c: to_planning(amt, ccy, c, fx=fx) for c in LEDGER_CURRENCIES}
        row = {"id": h["id"], "name": h.get("name"), "city": h.get("city"), "stay": h.get("stay"), "checkin": h.get("checkin"), "checkout": h.get("checkout"),
               "nights": n, "guests": g, "guest_nights": n * g if n and g else None, "payer": h.get("payer"),
               "payer_is_proposal": h.get("booking_status") == "shortlisted", "booking_status": h.get("booking_status"),
               "payment_status": h.get("payment_status") if h.get("booking_status") in ("confirmed", "paid") else None,
               "payment_date": h.get("payment_date"), "original": {"amount": None if amt is None else s2(amt), "currency": ccy, "kind": h.get("price_kind")},
               "normalized": money3(norm),
               "per_room_night": money3(None if norm is None or not n else {c: v / n for c, v in norm.items() if v is not None}),
               "per_person_night": money3(None if norm is None or not (n and g) else {c: v / (n * g) for c, v in norm.items() if v is not None}),
               "_norm": norm}
        rows.append(row)
        if row["booking_status"] in ("confirmed", "paid"):
            conf.append(row)

    def tot(sel, who=None):
        if any(r["_norm"] is None for r in sel):
            return None
        return {c: sum((r["_norm"][c] for r in sel if who is None or r["payer"] == who), Decimal(0)) for c in LEDGER_CURRENCIES}

    total = tot(conf)
    by = {p: tot(conf, p) for p in people}
    nights = sum(r["nights"] or 0 for r in conf)
    gnights = sum(r["guest_nights"] or 0 for r in conf)
    eq = None
    if total and all(by.values()) and len(people) == 2:
        a, b = people
        diff = {c: (by[a][c] - by[b][c]) / 2 for c in LEDGER_CURRENCIES}
        frm, to = (a, b) if diff["BRL"] < 0 else (b, a)
        eq = {"from": frm, "to": to, "amount": money3({c: abs(v) for c, v in diff.items()}), "kind": "illustrative_not_debt"} if diff["BRL"] != 0 else None
    paid = {}
    for p in people:
        sel = [r for r in conf if r["payer"] == p and r["payment_status"] == "paid"]
        paid[p] = money3(tot(sel)) if sel else None
    commitments = {
        "hotels": [r["id"] for r in conf], "nights": nights, "guest_nights": gnights,
        "by_person": {p: money3(by[p]) for p in people}, "total": money3(total),
        "per_person_equal_share": money3(None if total is None else {c: v * split[people[0]] for c, v in total.items()}),
        "per_room_night": money3(None if total is None or not nights else {c: v / nights for c, v in total.items()}),
        "per_person_night": money3(None if total is None or not gnights else {c: v / gnights for c, v in total.items()}),
        "shares_pct": None if total is None or not total["BRL"] else {p: s2(by[p]["BRL"] / total["BRL"] * 100) for p in people},
        "equalization": eq, "complete": total is not None,
        "note": "Commitments, not cash paid. Nightly means use only confirmed stays; guest nights = nights x guests."}
    views = {}
    for c in LEDGER_CURRENCIES:
        b = LG.balance(m, rates, base=c)
        for v in LG.VIEWS:
            x = b[v]
            views.setdefault(v, {"hotels": x["hotels"], "unknown_amount": x["unknown_amount"], "unassigned_payer": x["unassigned_payer"],
                                 "unverified_payment": x.get("unverified_payment", []), "complete": x["complete"], "is_debt": x["is_debt"], "kind": x.get("kind"), "shared_by": {}, "total": {},
                                 "target_share": {}, "settlement": None})
            vv = views[v]
            vv["total"][c] = x["total"]
            for p in people:
                vv["shared_by"].setdefault(p, {})[c] = x["shared_by"][p]
                vv["target_share"].setdefault(p, {})[c] = x["target_share"][p]
            if x["settlement"]:
                vv["settlement"] = vv["settlement"] or {"from": x["settlement"]["from"], "to": x["settlement"]["to"], "amount": {}}
                vv["settlement"]["amount"][c] = x["settlement"]["amount"]
    projection = (((m.get("financial_ledger") or {}).get("snapshot") or {}).get("projection")) or {}
    return {
        "currencies": list(LEDGER_CURRENCIES), "fx": planning_fx_meta(m), "people": people, "split": {k: str(v) for k, v in split.items()},
        "rows": [{k: v for k, v in r.items() if k != "_norm"} for r in rows], "confirmed_commitments": commitments,
        "actual_paid_verified": {"by_person": paid,
                                 "unverified": [r["id"] for r in conf if r["payment_status"] in (None, "unknown")],
                                 "scheduled": [{"id": r["id"], "date": r["payment_date"]} for r in conf if r["payment_status"] == "scheduled"],
                                 "complete": all(r["payment_status"] == "paid" for r in conf),
                                 "note": "Only a voucher-verified payment counts as paid. Unknown is not zero; a scheduled payment is not paid."},
        "views": views,
        "projection": {"missing": projection.get("missing") or [], "not_full_trip_total": True,
                       "payer_targets": projection.get("payer_targets") or {}},
        "excluded": [{"id": h["id"], "name": h.get("name"), "why": "gift" if (h.get("possible_gift_from") or h.get("exclude_from_equalization")) else "solo"}
                     for h in M.hotels(m) if h.get("possible_gift_from") or h.get("exclude_from_equalization") or h.get("shared_cost") is False],
    }


def check_snapshot(m, led, tol="0.02"):
    """Differences between the engine and the manifest's own ledger snapshot (financial_ledger.snapshot). Empty = reproduced."""
    snap = ((m.get("financial_ledger") or {}).get("snapshot") or {}).get("confirmed_commitments")
    if not snap:
        return []
    c = led["confirmed_commitments"]
    out = []
    got = {"total": c["total"], "per_person_equal_share": c["per_person_equal_share"], "per_room_night": c["per_room_night"],
           "per_person_night": c["per_person_night"], **{p: c["by_person"][p] for p in led["people"]},
           "equalization": (c["equalization"] or {}).get("amount")}
    want = {k: snap.get(k) for k in ("total", "per_person_equal_share", "per_room_night", "per_person_night")} | {p: snap.get(p) for p in led["people"]}
    want["equalization"] = (snap.get("equalization") or {}).get("amount")
    for k, w in want.items():
        for cur, wv in (w or {}).items():
            gv = (got.get(k) or {}).get(cur)
            if gv is None or abs(D(gv) - D(wv)) > D(tol):
                out.append(f"{k} {cur}: engine {gv} vs snapshot {wv}")
    for k in ("nights", "guest_nights"):
        if snap.get(k) is not None and snap[k] != c[k]:
            out.append(f"{k}: engine {c[k]} vs snapshot {snap[k]}")
    se = snap.get("equalization") or {}
    if se and c["equalization"] and (se.get("from"), se.get("to")) != (c["equalization"]["from"], c["equalization"]["to"]):
        out.append(f"equalization direction: engine {c['equalization']['from']}->{c['equalization']['to']} vs snapshot {se.get('from')}->{se.get('to')}")
    return out


# ----------------------------------------------------------------------------------------------------------------- rows
def expense(expense_id, category, *, native=None, currency=None, kind="unknown", tier=None, beneficiaries=(), payer=None, payer_is_proposal=False,
            stay_id=None, leg_ids=(), date_from=None, date_to=None, basis="party_total", quantity=None, payments=(), optional=False,
            equalizable=False, shared=False, alternative_group=None, selected=True, gift=None, evidence=None, source_ref=None, notes=(), extra=None):
    """One economic obligation. `tier` = confirmed | projected | target | unknown (derived when omitted)."""
    if tier is None:
        tier = "unknown" if native is None else "confirmed" if kind in ("confirmed_booking", "actual_payment") else "projected"
    ben = list(beneficiaries)
    return {"expense_id": expense_id, "source_ref": source_ref, "category": category, "stay_id": stay_id, "leg_ids": list(leg_ids),
            "date_from": date_from, "date_to": date_to, "beneficiaries": ben, "allocation": {b: Decimal(1) / len(ben) for b in ben} if ben else {},
            "payer": payer, "payer_is_proposal": payer_is_proposal, "basis": basis, "quantity": quantity,
            "native": {"amount": None if native is None else D(native), "currency": currency}, "kind": kind, "tier": tier,
            "payments": [dict(p, amount=D(p["amount"])) for p in payments], "optional": optional, "equalizable": equalizable, "shared": shared,
            "alternative_group": alternative_group, "selected": selected, "gift": gift, "evidence": evidence or {}, "notes": list(notes), **(extra or {})}


def _hotel_rows(v, m):
    stays = {s["id"]: s for s in v["stays"]}
    raw = {h["id"]: h for h in M.hotels(m)}
    rows, seen = [], {}
    for h in v["hotels"]:
        r = raw.get(h["id"], {})
        amt, ccy, declared = r.get("amount"), r.get("currency"), r.get("price_kind")
        kind = {"confirmed_booking": "confirmed_booking", "planned": "planned", "historical_reference": "historical_reference"}.get(declared, declared or "unknown")
        stay = stays.get(h.get("stay")) or {}
        travelers = stay.get("travelers") or v.get("traveler_names") or []
        guests = h.get("guests")
        if guests is not None and guests == len(travelers):
            ben = list(travelers)
        elif guests == 1:
            ben = [h["payer"]] if h.get("payer") else travelers[:1]
        else:
            ben = list(travelers)
        gift = {"from": h.get("possible_gift_from"), "to": h.get("gift_recipient")} if h.get("possible_gift_from") else None
        confirmed = h.get("booking_status") in ("confirmed", "paid")
        tier = "unknown" if amt is None else "confirmed" if confirmed else "projected"
        pays = [{"payer": h["payer"], "amount": amt, "currency": ccy, "date": h.get("payment_date"), "kind": "payment", "source": "manifest payment_status=paid"}] \
            if h.get("payment_status") == "paid" and amt is not None else []
        notes = []
        if r.get("old_reference"):
            notes.append(f"old reference {r['old_reference'].get('amount')} {r['old_reference'].get('currency')} for {r['old_reference'].get('nights')} nights not used (different nights)")
        if h.get("requires_requote"):
            notes.append("requires re-quote for the manifest nights")
        key = (h.get("stay"), h.get("checkin"))
        if key in seen and not gift:
            notes.append(f"overlaps {seen[key]} on the same stay and dates: ambiguity, check")
        seen[key] = h["id"]
        rows.append(expense(
            f"EXP_{h['id']}", "lodging", native=amt, currency=ccy, kind=kind, tier=tier, beneficiaries=([gift["to"]] if gift else ben), payer=h.get("payer"),
            payer_is_proposal=h.get("booking_status") == "shortlisted", stay_id=h.get("stay"), date_from=h.get("checkin"), date_to=h.get("checkout"),
            basis="stay_total", quantity={"nights": (M.d(h["checkout"]) - M.d(h["checkin"])).days if h.get("checkin") and h.get("checkout") else None, "guests": guests},
            payments=pays, optional=bool(gift) or h.get("booking_status") == "wishlist", equalizable=bool(h.get("shared_cost", True)) and not gift and not h.get("exclude_from_equalization"),
            shared=bool(h.get("shared_cost", True)) and not gift, gift=gift, source_ref=f"manifest hotels[{h['id']}]",
            evidence={"kind": declared, "booking_status": h.get("booking_status"), "payment_status": h.get("payment_status"), "payment_date": h.get("payment_date")},
            notes=notes, extra={"hotel_id": h["id"], "name": h.get("name"), "city": h.get("city"), "booking_status": h.get("booking_status")}))
    return rows


def _anchor_rows(v, fixed, evidence_map):
    """Purchased anchors, reconciled to config/trip.json `fixed` only through explicit overlay mappings (finance.evidence)."""
    rows = []
    legs = {lg["id"]: lg for lg in v["legs"]}
    for ev in evidence_map:
        src = ev["source"]
        amt = ccy = None
        pays = []
        if src == "fixed.purchased_ticket":
            t = fixed.get("purchased_ticket") or {}
            amt, ccy = t.get("total_brl"), "BRL" if t.get("total_brl") is not None else None
            if amt is not None:
                pays = [{"payer": ev["payer"], "amount": amt, "currency": ccy, "date": ev.get("paid_on"), "kind": "payment",
                         "source": "ticket total at issue (card charge not recorded separately)"}]
        elif src.startswith("manifest.booked_flights:"):
            leg = legs.get(ev["legs"][0]) or {}
            pay = leg.get("payment") or {}
            co, au = pay.get("checkout_total") or {}, pay.get("card_authorization") or {}
            amt, ccy = (au.get("amount"), au.get("currency")) if au.get("amount") is not None else (co.get("amount"), co.get("currency"))
            ls = [legs[i] for i in ev["legs"] if i in legs]
            travelers = sorted({t for lg in ls for t in (lg.get("travelers") or [])})
            settled = pay.get("settlement")
            rows.append(expense(
                ev["expense_id"], "flight", native=amt, currency=ccy, kind="authorized_payment" if au.get("amount") is not None else "confirmed_booking",
                tier="confirmed" if amt is not None else "unknown", beneficiaries=travelers, payer=ev["payer"], leg_ids=ev["legs"],
                date_from=leg.get("date"), date_to=str(leg.get("arrive_local") or leg.get("date") or "")[:10] or None, basis="ticket",
                quantity={"tickets": len(travelers), "segments": len(leg.get("segments") or [])},
                payments=[dict(settled, kind="payment", payer=ev["payer"], source="verified settlement")] if isinstance(settled, dict) and settled.get("amount") is not None else [],
                shared=False, source_ref=f"manifest booked_flights[{ev['legs'][0]}].payment",
                evidence={"kind": "authorized_payment", "baggage": ev.get("baggage"), "payment_status": pay.get("status"),
                          "ticketing_status": (leg.get("ticketing") or {}).get("status"), "settlement_status": pay.get("settlement_status"),
                          "provider": leg.get("provider"), "carrier": leg.get("carrier")},
                notes=["one solo obligation for both segments (BUD-IST + IST-PEK); no per-segment price is invented",
                       "amount = card authorization; it already contains the inferred IOF, which is never added again",
                       "payment approved is not ticket issuance; settlement unverified"],
                extra={"segment_prices": {f"{ev['legs'][0]}.{s['seq']}": None for s in leg.get("segments") or []},
                       "authorizations": [{"payer": ev["payer"], "amount": D(au["amount"]), "currency": au.get("currency"), "status": "authorized",
                                           "settled": settled is not None}] if au.get("amount") is not None else [],
                       "components": {"checkout_total": co.get("amount"), "inferred_iof": (pay.get("authorization_difference") or {}).get("amount"), "currency": ccy},
                       "states_override": {"confirmed_commitment": co or None, "authorized_payment": au or None, "settled_payment": settled}}))
            continue
        elif src.startswith("fixed.purchased_segments:"):
            fl = src.split(":", 1)[1]
            seg = next((s for s in fixed.get("purchased_segments", []) if s.get("flight") == fl), {})
            amt, ccy = seg.get("checkout_amount"), seg.get("currency")
            if amt is not None:
                pays = [{"payer": ev["payer"], "amount": amt, "currency": ccy, "date": (seg.get("purchased_at") or "")[:10] or None, "kind": "payment",
                         "source": "checkout amount"}]
        ls = [legs[i] for i in ev["legs"] if i in legs]
        travelers = sorted({t for lg in ls for t in (lg.get("travelers") or [])})
        rows.append(expense(
            ev["expense_id"], "flight", native=amt, currency=ccy, kind="confirmed_booking" if amt is not None else "unknown",
            beneficiaries=travelers, payer=ev["payer"], leg_ids=ev["legs"], date_from=min((lg.get("date") for lg in ls), default=None),
            date_to=max((lg.get("date") for lg in ls), default=None), basis="bundle" if len(ev["legs"]) > 1 else "ticket",
            quantity={"tickets": len(travelers)}, payments=pays, shared=False, source_ref=f"config/trip.json#{src}",
            evidence={"kind": "confirmed_booking", "baggage": ev.get("baggage")},
            notes=["bundle price shown once; not split into segments (no evidence for an allocation)"] if len(ev["legs"]) > 1 else [],
            extra={"segment_prices": {i: None for i in ev["legs"]} if len(ev["legs"]) > 1 else None}))
    covered = {i for ev in evidence_map for i in ev["legs"]}
    for lg in v["legs"]:
        if lg["kind"] == "flight" and not lg.get("tracked") and lg["id"] not in covered:
            rows.append(expense(f"EXP_{lg['id']}", "flight", beneficiaries=lg.get("travelers") or [], leg_ids=[lg["id"]], date_from=lg.get("date"),
                                source_ref=f"leg {lg['id']}", notes=["purchased anchor without price evidence"]))
    return rows


def _tracked_rows(v):
    rows = []
    groups = {}
    for lg in v["legs"]:
        if lg.get("alternative_group"):
            groups.setdefault(lg["alternative_group"], []).append(lg)
    for lg in v["legs"]:
        if lg["kind"] == "flight" and not lg.get("tracked"):
            continue
        ppl = lg.get("travelers") or []
        p = lg.get("prices") or {}
        n = p.get("latest") or p.get("reference")
        amt = ccy = None
        kind = "unknown"
        if n and n["native"]["amount"] is not None and n["native"].get("basis") == "per_person" and ppl:
            amt, ccy, kind = D(n["native"]["amount"]) * len(ppl), n["native"]["currency"], n["kind"]
        g = lg.get("alternative_group")
        members = groups.get(g, [])
        mains = [x for x in members if not x.get("comparison_only")]
        selected = not g or (len(mains) == 1 and mains[0]["id"] == lg["id"])
        cat = {"flight": "flight", "rail": "rail"}.get(lg["kind"], "transfer")
        ref = lg.get("reference") or (lg.get("booking_window") or {}).get("reference")
        tgt = p.get("target")
        rows.append(expense(
            f"EXP_{lg['id']}", cat, native=amt, currency=ccy, kind=kind, beneficiaries=ppl, payer=lg.get("payer"), payer_is_proposal=bool(lg.get("payer")),
            leg_ids=[lg["id"]], date_from=lg.get("date") or (lg.get("date_range") or {}).get("start"), date_to=lg.get("date") or (lg.get("date_range") or {}).get("end"),
            basis="per_person_x_travelers" if amt is not None else "unknown", quantity={"tickets": len(ppl)}, shared=len(ppl) > 1,
            alternative_group=g, selected=selected, source_ref=f"leg {lg['id']}",
            evidence={"kind": kind, "observed_at": (n or {}).get("observed_at"), "provider": (n or {}).get("provider"), "per_person": (n or {}).get("native", {}).get("amount"),
                      "completeness": (n or {}).get("completeness"), "unknown_components": (n or {}).get("unknown_components"),
                      "reference_range": ref if isinstance(ref, dict) and ref.get("price_range") else None,
                      "target_per_person": tgt["native"]["amount"] if tgt else None, "target_currency": tgt["native"]["currency"] if tgt else None,
                      "booking_status": lg.get("booking_status"), "comparison_only": bool(lg.get("comparison_only"))},
            notes=(["payer from the previous plan (proposal)"] if lg.get("payer") else []) + (["reference range has no price basis: not used as a cost"] if ref and amt is None and isinstance(ref, dict) and ref.get("price_range") else []),
            extra={"mode": lg["kind"], "route": [lg.get("origin"), lg.get("destination")], "estimated_minutes": lg.get("estimated_minutes")}))
    return rows


def _assumption_rows(assumptions, people):
    rows = []
    for a in assumptions or []:
        ben = a.get("travelers") or list(people)
        rows.append(expense(a["id"], a["category"], native=a.get("amount"), currency=a.get("currency"), kind="estimated", tier="projected" if a.get("amount") is not None else "unknown",
                            beneficiaries=ben, payer=a.get("payer"), date_from=a.get("date"), date_to=a.get("date_to"), basis=a.get("basis", "total"),
                            quantity={"days": a.get("days")}, optional=True, shared=len(ben) > 1, source_ref=f"user assumption ({a.get('owner') or 'unknown'})",
                            evidence={"kind": "user_assumption", "note": a.get("note"), "updated_at": a.get("updated_at")},
                            extra={"label": a.get("label")}))
    for r in rows:
        b = r["basis"]
        amt = r["native"]["amount"]
        if amt is not None and b != "total":
            mult = Decimal(len(r["beneficiaries"])) if "person" in b else Decimal(1)
            if "day" in b:
                days = (r["quantity"] or {}).get("days")
                mult = None if days is None else mult * D(days)
            r["native"]["amount"] = None if mult is None else amt * mult
            if mult is None:
                r["tier"] = "unknown"
                r["notes"].append("per-day basis without a number of days")
    return rows


def validate_assumptions(items, people):
    """Server-side validation of persisted cost assumptions. Raises ValueError with the first problem."""
    if not isinstance(items, list) or len(items) > 200:
        raise ValueError("assumptions must be a list of at most 200 items")
    out, ids = [], set()
    for a in items:
        if not isinstance(a, dict):
            raise ValueError("each assumption must be an object")
        aid = str(a.get("id") or "")
        if not aid.startswith("ASM_") or len(aid) > 40 or aid in ids:
            raise ValueError(f"bad or duplicate id {aid!r} (use ASM_…)")
        ids.add(aid)
        if a.get("category") not in ASSUMPTION_CATEGORIES:
            raise ValueError(f"{aid}: category must be one of {ASSUMPTION_CATEGORIES}")
        if a.get("basis", "total") not in ASSUMPTION_BASES:
            raise ValueError(f"{aid}: basis must be one of {ASSUMPTION_BASES}")
        amt = a.get("amount")
        if amt is not None and (D(amt) is None or D(amt) < 0):
            raise ValueError(f"{aid}: amount must be a non-negative number or null")
        if amt is not None and a.get("currency") not in CURRENCIES + ("CNY", "HUF"):
            raise ValueError(f"{aid}: unknown currency {a.get('currency')!r}")
        for t in (a.get("travelers") or []) + ([a["payer"]] if a.get("payer") else []):
            if t not in people:
                raise ValueError(f"{aid}: unknown traveler {t!r}")
        out.append({k: a.get(k) for k in ("id", "category", "label", "amount", "currency", "basis", "days", "travelers", "payer", "date", "date_to", "note")
                    if a.get(k) is not None} | {"label": str(a.get("label") or a["category"])[:80]})
    return out


# ----------------------------------------------------------------------------------------------------------------- scenario
def apply_overrides(rows, ov):
    """What-if layer: never touches the source rows. price {expense_id: {amount, currency}}, alternatives {group: leg_id},
    include_optional [expense_id] or true, include_gift bool. Returns a new list."""
    if not ov:
        return rows
    rows = deepcopy(rows)
    by = {r["expense_id"]: r for r in rows}
    for eid, p in (ov.get("prices") or {}).items():
        if eid not in by:
            raise ValueError(f"unknown expense {eid!r}")
        if p.get("amount") is not None and D(p["amount"]) < 0:
            raise ValueError(f"{eid}: amount must be non-negative")
        r = by[eid]
        if r["tier"] == "confirmed":
            raise ValueError(f"{eid}: confirmed bookings and payments cannot be changed in a scenario")
        r["native"] = {"amount": None if p.get("amount") is None else D(p["amount"]), "currency": p.get("currency") or r["native"]["currency"]}
        r["kind"], r["tier"] = "what_if", ("projected" if p.get("amount") is not None else "unknown")
    for g, pick in (ov.get("alternatives") or {}).items():
        members = [r for r in rows if r["alternative_group"] == g]
        if not members or not any(pick in r["leg_ids"] for r in members):
            raise ValueError(f"alternative {pick!r} is not in group {g!r}")
        for r in members:
            r["selected"] = pick in r["leg_ids"]
    inc = ov.get("include_optional")
    for r in rows:
        if r["optional"] and (inc is True or (isinstance(inc, list) and r["expense_id"] in inc) or (ov.get("include_gift") and r["gift"])):
            r["optional"], r["scenario_included"] = False, True
    if ov.get("use_targets"):
        for r in rows:
            t = r["evidence"].get("target_per_person")
            if t is not None and r["tier"] != "confirmed":
                r["native"] = {"amount": D(t) * len(r["beneficiaries"]), "currency": r["evidence"].get("target_currency")}
                r["kind"], r["tier"] = "target", "projected"
    return rows


# ----------------------------------------------------------------------------------------------------------------- measures
def in_baseline(r):
    return not r["optional"] and r["selected"]


def summarize(rows, people, snap, ledger=None, today=None):
    for r in rows:
        r["_eur"] = to_eur(r["native"]["amount"], r["native"]["currency"], snap)
        if r["native"]["amount"] is not None and r["_eur"] is None:
            r["notes"].append(f"no FX rate for {r['native']['currency']}: amount unknown in EUR")
        paid = Decimal(0)
        for p in r["payments"]:
            e = to_eur(p["amount"], p.get("currency") or r["native"]["currency"], snap)
            p["_eur"] = e
            if e is not None:
                paid += -e if p.get("kind") == "refund" else e
        r["_paid"] = paid
    base = [r for r in rows if in_baseline(r)]
    known = [r for r in base if r["_eur"] is not None]
    unknown = [r for r in base if r["_eur"] is None]

    def zero():
        return {p: Decimal(0) for p in people}

    authorized = zero()
    for r in rows:
        for a in r.get("authorizations") or []:
            e = to_eur(a["amount"], a.get("currency"), snap)
            if a["payer"] in people and e is not None and not a.get("settled"):
                authorized[a["payer"]] += e

    cons = {"confirmed": zero(), "projected": zero()}
    resp = {"confirmed": zero(), "projected": zero()}
    paid, unpaid, remaining = zero(), zero(), zero()
    by_cat = {}
    unallocated = {"confirmed": Decimal(0), "projected": Decimal(0)}
    overpaid, unassigned = [], []
    for r in known:
        tiers = ("confirmed", "projected") if r["tier"] == "confirmed" else ("projected",)
        alloc_total = Decimal(0)
        for p, w in r["allocation"].items():
            if p in people:
                for t in tiers:
                    cons[t][p] += r["_eur"] * w
                by_cat.setdefault(r["category"], zero())[p] += r["_eur"] * w
                alloc_total += w
        if alloc_total != 1:
            for t in tiers:
                unallocated[t] += r["_eur"] * (1 - alloc_total)
            by_cat.setdefault(r["category"], zero())
        if r["payer"] in people:
            for t in tiers:
                resp[t][r["payer"]] += r["_eur"]
            if r["tier"] == "confirmed":
                left = r["_eur"] - r["_paid"]
                if left < 0:
                    overpaid.append({"expense_id": r["expense_id"], "amount_eur": s2(-left)})
                unpaid[r["payer"]] += max(left, Decimal(0))
            else:
                remaining[r["payer"]] += r["_eur"]
        else:
            unassigned.append(r["expense_id"])
    for r in rows:
        for pmt in r["payments"]:
            if pmt["payer"] in people and pmt.get("_eur") is not None:
                paid[pmt["payer"]] += -pmt["_eur"] if pmt.get("kind") == "refund" else pmt["_eur"]
    combined = {t: sum(cons[t].values()) + unallocated[t] for t in cons}
    total_known = {t: sum(r["_eur"] for r in known if t == "projected" or r["tier"] == "confirmed") for t in ("confirmed", "projected")}
    unknown_by = {p: [r["expense_id"] for r in unknown if p in r["beneficiaries"]] for p in people}
    led = ledger or {}
    proj_settle = (led.get("projected_shared_costs") or {}).get("settlement")
    conf_settle = (led.get("confirmed_commitments") or {}).get("settlement")

    per_person = {}
    for p in people:
        oop = paid[p] + unpaid[p] + remaining[p]
        adj = None
        if proj_settle:
            a = D(proj_settle["amount"])
            adj = a if proj_settle["from"] == p else -a if proj_settle["to"] == p else Decimal(0)
        per_person[p] = {
            "consumption": {t: money(cons[t][p], snap) for t in cons},
            "payment_responsibility": {t: money(resp[t][p], snap) for t in resp},
            "actual_paid": money(paid[p], snap), "confirmed_unpaid": money(unpaid[p], snap), "estimated_remaining": money(remaining[p], snap),
            "authorized_unsettled": money(authorized[p], snap),
            "projected_out_of_pocket_before_settlement": money(oop, snap),
            "proposed_settlement": None if adj is None else money(adj, snap),
            "projected_net_after_settlement": None if adj is None else money(oop + adj, snap),
            "complete": not unknown_by[p], "unknown_items": unknown_by[p],
            "by_category": {c: money(v[p], snap) for c, v in sorted(by_cat.items())},
        }
    recon = {t: s2(combined[t] - total_known[t]) for t in combined}
    return {
        "per_person": per_person,
        "combined": {"consumption": {t: money(combined[t], snap) for t in combined}, "unallocated": {t: money(unallocated[t], snap) for t in unallocated},
                     "reconciliation_difference_eur": recon, "known_items": len(known), "unknown_items": [r["expense_id"] for r in unknown],
                     "unassigned_payer": unassigned, "overpaid": overpaid,
                     "settlement_note": "settlements move money between Helen and Dmitriy and never add to the combined cost"},
        "settlement": {"confirmed_commitments": conf_settle, "projected_shared_costs": proj_settle,
                       "scope": "hotel equalization (ledger.py, unchanged): transport and extras are not equalized"},
        "excluded": [{"expense_id": r["expense_id"], "why": "optional" if r["optional"] else "alternative not selected"} for r in rows if not in_baseline(r)],
    }


def accommodation(rows, people, snap):
    hotels = [r for r in rows if r["category"] == "lodging"]
    out, comp = [], {p: [Decimal(0), 0] for p in people}
    party = [Decimal(0), 0]
    nights_total = nights_known = 0
    solo_n = shared_n = 0
    for r in hotels:
        q = r["quantity"] or {}
        n, g = q.get("nights"), q.get("guests")
        e = r.get("_eur")
        base = in_baseline(r)
        row = {"expense_id": r["expense_id"], "hotel_id": r.get("hotel_id"), "name": r.get("name"), "city": r.get("city"), "stay_id": r["stay_id"],
               "checkin": r["date_from"], "checkout": r["date_to"], "nights": n, "guests": g, "payer": r["payer"], "payer_is_proposal": r["payer_is_proposal"],
               "booking_status": r.get("booking_status"), "payment_status": r["evidence"].get("payment_status"), "kind": r["kind"], "tier": r["tier"],
               "native": {"amount": s2(r["native"]["amount"]), "currency": r["native"]["currency"]}, "total": money(e, snap),
               "room_night": money(e / n, snap) if e is not None and n else money(None, snap),
               "person_night": money(e / (n * g), snap) if e is not None and n and g else money(None, snap),
               "per_person": {p: money(e * r["allocation"].get(p, 0), snap) if e is not None else money(None, snap) for p in people},
               "beneficiaries": r["beneficiaries"], "optional": r["optional"], "gift": r["gift"], "notes": r["notes"],
               "inclusions": {"taxes": None, "breakfast": None, "cancellation": None}}
        out.append(row)
        if not base or n is None:
            continue
        nights_total += n
        if len(r["beneficiaries"]) > 1:
            shared_n += n
        else:
            solo_n += n
        if e is None:
            continue
        nights_known += n
        party[0] += e
        party[1] += n
        for p, w in r["allocation"].items():
            if p in comp:
                comp[p][0] += e * w
                comp[p][1] += n
    ranking = sorted((x for x in out if x["room_night"]["EUR"] is not None and not x["optional"]), key=lambda x: Decimal(x["room_night"]["EUR"]))
    return {
        "hotels": out,
        "weighted_person_night": {p: {"value": money(v[0] / v[1], snap) if v[1] else money(None, snap), "cost": money(v[0], snap), "nights": v[1]} for p, v in comp.items()},
        "party_room_night": {"value": money(party[0] / party[1], snap) if party[1] else money(None, snap), "cost": money(party[0], snap), "room_nights": party[1]},
        "coverage": {"nights_with_price": nights_known, "nights_total": nights_total, "solo_nights": solo_n, "shared_nights": shared_n},
        "lowest": ranking[0]["expense_id"] if ranking else None, "highest": ranking[-1]["expense_id"] if ranking else None,
        "city_ranking": [{"city": x["city"], "expense_id": x["expense_id"], "room_night": x["room_night"]} for x in ranking],
        "method": "weighted = sum of allocated lodging cost / sum of occupied nights with a known price (not a mean of hotel averages)",
    }


def transport(rows, people, snap):
    legs = [r for r in rows if r["category"] in ("flight", "rail", "transfer")]
    out = []
    sub = {p: {"flight": Decimal(0), "rail": Decimal(0), "transfer": Decimal(0)} for p in people}
    for r in legs:
        e = r.get("_eur")
        out.append({"expense_id": r["expense_id"], "leg_ids": r["leg_ids"], "mode": r.get("mode") or r["category"], "route": r.get("route"),
                    "date_from": r["date_from"], "date_to": r["date_to"], "travelers": r["beneficiaries"], "payer": r["payer"], "payer_is_proposal": r["payer_is_proposal"],
                    "basis": r["basis"], "kind": r["kind"], "tier": r["tier"], "native": {"amount": s2(r["native"]["amount"]), "currency": r["native"]["currency"]},
                    "party": money(e, snap), "per_person": {p: money(e * r["allocation"].get(p, 0), snap) if e is not None and p in r["allocation"] else None for p in people},
                    "evidence": {k: v for k, v in r["evidence"].items() if v is not None}, "alternative_group": r["alternative_group"], "selected": r["selected"],
                    "segment_prices": r.get("segment_prices"), "estimated_minutes": r.get("estimated_minutes"), "notes": r["notes"], "in_baseline": in_baseline(r),
                    "payment_states": payment_states(r)})
        if e is not None and in_baseline(r):
            for p, w in r["allocation"].items():
                if p in sub:
                    sub[p][r["category"]] += e * w
    return {"legs": out, "subtotal": {p: {k: money(v, snap) for k, v in d.items()} for p, d in sub.items()}}


def cashflows(rows, snap):
    out = []
    for r in rows:
        for p in r["payments"]:
            out.append({"date": p.get("date"), "expense_id": r["expense_id"], "payer": p["payer"], "kind": p.get("kind", "payment"), "status": "paid",
                        "native": {"amount": s2(p["amount"]), "currency": p.get("currency")}, "amount": money(p.get("_eur"), snap), "source": p.get("source")})
        for a in r.get("authorizations") or []:
            if not a.get("settled"):
                out.append({"date": None, "expense_id": r["expense_id"], "payer": a["payer"], "kind": "card_authorization", "status": "authorized_unsettled",
                            "native": {"amount": s2(a["amount"]), "currency": a.get("currency")}, "amount": money(to_eur(a["amount"], a.get("currency"), snap), snap),
                            "source": "card authorization (not a settlement)"})
        ev = r["evidence"]
        if r["tier"] == "confirmed" and ev.get("payment_status") in ("scheduled", "pending", "unknown") and r["payer"]:
            out.append({"date": ev.get("payment_date"), "expense_id": r["expense_id"], "payer": r["payer"], "kind": "payment",
                        "status": ev["payment_status"], "native": {"amount": s2(r["native"]["amount"]), "currency": r["native"]["currency"]},
                        "amount": money(r.get("_eur"), snap), "source": "manifest payment_status"})
    return sorted(out, key=lambda x: (x["date"] is None, x["date"] or ""))


def public_row(r, snap):
    keep = ("expense_id", "source_ref", "category", "stay_id", "leg_ids", "date_from", "date_to", "beneficiaries", "payer", "payer_is_proposal", "basis",
            "quantity", "kind", "tier", "optional", "equalizable", "shared", "alternative_group", "selected", "gift", "notes", "name", "city", "label")
    return {k: r.get(k) for k in keep} | {
        "allocation": {p: str(w) for p, w in r["allocation"].items()}, "native": {"amount": s2(r["native"]["amount"]), "currency": r["native"]["currency"]},
        "amount": money(r.get("_eur"), snap), "paid": money(r.get("_paid"), snap) if r["payments"] else None,
        "evidence": {k: v for k, v in r["evidence"].items() if v is not None}, "in_baseline": in_baseline(r),
        "payment_states": payment_states(r), "components": {k: (s2(v) if k != "currency" and v is not None else v) for k, v in (r.get("components") or {}).items()} or None}


def _nat(amount, ccy):
    return None if amount is None else {"amount": s2(amount), "currency": ccy}


def payment_states(r):
    """The five states of one obligation in its ORIGINAL currency; each is None when it does not exist or is unknown (never 0)."""
    ov = r.get("states_override") or {}
    ev, nat, kind = r["evidence"], r["native"], r["kind"]
    observed = _nat(nat["amount"], nat["currency"]) if kind in ("observed", "historical_reference") else None
    tgt = ev.get("target_per_person")
    target = _nat(D(tgt) * len(r["beneficiaries"]), ev.get("target_currency")) if tgt is not None and r["beneficiaries"] else None
    if "confirmed_commitment" in ov:
        conf = _nat(ov["confirmed_commitment"].get("amount"), ov["confirmed_commitment"].get("currency")) if ov["confirmed_commitment"] else None
    else:
        conf = _nat(nat["amount"], nat["currency"]) if r["tier"] == "confirmed" else None
    auth = None
    if ov.get("authorized_payment"):
        auth = _nat(ov["authorized_payment"].get("amount"), ov["authorized_payment"].get("currency"))
    settled_rows = [p for p in r["payments"] if p.get("kind", "payment") == "payment"]
    settled = None
    if settled_rows:
        cc = {p.get("currency") or nat["currency"] for p in settled_rows}
        settled = _nat(sum((p["amount"] for p in settled_rows), Decimal(0)), cc.pop()) if len(cc) == 1 else None
    return {"observed": observed, "target": target, "confirmed_commitment": conf, "authorized_payment": auth, "settled_payment": settled}


def build(v, m, fixed, rates, today, assumptions=None, overrides=None):
    """Finance payload from the itinerary view payload `v` (same normalized builder as /api/intel/itinerary)."""
    people = list(v.get("traveler_names") or [])
    ev_map = ((m.get("finance") or {}).get("evidence")) or []
    base_rows = _hotel_rows(v, m) + _anchor_rows(v, fixed, ev_map) + _tracked_rows(v) + _assumption_rows(assumptions, people)
    fx_ov = (overrides or {}).get("fx")
    snap = fx_snapshot(rates, today, fx_ov)
    rows = apply_overrides(base_rows, overrides)
    out = summarize(rows, people, snap, v.get("ledger"), today)
    out |= {"accommodation": accommodation(rows, people, snap), "transport": transport(rows, people, snap), "cashflows": cashflows(rows, snap),
            "expense_rows": [public_row(r, snap) for r in rows], "people": people, "today": today.isoformat(),
            "fx": {"base": "EUR", "what_if": snap["what_if"], "currencies": {c: {"per_usd": None if x["per_usd"] is None else str(x["per_usd"]), "as_of": x["as_of"], "stale": x["stale"]}
                                                                      for c, x in snap["currencies"].items()},
                   "ledger_reference": ((m.get("financial_ledger") or {}).get("fx_reference")),
                   "note": "Finance converts every expense with this reporting snapshot (cached ECB / CBR rates). The Helen × Dmitriy hotel ledger keeps the "
                           "manifest's planning reference (EUR/BRL 6.1604, 2026-12-04), so BRL-priced hotels can differ by a few cents between the two."},
            "ledger_views": {k: v["ledger"][k] for k in ("actual_paid", "confirmed_commitments", "projected_shared_costs", "ownership_target")} if v.get("ledger") else None,
            "accommodation_ledger": accommodation_ledger(m, rates),
            "scenario": {"active": bool(overrides), "overrides": _ov_public(overrides)}}
    if overrides:
        b = summarize(apply_overrides(base_rows, None), people, fx_snapshot(rates, today), v.get("ledger"), today)
        out["scenario"]["baseline_combined"] = b["combined"]["consumption"]
        out["scenario"]["baseline_per_person"] = {p: b["per_person"][p]["consumption"] for p in people}
        out["scenario"]["delta_per_person_projected_eur"] = {
            p: _delta(out["per_person"][p]["consumption"]["projected"]["EUR"], b["per_person"][p]["consumption"]["projected"]["EUR"]) for p in people}
        out["scenario"]["delta_combined_projected_eur"] = _delta(out["combined"]["consumption"]["projected"]["EUR"], b["combined"]["consumption"]["projected"]["EUR"])
    return out


def _delta(a, b):
    return None if a is None or b is None else s2(D(a) - D(b))


def _ov_public(ov):
    if not ov:
        return None
    return {k: ({kk: (str(vv) if not isinstance(vv, dict) else {a: str(b) for a, b in vv.items()}) for kk, vv in ov[k].items()} if isinstance(ov.get(k), dict) else ov.get(k))
            for k in ("prices", "fx", "alternatives", "include_optional", "include_gift", "use_targets") if ov.get(k) is not None}
