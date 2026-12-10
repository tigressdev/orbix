"""Price Pulse market dimensions from the append-only observation log (config/pulse.json).

  intraday   the same flight, same provider, across the readings of one day (open -> last, low/high)
  spread     same flight and departure time, different departure dates, same provider, per observation day
  quality    preferred flight minus the cheapest alternative read in the same sweep (same provider and date)

Only USD readings with a price count. A PRICE_UNAVAILABLE reading (price null) is listed as such and never becomes zero.
"""
import json
from datetime import datetime
from decimal import Decimal

from ..core import ROOT
from . import observations_log as L
from .money import q2

CONFIG = ROOT / "config" / "pulse.json"


def parse(product):
    """'CA720 BUD-PEK 2027-02-14 19:35' -> flight, route, origin, destination, date, time (None if not a flight product)."""
    p = product.split()
    if len(p) < 3 or "-" not in p[1] or len(p[2]) != 10 or p[2][4] != "-":
        return None
    route = p[1].split("-")
    return {"flight": p[0], "route": p[1], "origin": route[0], "destination": route[-1], "date": p[2],
            "time": p[3] if len(p) > 3 else None, "cabin": "PE" if len(p) > 4 and p[4] == "PE" else None}   # ' PE' = Premium Economy product


def priced(o):
    return o.get("currency") == "USD" and o.get("price") not in (None, "NO_SERVICE")


def unavailable(o):
    return o.get("verification_status") == "PRICE_UNAVAILABLE"


def _t(o):
    return datetime.fromisoformat(o["observed_at"])


def _pct(new, old):
    return q2((new - old) / old * 100) if old else None


def intraday(obs, product, provider, day=None):
    rows = sorted((o for o in obs if o["product"] == product and o["provider"] == provider), key=lambda o: o["observed_at"])
    day = day or (rows[-1]["observed_at"][:10] if rows else None)
    rows = [o for o in rows if o["observed_at"][:10] == day]
    pts = [{"at": o["observed_at"][11:16], "usd": Decimal(o["price"])} for o in rows if priced(o)]
    out = {"product": product, "provider": provider, "day": day, "readings": pts,
           "unavailable": [o["observed_at"][11:16] for o in rows if unavailable(o)]}
    if len(pts) >= 2:
        first, last, vals = pts[0]["usd"], pts[-1]["usd"], [p["usd"] for p in pts]
        out.update(open=first, last=last, low=min(vals), high=max(vals), change=last - first, change_pct=_pct(last, first))
    return out


def spread(obs, family, reference_date, provider, days=5):
    """Per observation day: last priced reading per departure date, and the reference date's premium over each other date."""
    by_day = {}
    for o in sorted(obs, key=lambda o: o["observed_at"]):
        f = parse(o["product"])
        if not f or o["provider"] != provider or f["cabin"] or f"{f['flight']} {f['route']} {f['time']}" != family:
            continue
        d = by_day.setdefault(o["observed_at"][:10], {"prices": {}, "unavailable": set()})
        if priced(o):
            d["prices"][f["date"]] = Decimal(o["price"])
            d["unavailable"].discard(f["date"])
        elif unavailable(o):                                     # latest reading of that date had no price
            d["unavailable"].add(f["date"])
    out = []
    for day in sorted(by_day)[-days:]:
        d = by_day[day]
        ref = d["prices"].get(reference_date)
        others = [{"date": k, "usd": v, "reference_premium": (ref - v) if ref is not None else None,
                   "reference_premium_pct": _pct(ref, v) if ref is not None else None,
                   "latest_unavailable": k in d["unavailable"]}
                  for k, v in sorted(d["prices"].items()) if k != reference_date]
        out.append({"day": day, "reference_usd": ref, "reference_latest_unavailable": reference_date in d["unavailable"],
                    "dates": others, "unavailable": sorted(d["unavailable"] - set(d["prices"]))})
    return out


def quality(obs, preferred, provider, window_min=30, sweeps=5):
    """Quality premium per sweep in which the preferred flight was read with a price."""
    f = parse(preferred)
    pool = [o for o in obs if o["provider"] == provider and priced(o)]
    out = []
    for p in sorted((o for o in pool if o["product"] == preferred), key=lambda o: o["observed_at"])[-sweeps:]:
        t = _t(p)
        alts = {}
        for o in pool:
            g = parse(o["product"])
            if (o["product"] == preferred or not g or g["origin"] != f["origin"] or g["destination"] != f["destination"]
                    or g["date"] != f["date"] or g["cabin"] != f["cabin"] or abs((_t(o) - t).total_seconds()) > window_min * 60):
                continue
            alts[o["product"]] = Decimal(o["price"])             # last reading in the window wins
        best = min(alts.items(), key=lambda kv: kv[1]) if alts else None
        price = Decimal(p["price"])
        out.append({"at": p["observed_at"], "preferred_usd": price, "cheapest_alternative": best[0] if best else None,
                    "alternative_usd": best[1] if best else None, "premium": price - best[1] if best else None,
                    "premium_pct": _pct(price, best[1]) if best else None, "alternatives": len(alts)})
    return out


def build(obs=None, cfg=None):
    obs = L.read() if obs is None else obs
    cfg = cfg or json.loads(CONFIG.read_text(encoding="utf-8"))
    win = cfg.get("sweep_window_min", 30)
    pairs = {q["segment"]: q for q in cfg.get("quality_pairs", [])}
    segs = []
    for s in cfg["segments"]:
        prov = s.get("spread_provider") or "Google Flights"
        providers = sorted({o["provider"] for o in obs if o["product"] == s["focus"]})
        q = pairs.get(s["id"])
        segs.append({
            "id": s["id"], "label": s["label"], "reference_date": s["reference_date"], "focus": s["focus"], "payer": s.get("payer"),
            "status": s.get("status", "active"), "superseded_by": s.get("superseded_by"),
            "intraday": [r for r in (intraday(obs, s["focus"], pv) for pv in providers) if r["readings"] or r["unavailable"]],
            "spread": {"family": s["spread_family"], "provider": prov,
                       "days": spread(obs, s["spread_family"], s["reference_date"], prov)} if s.get("spread_family") else None,
            "quality": {"preferred": q["preferred"], "provider": q["provider"], "why": q.get("why", []),
                        "sweeps": quality(obs, q["preferred"], q["provider"], win)} if q else None,
        })
    return {"segments": segs, "basis": "observations log (USD); PRICE_UNAVAILABLE readings are listed, never counted as zero",
            "observations": len(obs)}
