"""Journey master plan view: config/trip.json master_plan.stops joined with config/procurement.json statuses.
Exposes statuses and payers only (no amounts): the Journey screen is a plan, not a ledger."""
import json

from ..core import ROOT

STATUS_LABEL = {"PURCHASED": "Purchased", "VERIFIED": "Verified", "COMPLETED": "Completed", "OPEN": "Open"}


def _status(items, pid):
    if not pid:
        return {"status": "TO_DEFINE", "status_label": "To define", "payer": None, "action": None}
    i = items.get(pid)
    if not i:
        return {"status": "UNKNOWN", "status_label": "Unknown", "payer": None, "action": None}
    fund = i["funding"]
    payer = "You" if fund == "self" else fund.split(":", 1)[1] if fund.startswith("partner:") else ("Hosted" if fund == "hosted" else "To agree")
    return {"status": i["booking_status"], "status_label": STATUS_LABEL.get(i["booking_status"], i["booking_status"]), "payer": payer,
            "responsibility": i["responsibility_status"], "action": i.get("outstanding_action")}


def view(cfg=None):
    cfg = cfg or json.loads((ROOT / "config" / "trip.json").read_text(encoding="utf-8"))
    mp = cfg.get("master_plan") or {}
    proc_file = ROOT / "config" / "procurement.json"
    items = {i["id"]: i for i in json.loads(proc_file.read_text(encoding="utf-8"))["items"]} if proc_file.exists() else {}
    stops = []
    for s in mp.get("stops", []):
        inbound = dict(s.get("inbound") or {})
        inbound.update(_status(items, inbound.get("procurement_id")))
        stay = _status(items, s["stay_procurement_id"]) if s.get("stay_procurement_id") else None
        stops.append({k: v for k, v in s.items() if k not in ("inbound", "stay_procurement_id")} | {"inbound": inbound, "stay": stay})
    open_items = [{"id": k, "segment": v["segment"], "payer": _status(items, k)["payer"], "action": v.get("outstanding_action")}
                  for k, v in items.items() if v["booking_status"] == "OPEN" and v.get("funding") != "hosted"]
    return {"version": mp.get("_version"), "stops": stops, "open": open_items, "anchor_rule": mp.get("anchor_change_rule"),
            "singapore": mp.get("singapore")}
