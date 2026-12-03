"""Financial intelligence: FX benchmark, IOF, historical vs replacement cost, cashback ledger and payment-route optimizer.

Every condition (promotional fee, allowance, IOF rate, cashback) comes from `config/finance_profile.json` as a
timestamped, versioned observation with an info class. Nothing here is a universal rule: it is "what was observed on date X".

Formulas
  effective_fx_rate   = total_brl_debited / foreign_currency_received
  fx_markup_pct       = effective_fx_rate / reference_fx_rate - 1
  purchase_cost_brl   = foreign_price * applicable_effective_fx_rate + incremental_fees
"""
import json
from pathlib import Path

from ..core import ROOT
from .money import D, add, div, mul, q2, q4, sub

PROFILE_PATH = ROOT / "config/finance_profile.json"


def load_profile(path=None):
    return json.loads(Path(path or PROFILE_PATH).read_text(encoding="utf-8"))


def policy(profile, method, parameter, on_day=None):
    """Latest policy value valid on `on_day` -> (Decimal|None, record|None). Unknown stays None."""
    best = None
    for p in profile.get("payment_policies", []):
        if p["method"] != method or p["parameter"] != parameter:
            continue
        if on_day and ((p.get("valid_from") and p["valid_from"] > on_day) or (p.get("valid_until") and p["valid_until"] < on_day)):
            continue
        if best is None or (p.get("valid_from") or "") >= (best.get("valid_from") or ""):
            best = p
    return (D(best["value"]) if best and best.get("value") is not None else None), best


# ---------------------------------------------------------------- FX benchmark
def effective_fx_rate(total_brl_debited, foreign_received):
    return div(total_brl_debited, foreign_received)


def fx_markup_pct(effective_rate, reference_rate):
    r = div(effective_rate, reference_rate)
    return None if r is None else r - 1


def benchmark_row(obs, reference_rate):
    """One fx_quote observation -> benchmark row (artifact 18)."""
    # sell_amount is the TOTAL debited (fees/IOF inside), so VET = sell/buy unless the source stated its own VET
    eff = D(obs["vet"]) if obs.get("vet") is not None else effective_fx_rate(obs.get("sell_amount"), obs.get("buy_amount"))
    mk = fx_markup_pct(eff, reference_rate) if eff is not None and reference_rate else None
    return {"fx_id": obs["fx_id"], "provider": obs["provider"], "observed_at": obs["observed_at"], "pair": f"{obs['sell']}->{obs['buy']}",
            "sell_amount": obs.get("sell_amount"), "buy_amount": obs.get("buy_amount"), "fees_brl": obs.get("fees"), "iof_brl": obs.get("iof"),
            "effective_rate": q4(eff), "reference_rate": q4(reference_rate), "markup_pct": q4(None if mk is None else mk * 100),
            "status": obs.get("status"), "info_class": obs.get("info_class"), "asset_nature": obs.get("asset_nature", "fiat balance")}


# ---------------------------------------------------------------- IOF
def iof_on_card_charge(amount_brl, merchant_international, profile, method, on_day=None):
    """IOF on a card purchase. Driven by the MERCHANT being international, not by the display currency:
    a BRL-denominated charge from a foreign merchant can still carry IOF (Trip.com checkout said so explicitly)."""
    if not merchant_international:
        return D(0), "domestic merchant"
    rate, rec = policy(profile, method, "iof_international_pct", on_day)
    if rate is None:
        return None, "IOF rate unknown for this method"
    return D(amount_brl) * rate / 100, f"IOF {rate}% ({rec.get('info_class')}, {rec.get('evidence')})"


