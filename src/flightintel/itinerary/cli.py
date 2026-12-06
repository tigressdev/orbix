"""`python trip.py itinerary validate|audit|migrate|summary|assets|rail [samples.jsonl]`. Exit code 1 when validation has errors or the audit finds an
excluded destination in an active search, so CI can gate on it."""
import json

from ..core import ROOT, SCHEMA
from . import assets, manifest as M, migrate, rail, tracking, validate, view


def run(action, cfg, apply=False, arg=None):
    if action == "migrate":
        print(json.dumps(migrate.run(apply=apply), indent=2, ensure_ascii=False))
        return 0
    m = M.load()
    if action == "validate":
        r = validate.validate(m)
        for i in r["issues"]:
            print(f"[{i['severity']:>10}] {i['code']:<24} {','.join(i['ids']):<16} {i['message']}")
        print(json.dumps(r["counts"]), "OK" if r["ok"] else "ERRORS")
        return 0 if r["ok"] else 1
    if action == "audit":
        import sqlite3
        db = ROOT / "data" / "quotes.sqlite"
        conn = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True) if db.exists() else sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        if not db.exists():
            conn.executescript(SCHEMA)
        r = tracking.audit_active(cfg, m, conn)
        print(json.dumps(r, indent=2, ensure_ascii=False))
        return 0 if r["ok"] else 1
    if action == "assets":
        probs = assets.check(m)
        for x in probs:
            print("ASSET", x)
        print("assets OK" if not probs else f"{len(probs)} asset problem(s)")
        return 0 if not probs else 1
    if action == "rail":
        if arg:                                           # append reference samples (JSONL with the rail_policy store fields)
            from pathlib import Path
            recs = [json.loads(x) for x in Path(arg).read_text(encoding="utf-8").splitlines() if x.strip()]
            print(f"added {rail.add_samples(recs)} reference sample(s)")
        for r in rail.schedule(m):
            print(f"{r['id']} {r['date']} {r['origin']} -> {r['destination']}: {r['state']} ({r['mode']}), opens {r['opens_on']}, "
                  f"sample date {r['suggested_sample_date']}, {len(r['samples'])} sample(s)")
        return 0
    if action == "summary":
        v = view.build(m=m)
        for s in v["stays"]:
            print(f"{s['id']} {s['arrival']}..{s['departure']} {s['nights']}n {s['destination']:<12} hotels={','.join(s['hotels']) or '-'}")
        for view_name in ("actual_paid", "confirmed_commitments", "projected_shared_costs", "ownership_target"):
            lv = v["ledger"][view_name]
            print(f"ledger {view_name}: {json.dumps(lv['shared_by'])} equalization {lv['equalization']} complete={lv['complete']}")
        for d in v["decisions"]:
            print(d["priority"], ",".join(d["ids"]), d["text"])
        return 0
    raise ValueError(action)
