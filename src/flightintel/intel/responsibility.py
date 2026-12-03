"""Joint travel procurement: who travels, who books, who pays, and what is actually done.

Lifecycle (separate axes, never inferred from each other):
  responsibility_status: PLANNED -> AGREED            (who will pay)
  booking_status:        OPEN -> PURCHASED -> VERIFIED -> COMPLETED
An agreement to pay never marks a segment purchased. Personal budget includes only items funded by the user
(funding 'self') plus the user's share of 'shared' items; partner-funded items are reported apart."""
import json
from decimal import Decimal
from pathlib import Path

from .money import D, q2

ROOT = Path(__file__).resolve().parents[3]
PROCUREMENT = ROOT / "config" / "procurement.json"
SELF = "Helen"
RESP = ("PLANNED", "AGREED", "UNCONFIRMED")
BOOK = ("OPEN", "PURCHASED", "VERIFIED", "COMPLETED")


def load(path=PROCUREMENT):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def validate(items):
    ids = [i["id"] for i in items]
    dup = {x for x in ids if ids.count(x) > 1}
    if dup:
        raise ValueError(f"duplicate procurement items (double counting): {sorted(dup)}")
    for i in items:
        if i["responsibility_status"] not in RESP or i["booking_status"] not in BOOK:
            raise ValueError(f"bad status in {i['id']}")
        if i["booking_status"] in ("PURCHASED", "VERIFIED", "COMPLETED") and i.get("cost_brl") is None and i.get("cost") is None:
            raise ValueError(f"{i['id']}: purchased item needs a recorded cost (or explicit UNKNOWN note)")
    return True


def ledger(items, me=SELF):
    """BRL totals by funding class and certainty. Items without a BRL figure are listed, never counted as zero."""
    validate(items)
    out = {k: Decimal(0) for k in ("personal_confirmed", "personal_estimated", "partner_confirmed", "partner_estimated",
                                   "shared_confirmed", "shared_estimated", "other_confirmed", "other_estimated")}
    unpriced = []
    for i in items:
        brl = D(i.get("cost_brl"))
        if brl is None:
            unpriced.append(i["id"])
            continue
        fund = i["funding"]
        cls = ("personal" if fund == "self" else "shared" if fund == "shared" else "partner" if fund.startswith("partner")
               else "other")                                   # hosted / unconfirmed: never in the personal budget
        if cls == "shared":
            brl = brl * D(i.get("my_share", "0.5"))
        certain = "confirmed" if i["booking_status"] in ("PURCHASED", "VERIFIED", "COMPLETED") else "estimated"
        out[f"{cls}_{certain}"] += brl
    out = {k: q2(v) for k, v in out.items()}
    out["personal_total"] = q2(out["personal_confirmed"] + out["personal_estimated"] + out["shared_confirmed"] + out["shared_estimated"])
    out["trip_total_all_payers"] = q2(sum(v for k, v in out.items() if k.endswith(("confirmed", "estimated"))))
    out["unpriced_items"] = unpriced
    out["outstanding"] = [i["id"] for i in items if i["booking_status"] == "OPEN"]
    return out