# ---------------------------------------------------------------- lots, cashback, historical vs replacement
class CashbackLedger:
    """Cashback is an asset only once CONFIRMED, and each entry can be allocated to ONE target only."""

    def __init__(self, entries=()):
        self.entries = {e["cashback_id"]: dict(e) for e in entries}
        self.allocations = {}

    def confirm(self, cashback_id, received_on):
        e = self.entries[cashback_id]
        e["status"], e["received_on"] = "CONFIRMED", received_on

    def allocate(self, cashback_id, target_id):
        if cashback_id in self.allocations and self.allocations[cashback_id] != target_id:
            raise ValueError(f"cashback {cashback_id} already allocated to {self.allocations[cashback_id]}")
        self.allocations[cashback_id] = target_id

    def realized(self, target_id):
        return sum((D(e["amount_brl"]) for cid, e in self.entries.items()
                    if self.allocations.get(cid) == target_id and e["status"] == "CONFIRMED"), D(0))

    def projected(self, target_id):
        return sum((D(e["amount_brl"]) for cid, e in self.entries.items()
                    if self.allocations.get(cid) == target_id and e["status"] in ("PENDING", "CONFIRMED")), D(0))


def lot_costs(lot, ledger):
    """Historical acquisition cost of a currency lot: nominal, + attributable subscription, - cashback (projected vs realized)."""
    brl, fc = D(lot["brl_debited"]), D(lot["foreign_received"])
    sub_fee = D(lot.get("attributed_subscription_brl") or 0)
    return {"lot_id": lot["lot_id"], "currency": lot["currency"], "brl_debited": brl, "foreign_received": fc,
            "historical_rate": effective_fx_rate(brl + D(lot.get("fees_brl") or 0), fc),
            "with_subscription_rate": effective_fx_rate(brl + sub_fee, fc),
            "projected_cashback_adjusted_rate": effective_fx_rate(brl + sub_fee - ledger.projected(lot["lot_id"]), fc),
            "realized_cashback_adjusted_rate": effective_fx_rate(brl + sub_fee - ledger.realized(lot["lot_id"]), fc),
            "cashback_status": ",".join(sorted({e["status"] for cid, e in ledger.entries.items() if ledger.allocations.get(cid) == lot["lot_id"]})) or "NONE"}


def historical_vs_replacement(amount_fc, lot_rate, replacement_rate):
    """Spending `amount_fc` from an existing lot: what it cost then vs what it would cost to buy again now."""
    hist = mul(amount_fc, lot_rate)
    repl = mul(amount_fc, replacement_rate)
    return {"historical_cost_brl": q2(hist), "replacement_cost_brl": q2(repl), "difference_brl": q2(sub(repl, hist))}


