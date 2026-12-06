"""Payment-aware procurement costs.

TEAC = base fare + fare upgrades + mandatory ancillaries + merchant payment fees + actual taxes + FX execution cost
       - confirmed attributable benefits

Several price layers are kept apart and never mixed: advertised, qualified (meets the trip rules, e.g. >=20kg bag),
final checkout, actual settlement, historical BRL cost, current BRL replacement cost, promotional net cost.
None = UNKNOWN (never zero). A displayed tax warning is not proof that tax was charged.

FX ledger: currency lots bought with BRL keep their historical cost basis. Converting between foreign currencies
(USD -> EUR) carries the BRL basis across proportionally. A promotional reward (cashback) is allocated proportionally
to the foreign units consumed, so the same reward is never allocated twice."""
import json
from decimal import Decimal
from pathlib import Path

from .money import D, add, q2, q4, sub

ROOT = Path(__file__).resolve().parents[3]
LEDGER = ROOT / "data" / "finance" / "fx_ledger.json"

PAYMENT_STATUS = ("AVAILABLE", "ATTEMPTED_FAILED", "REGION_RESTRICTED", "SUCCESSFUL", "UNVERIFIED")


def teac(base=None, upgrades=(), ancillaries=(), merchant_fees=(), taxes=None, fx_cost=Decimal(0), benefits=()):
    """All amounts in ONE currency. taxes=None means the actual tax is unknown -> TEAC unknown (not zero)."""
    parts = [base, *upgrades, *ancillaries, *merchant_fees, taxes, fx_cost]
    total = add(*parts)
    if total is None:
        return None
    return total - sum((D(b) for b in benefits), Decimal(0))


class Lot:
    def __init__(self, currency, units, brl_cost, promo_reward_brl=Decimal(0), label=""):
        self.currency, self.units = currency, D(units)
        self.brl_cost, self.promo = D(brl_cost), D(promo_reward_brl)
        self.label = label

    @property
    def gross_rate(self):
        return self.brl_cost / self.units

    @property
    def net_rate(self):
        return (self.brl_cost - self.promo) / self.units

    def take(self, units):
        """Consume `units` of this lot; returns (gross BRL basis, promo reward allocated) for those units."""
        units = D(units)
        if units > self.units:
            raise ValueError(f"lot {self.label}: need {units} {self.currency}, only {self.units}")
        share = units / self.units
        g, p = self.brl_cost * share, self.promo * share
        self.units -= units
        self.brl_cost -= g
        self.promo -= p
        return g, p


def convert(lot, debit_units, credit_currency, credit_units, label=""):
    """FX between foreign currencies: the BRL basis (and promo share) moves with the units."""
    g, p = lot.take(debit_units)
    return Lot(credit_currency, credit_units, g, p, label)


def load_ledger(path=LEDGER):
    """The FX ledger is private and git-ignored, so it is absent on the hosted deployment: then there are no lots and
    every execution cost that depends on them stays UNKNOWN (None), never zero."""
    p = Path(path)
    if not p.exists():
        return {"events": [], "missing": True}
    return json.loads(p.read_text(encoding="utf-8"))


def replay(ledger):
    """Replays ledger events in order. Returns (lots by currency, purchase cost rows)."""
    lots, purchases = {}, []
    for ev in ledger["events"]:
        k = ev["type"]
        if k == "buy_with_brl":
            lots[ev["currency"]] = Lot(ev["currency"], ev["units"], ev["brl"], label=ev["id"])
        elif k == "promo_reward":
            lot = lots[ev["allocate_to_lot_currency"]]
            lot.promo += D(ev["brl"])                      # attaches to the lot it was earned on, then flows proportionally
        elif k == "spend":
            lot = lots[ev["currency"]]
            g, p = lot.take(ev["units"])
            purchases.append({"id": ev["id"], "currency": ev["currency"], "units": D(ev["units"]), "gross_brl": q2(g),
                              "promo_brl": q2(p), "net_brl": q2(g - p), "verified": ev.get("verified", False)})
        elif k == "fx":
            src = lots[ev["from_currency"]]
            new = convert(src, ev["from_units"], ev["to_currency"], ev["to_units"], ev["id"])
            if ev["to_currency"] in lots:
                old = lots[ev["to_currency"]]
                new = Lot(new.currency, old.units + new.units, old.brl_cost + new.brl_cost, old.promo + new.promo, ev["id"])
            lots[ev["to_currency"]] = new
        else:
            raise ValueError(f"unknown ledger event {k}")
    return lots, purchases


def allowance(cycles):
    """Remaining commission-free BRL conversion capacity across subscription cycles (renews on the anniversary)."""
    return sum((D(c["available_brl"]) for c in cycles), Decimal(0))


def savings_metrics(advertised_before, advertised_after, executable_alternative, executed_cost, promo_net_cost):
    """Three different savings metrics, never mixed. All in BRL."""
    return {"advertised_fare_savings": sub(advertised_before, advertised_after),
            "executable_checkout_savings": sub(executable_alternative, executed_cost),
            "promotional_net_economic_savings": sub(advertised_before, promo_net_cost)}


def fmt_rate(x):
    return None if x is None else q4(x)
