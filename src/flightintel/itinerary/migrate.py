"""Migration to manifest-driven tracking. Idempotent; dry run by default.

What it changes (config only):
  * config/trip.json `tracking_source` -> the manifest (active searches now come from manifest.flight_tracking)
  * legacy stages: excluded airports removed from from/to (kept in `excluded_removed`); a stage left empty is disabled
    (`enabled: false`, `disabled_reason`), never deleted
  * wishlist: excluded cities removed (kept in `_wishlist_removed`)
  * master_plan: `superseded_by` pointer (the old block stays as history)
  * config/airports.json + config/cities.json: airports/cities the manifest needs (NKG, DYG; NANJING, ZHANGJIAJIE)
What it never touches: data/observations/*.jsonl, data/quotes/*, data/*.sqlite, data/intel/*. Their SHA-256 is recorded before and
after and the migration aborts if any changed."""
import hashlib
import json
from datetime import datetime, timezone

from . import manifest as M

ROOT = M.ROOT
TRIP = ROOT / "config" / "trip.json"
AIRPORTS = ROOT / "config" / "airports.json"
CITIES = ROOT / "config" / "cities.json"
MIGRATION_ID = "2026-12-05-itinerary-manifest"
MANIFEST_REL = "config/itinerary/china_russia_2027.json"
PROTECTED = ["data/observations/price_observations.jsonl", "data/quotes.sqlite", "data/deploy/quotes.sqlite", "data/intel/reference_fx.json"]

NEW_AIRPORTS = {
    "NKG": {"city": "NANJING", "utc_offset": 8, "lat": 31.742, "lon": 118.862, "name": "Nanjing Lukou", "tz": "Asia/Shanghai"},
    "DYG": {"city": "ZHANGJIAJIE", "utc_offset": 8, "lat": 29.103, "lon": 110.443, "name": "Zhangjiajie Hehua", "tz": "Asia/Shanghai"},
}
NEW_CITIES = {
    "NANJING": {"name": "Nanjing", "country": "China", "tag": "Lantern Festival 20 Feb 2027 (itinerary manifest)", "interest": 8, "region": "Asia", "code": "NKG"},
    "ZHANGJIAJIE": {"name": "Zhangjiajie", "country": "China", "tag": "National forest park (itinerary manifest)", "interest": 8, "region": "Asia", "code": "DYG"},
}


def fingerprints(paths=PROTECTED):
    out = {}
    for rel in paths:
        p = ROOT / rel
        out[rel] = hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
    return out


def plan(trip, m, airports):
    """-> (new_trip, changes). Pure."""
    t = json.loads(json.dumps(trip))
    changes = []
    toks = M.excluded_tokens(m)
    bad = lambda code: code.upper() in toks or (code in airports and airports[code]["city"] in toks)  # noqa: E731
    if t.get("tracking_source") != MANIFEST_REL:
        t["tracking_source"] = MANIFEST_REL
        changes.append(f"tracking_source -> {MANIFEST_REL}")
    for st in t.get("stages", []):
        removed = [c for c in st.get("from", []) + st.get("to", []) if bad(c)]
        if removed:
            st["from"] = [c for c in st["from"] if not bad(c)]
            st["to"] = [c for c in st["to"] if not bad(c)]
            st["excluded_removed"] = sorted(set(st.get("excluded_removed", []) + removed))
            changes.append(f"stage {st['id']}: removed {removed}")
        if (not st.get("from") or not st.get("to")) and st.get("enabled", True):
            st["enabled"] = False
            st["disabled_reason"] = f"excluded destination ({MIGRATION_ID})"
            changes.append(f"stage {st['id']}: disabled")
    wl = t.get("wishlist") or []
    rm = [c for c in wl if c.upper() in toks]
    if rm:
        t["wishlist"] = [c for c in wl if c not in rm]
        t["_wishlist_removed"] = sorted(set(t.get("_wishlist_removed", []) + rm))
        changes.append(f"wishlist: removed {rm}")
    mp = t.get("master_plan") or {}
    if mp and mp.get("superseded_by") != MANIFEST_REL:
        mp["superseded_by"] = MANIFEST_REL
        changes.append("master_plan.superseded_by set (kept as history)")
    log = t.setdefault("migrations", [])
    if not any(x.get("id") == MIGRATION_ID for x in log):
        log.append({"id": MIGRATION_ID, "applied_at": None, "summary": "active tracking moved to the itinerary manifest; excluded: "
                    + ", ".join(m.get("excluded_destinations", []))})
        changes.append("migrations log entry")
    return t, changes


def run(apply=False):
    trip = json.loads(TRIP.read_text(encoding="utf-8"))
    airports = json.loads(AIRPORTS.read_text(encoding="utf-8"))
    cities = json.loads(CITIES.read_text(encoding="utf-8"))
    m = M.load()
    before = fingerprints()
    new_trip, changes = plan(trip, m, airports)
    add_ap = {k: v for k, v in NEW_AIRPORTS.items() if k not in airports}
    add_ct = {k: v for k, v in NEW_CITIES.items() if k not in cities}
    changes += [f"airport {k} added" for k in add_ap] + [f"city {k} added" for k in add_ct]
    if apply and changes:
        for e in new_trip.get("migrations", []):
            if e["id"] == MIGRATION_ID and not e.get("applied_at"):
                e["applied_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                e["protected_data_sha256"] = before
        TRIP.write_text(json.dumps(new_trip, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if add_ap:
            AIRPORTS.write_text(json.dumps(airports | add_ap, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if add_ct:
            CITIES.write_text(json.dumps(cities | add_ct, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    after = fingerprints()
    if before != after:
        raise RuntimeError(f"protected historical data changed during migration: {before} -> {after}")
    return {"applied": bool(apply and changes), "changes": changes, "protected_data_sha256": after}