# ---------------------------------------------------------------- payment routes
def payment_routes(price, currency, merchant_international, profile, ref_brl_per_unit, cross_per_usd, on_day, lot_rates=None, lot_balances=None):
    """Evaluate every configured route for one purchase. -> list of dicts sorted by known cost.
    ref_brl_per_unit: {CCY: BRL per unit} reference (ECB); cross_per_usd: {CCY: units per USD} reference.
    lot_rates: {"USD": Decimal} historical cost of balance already held. lot_balances: {"USD": Decimal} how much of it is held;
    when the purchase needs more than the balance, only the held part is costed at the lot rate, the rest at the replacement rate
    (flag LOT_INSUFFICIENT); an unknown balance is flagged LOT_BALANCE_UNKNOWN. Nothing is executed."""
    price = D(price)
    lot_rates = lot_rates or {}
    out = []

    def row(route, method, cost, replacement=None, steps="", feasibility="UNKNOWN", confidence="LOW", flags=()):
        out.append({"route": route, "method": method, "price": price, "currency": currency, "cost_brl": q2(cost),
                    "replacement_cost_brl": q2(replacement if replacement is not None else cost), "steps": steps,
                    "feasibility": feasibility, "confidence": confidence, "flags": list(flags)})

    # 1) Bradesco Visa Infinite card, charged in the price currency
    spread, _ = policy(profile, "bradesco_visa_infinite", "fx_spread_over_reference_pct", on_day)
    if currency == "BRL":
        iof, why = iof_on_card_charge(price, merchant_international, profile, "bradesco_visa_infinite", on_day)
        row("BRL -> card (international merchant)" if merchant_international else "BRL -> domestic card", "bradesco_visa_infinite",
            add(price, iof), steps=why, feasibility="LIKELY", confidence="MEDIUM",
            flags=[] if iof is not None else ["PAYMENT_UNVERIFIED"])
    else:
        ref = ref_brl_per_unit.get(currency)
        bank_rate = None if ref is None or spread is None else ref * (1 + spread / 100)
        base_brl = mul(price, bank_rate)
        iof, why = iof_on_card_charge(base_brl, True, profile, "bradesco_visa_infinite", on_day) if base_brl is not None else (None, "")
        row(f"{currency} -> Bradesco card", "bradesco_visa_infinite", add(base_brl, iof),
            steps=f"bank rate = reference x (1+spread {spread}%) ; {why}", feasibility="LIKELY", confidence="LOW",
            flags=["PAYMENT_UNVERIFIED"] + ([] if spread is not None else ["CURRENCY_AMBIGUITY"]))
    # 2) Revolut: spend an existing USD lot, converting USD -> price currency at reference cross (spread unknown)
    usd_lot = lot_rates.get("USD")
    repl_rate, _ = policy(profile, "revolut", "last_observed_brl_usd_rate", on_day)
    if currency == "USD":
        usd_needed = price
    elif currency != "BRL" and cross_per_usd.get(currency):
        usd_needed = price / D(cross_per_usd[currency])
    else:
        usd_needed = None
    if usd_needed is not None and usd_lot is not None:
        bal = (lot_balances or {}).get("USD")
        lot_flags, steps = [], f"USD needed {q2(usd_needed)} at lot rate {q4(usd_lot)}; replacement at {q4(repl_rate)}"
        if bal is None:
            cost, lot_flags = mul(usd_needed, usd_lot), ["LOT_BALANCE_UNKNOWN"]
        elif usd_needed > D(bal):
            top_up = usd_needed - D(bal)
            cost = add(mul(bal, usd_lot), mul(top_up, repl_rate))
            lot_flags = ["LOT_INSUFFICIENT"]
            steps = (f"USD needed {q2(usd_needed)} > lot balance {q2(bal)}: {q2(bal)} at lot rate {q4(usd_lot)} + {q2(top_up)} bought now at "
                     f"{q4(repl_rate)}")
        else:
            cost = mul(usd_needed, usd_lot)
        row(f"USD balance -> {currency} (Revolut)" if currency != "USD" else "USD balance (Revolut)", "revolut_global_card",
            cost, replacement=mul(usd_needed, repl_rate),
            steps=steps + ("" if currency == "USD" else "; USD->ccy at reference cross (Revolut markup not verified)"),
            feasibility="UNKNOWN", confidence="MEDIUM" if currency == "USD" else "LOW",
            flags=["PAYMENT_UNVERIFIED"] + lot_flags + (["CURRENCY_AMBIGUITY"] if currency != "USD" else []))
    # 3) Fresh conversion BRL -> USD/EUR at the latest observed VET of each provider
    for prov, ccy_key in (("arq", currency), ("wise", currency), ("revolut", currency)):
        vet, rec = policy(profile, prov, f"last_observed_vet_{ccy_key.lower()}", on_day)
        if vet is None or currency == "BRL":
            continue
        row(f"BRL -> {currency} ({prov}, fresh conversion)", f"{prov}_card" if prov != "revolut" else "revolut_global_card",
            mul(price, vet), steps=f"VET {vet} observed {rec.get('valid_from')} ({rec.get('info_class')})",
            feasibility="UNKNOWN", confidence="LOW", flags=["PAYMENT_UNVERIFIED"])
    known = sorted((r for r in out if r["cost_brl"] is not None), key=lambda r: r["cost_brl"])
    return known + [r for r in out if r["cost_brl"] is None]
