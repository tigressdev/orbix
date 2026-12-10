"""Active tracking derived from the manifest, excluded-destination guard and links to the historical price data.

`active_flight_jobs` replaces the legacy `stages[]` grid as the ACTIVE scheduled search list (trip.py run/plan/urls and the fare
collector queue). Legacy stages stay in config/trip.json for the route-graph engines and as history; stages touching an excluded
destination are disabled by the migration (see migrate.py). `audit_active` proves no excluded destination is searched."""
import json
from pathlib import Path

from . import manifest as M
from .pricing import classify, convert

ROOT = M.ROOT


def _group(codes, airports):
    """['SHA','PVG'] -> ['PVG,SHA'] grouped per city (one Google Flights search covers all airports of a city)."""
    by = {}
    for c in codes:
        by.setdefault(airports[c]["city"] if c in airports else c, []).append(c)
    return [",".join(sorted(v)) for v in by.values()]


def active_flight_jobs(m, airports):
    from ..planner import Job, merge_jobs
    jobs = []
    for f in m.get("flight_tracking", []):
        if f.get("track") is False:
            continue
        for o in _group(f["origin"], airports):
            for dst in _group(f["destination"], airports):
                if M.is_excluded(m, o, dst, airports=airports):
                    continue
                for day in M.leg_dates(f):
                    jobs.append(Job(o, dst, day, f["id"], M.PRIORITY.get(f.get("priority"), 3)))
    return merge_jobs(jobs)


def tracked_city_pairs(m, airports):
    pairs = set()
    for j in active_flight_jobs(m, airports):
        pairs.add((airports[j.origin.split(",")[0]]["city"], airports[j.destination.split(",")[0]]["city"]))
    return pairs


def drop_excluded_jobs(m, jobs, airports):
    return [j for j in jobs if not M.is_excluded(m, j.origin, j.destination, airports=airports)]


def history(m, path=None, rates=None, fresh_days=None):
    """Price history per tracked leg from the append-only observation log (read only). Every point keeps its provider and time;
    old points are labelled historical_reference so they are never shown as live availability."""
    from ..intel import observations_log as L
    rows = L.read(path or L.LOG)
    fresh_days = fresh_days or (m.get("monitoring") or {}).get("observation_fresh_days", 7)
    out = {}
    sources = [(lg["id"], lg) for lg in M.legs(m)]
    sources += [(f"{s['id']}~{s['product']}", s) for s in m.get("superseded_acquisitions", [])]   # history only (CA720 since 2026-12-10)
    for key, lg in sources:
        prefixes = lg.get("history_products") or []
        if not prefixes:
            continue
        pts = []
        for o in rows:
            if not any(o["product"].startswith(p) for p in prefixes):
                continue
            try:
                price = float(o["price"])
            except (TypeError, ValueError):
                continue                                         # NO_SERVICE / non-numeric markers stay in the log, not in the series
            usd = convert(o["price"], o["currency"], "USD", rates, str(o["observed_at"])[:10]) if rates else None
            pts.append({"observed_at": o["observed_at"], "provider": o["provider"], "product": o["product"], "price": price,
                        "currency": o["currency"], "usd": round(float(usd), 2) if usd is not None else None,
                        "fare_family": o.get("fare_family"), "checkout_stage": o.get("checkout_stage"),
                        "kind": classify({"kind": "observed", "observed_at": o["observed_at"]}, fresh_days=fresh_days)})
        pts.sort(key=lambda p: p["observed_at"])
        out[key] = {"products": prefixes, "points": pts, "count": len(pts), "superseded": "~" in key}
    return out


def audit_active(cfg, m, conn=None):
    """Every active scheduled-search source, checked for excluded destinations. -> {ok, violations, sources}."""
    from .. import planner
    ap = cfg["airports"]
    violations, sources = [], {}

    def chk(src, items):
        sources[src] = len(items)
        for it in items:
            if M.is_excluded(m, *it, airports=ap):
                violations.append({"source": src, "item": list(it)})

    chk("planner.active_jobs", [(j.origin, j.destination) for j in planner.active_jobs(cfg)])
    chk("planner.expand (legacy route graph)", [(j.origin, j.destination) for j in planner.expand(cfg)])
    chk("constraints.required_cities+wishlist", [(c,) for c in cfg["constraints"].get("required_cities", []) + cfg.get("wishlist", [])])
    pulse = ROOT / "config" / "pulse.json"
    if pulse.exists():
        chk("config/pulse.json", [(s["origin"], s["destination"]) for s in json.loads(pulse.read_text(encoding="utf-8"))["segments"]])
    chk("manifest.rail_tracking", [(t["origin"], t["destination"]) for t in m.get("rail_tracking", [])])
    chk("manifest.hotels", [(h["city"],) for h in M.hotels(m)])
    if conn is not None:
        import sys
        sys.path.insert(0, str(ROOT / "tools"))
        import fare_collector as FC                       # noqa: E402
        q = FC.build_queue(cfg, conn, corridors=False)
        chk("tools/fare_collector queue", [(j["origin_city"], j["dest_city"]) for j in q])
    wf = ROOT / ".github" / "workflows"
    for f in sorted(wf.glob("*.yml")) if wf.exists() else []:
        text = f.read_text(encoding="utf-8").upper()
        hits = [t for t in M.excluded_tokens(m) if len(t) >= 3 and f" {t}" in text]
        sources[f".github/workflows/{f.name}"] = 1
        violations += [{"source": f".github/workflows/{f.name}", "item": [h]} for h in hits]
    return {"ok": not violations, "violations": violations, "sources": sources, "excluded": sorted(M.excluded_tokens(m))}
