"""Generate the data artifacts of the 2026-11-30 phase II audit (offline, no provider call, no secrets).

    python tools/phase2_artifacts.py [--out DIR]

Hand-written .md files in the output directory are not touched; the files below are overwritten deterministically.
"""
import argparse
import csv
import hashlib
import json
import sys
import time
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from flightintel.core import load_config  # noqa: E402
from flightintel.intel import api, audit, enrich, observations, opportunity, quota  # noqa: E402

OUT = ROOT / "artifacts/audit/2026-11-30_cloud_tracking_phase_II"
FIX = ROOT / "tests/fixtures/serpapi"


def s(v):
    return f"{v:f}" if isinstance(v, Decimal) else "UNKNOWN" if v is None else "; ".join(map(s, v)) if isinstance(v, (list, tuple)) else str(v)


def write_csv(path, rows):
    cols = list(rows[0].keys()) if rows else ["empty"]
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(cols)
        for r in rows:
            w.writerow([s(r.get(c)) for c in cols])


def write_json(path, obj):
    Path(path).write_text(json.dumps(api.jsonable(obj), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def currency_recovery(obs, metas):
    rows = []
    for m in metas:
        if m["currency_source"] == "header":
            continue
        mine = [o for o in obs if o["evidence"]["path"] == m["path"]]
        rows.append({"file": m["path"], "capture_day": m["day"], "currency": m["currency"], "currency_basis": m["currency_basis"],
                     "currency_evidence": "header comment of the same file names the currency (e.g. '(BR, BRL, 1 adulto, so ida)')"
                     if m["currency_source"] == "comment" else "none: project default", "parser_version": observations.PARSER_VERSION,
                     "observations": len(mine), "fx_source": "data/fx.json (ECB reference, nearest day <= capture day)",
                     "fx_per_usd_used": sorted({o["fx_per_usd"] for o in mine if o["fx_per_usd"] is not None}),
                     "results_basis": m["results_basis"] or "UNCONFIRMED (before the 'N results returned' routine of 2026-11-11)",
                     "superseded_same_day": sum("SUPERSEDED_BY_SAME_DAY_REREAD" in o["quality_flags"] for o in mine),
                     "promoted_to_baseline": sum(o["reliable"] for o in mine),
                     "confidence_currency": "HIGH (declared by the author in the file)" if m["currency_source"] == "comment" else "LOW",
                     "rationale": "currency RECOVERED; readings stay out of the baseline because the page completeness was not confirmed "
                                  "(RESULTS_LOADED_UNCONFIRMED) and some were replaced by same-day USD re-reads; price proximity to later "
                                  "readings was NOT used as evidence"})
    return rows


def baseline_before_after(obs):
    """Before = phase I flags (comment currency -> CURRENCY_AMBIGUITY, blocking). After = phase II flags."""
    before_block = observations.BLOCKING_FLAGS | {"CURRENCY_AMBIGUITY"}
    out = {}
    for o in obs:
        k = o["series_key"]
        r = out.setdefault(k, {"series_key": k, "reliable_before": 0, "reliable_after": 0, "min_usd_before": None, "min_usd_after": None})
        legacy_flags = set(o["quality_flags"]) - {"CURRENCY_RECOVERED", "CURRENCY_HEADER_MISSING", "HISTORICAL_FX_ESTIMATED", "SUPERSEDED_BY_SAME_DAY_REREAD"}
        if o["currency_source"] != "header":
            legacy_flags.add("CURRENCY_AMBIGUITY")
        ok_before = not (legacy_flags & before_block)
        for flag, tag in ((ok_before, "before"), (o["reliable"], "after")):
            if flag and o["price_usd"] is not None:
                r[f"reliable_{tag}"] += 1
                cur = r[f"min_usd_{tag}"]
                r[f"min_usd_{tag}"] = o["price_usd"] if cur is None or o["price_usd"] < cur else cur
    rows = sorted(out.values(), key=lambda r: r["series_key"])
    for r in rows:
        r["changed"] = r["reliable_before"] != r["reliable_after"] or r["min_usd_before"] != r["min_usd_after"]
    return rows


def baggage_report():
    rows = []
    for f in sorted(FIX.glob("booking_*.json")):
        res = enrich.parse_booking_options(json.loads(f.read_text(encoding="utf-8")), "USD")
        for o in res["options"] or [{}]:
            b = o.get("baggage") or {}
            rows.append({"fixture": f.name, "status": res["status"], "seller": o.get("seller"), "price": o.get("price"), "currency": o.get("currency"),
                         "checked": b.get("checked"), "checked_kg": b.get("checked_kg"), "checked_fee": b.get("checked_fee"),
                         "meets_20kg_need": b.get("meets_need"), "evidence_stage": o.get("evidence_stage"), "flags": o.get("quality_flags") or res["flags"],
                         "validation": "IMPLEMENTED_NOT_LIVE_VALIDATED (synthetic fixture)"})
    return rows


P_ROUTES = [  # (route, class, dates per scan, why)
    ("MAD>BEIJING 16-18 Feb", "P0", 1, "largest ticket; Etihad USD 429 card read once (2026-11-30)"),
    ("MAD>BEIJING 13 Feb", "P0", 1, "fallback inside 12-14 Feb"),
    ("SHANGHAI>MOSCOW 10-13 Mar", "P0", 1, "planned China exit; stable USD 337-367"),
    ("BEIJING>MOSCOW 10-13 Mar", "P0", 1, "rising 2026-11-28 -> 11-30"),
    ("MOSCOW>MADRID 20-24 Mar (VKO>MAD single ticket)", "P0", 1, "return; flat USD 238-240"),
    ("IST>BEIJING 15-17 Feb", "P1", 1, "stopover corridor, cards stale since 11-16"),
    ("BUD>BEIJING 15-18 Feb", "P1", 1, "stopover corridor"),
    ("VIE>BEIJING 16-18 Feb", "P1", 1, "stopover corridor"),
    ("VKO>ISTANBUL 18-24 Mar", "P1", 1, "two-ticket return alternative"),
    ("IST>MADRID 18-25 Mar", "P1", 1, "two-ticket return alternative"),
    ("BEG>MADRID 18-25 Mar", "P1", 1, "two-ticket return alternative"),
    ("VKO>BELGRADE 18-24 Mar", "P1", 1, "two-ticket return alternative"),
    ("PEK>SHANGHAI late Feb", "P2", 1, "domestic; train is an alternative"),
    ("SHANGHAI>SHENZHEN Mar", "P2", 1, "domestic"),
    ("MAD>BUDAPEST 12-13 Feb", "P2", 1, "golden case A; only if stopover"),
    ("MAD>PRAGUE / VIENNA 12-15 Feb", "P2", 1, "stopover legs (Ryanair USD 39-67)"),
    ("WAW>BEIJING", "P2", 1, "stopover corridor"),
    ("PRG>BEIJING", "P2", 1, "stopover corridor"),
    ("BEG>BEIJING", "P2", 1, "stopover corridor"),
    ("SIN>MOSCOW", "P3", 1, "optional Singapore idea"),
    ("SZX>MOSCOW", "P3", 1, "optional"),
    ("SVO>BEIJING", "P3", 1, "Russia-first variant (decided against: Russia comes in March)"),
    ("PKX>MOSCOW", "P3", 1, "covered by BEIJING>MOSCOW"),
    ("TLV legs", "P3", 1, "optional"),
    ("CMN legs", "P3", 1, "optional"),
    ("China cities > MOSCOW", "P3", 1, "optional"),
]


def main(out):
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    cfg = load_config()
    obs, metas = observations.load()
    write_csv(out / "01_CURRENCY_RECOVERY_AUDIT.csv", currency_recovery(obs, metas))
    ba = baseline_before_after(obs)
    write_csv(out / "02_BASELINE_BEFORE_AFTER.csv", ba)
    write_csv(out / "14_BAGGAGE_ENRICHMENT_REPORT.csv", baggage_report())
    write_json(out / "15_PROVIDER_FIXTURE_MANIFEST.json", {"note": "All fixtures are SYNTHETIC (shaped after SerpApi docs), never imported as observations.",
                                                         "fixtures": [{"file": f"tests/fixtures/serpapi/{f.name}", "sha256": hashlib.sha256(f.read_bytes()).hexdigest()}
                                                                      for f in sorted(FIX.glob("*.json"))]})
    routes = [{"route": r, "priority_class": c, "dates_per_scan": n, "why": w} for r, c, n, w in P_ROUTES]
    scen = []
    for name, limit in (("FREE_BUDGET", 250), ("STARTER_BUDGET", 1000), ("CUSTOM_BUDGET", 500)):
        rows, tot = quota.allocate(routes, limit)
        scen.append({"scenario": name, "monthly_searches": limit, "price_usd_month": {"FREE_BUDGET": "0", "STARTER_BUDGET": "25"}.get(name, "UNKNOWN (no such plan; illustrative)"),
                     "reserve_enrichment_validation": tot["reserve_for_enrichment"], "discovery_budget": tot["discovery_budget"],
                     "discovery_planned": tot["discovery_planned"], "fits": tot["fits"], "cadence_per_week": tot["cadence"],
                     "naive_26_routes_daily": 26 * 30, "naive_fits": 26 * 30 <= limit,
                     "current_config_30_per_run_daily": 30 * 30, "current_config_fits": 30 * 30 <= limit})
        if name == "FREE_BUDGET":
            write_csv(out / "20_SCAN_PRIORITY_ALLOCATION.csv", rows)
    write_csv(out / "19_MONTHLY_BUDGET_SCENARIOS.csv", scen)
    led = quota.Ledger(250, reserve=50, daily_limit=10)
    write_json(out / "21_API_CREDIT_LEDGER.json", {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "provider": "serpapi",
                                                  "live_credentials": False, "plan_assumed": "FREE_BUDGET (not contracted by this session)", **led.summary(),
                                                  "reset_date": "UNKNOWN (Account API plan_renewal_date once a key exists)",
                                                  "semantics": quota.__doc__.strip().splitlines()[2:7]})
    opp = api.opportunities()
    ser = {x["series_key"]: x for x in opp["series"]}
    tasks = [{"task_id": "BT-001", "source": "etihad.com / Google Flights booking options", "route": "MAD>PEK", "flight_date": "2027-02-16",
              "alternate_dates": ["2027-02-17"], "passenger_count": 1, "required_baggage": "1 checked bag (>= 20 kg)",
              "expected_flight_identity": "Etihad, 1 stop AUH, ~16 h (card 2026-11-30 refresh)", "expected_currency": "USD", "target_price": "450.00",
              "validation_stage": "PRE_CHECKOUT", "maximum_steps": 25, "timeout_min": 15, "mode": "MANUAL_USER (no automation)",
              "evidence_output": ["fare family", "checked bag kg/pieces", "total", "charge currency", "merchant country", "change/refund rules"],
              "stop_conditions": ["CAPTCHA", "login", "passport/document request", "payment page", "price differs > 5%"],
              "why": "largest saving visible today (USD 124 vs 13 Feb, 303 vs 12 Feb); single reading"},
             {"task_id": "BT-002", "source": "trip.com order page + card statement", "route": "GRU-MAD-GRU (CA898/CA897)", "flight_date": "2027-02-11",
              "validation_stage": "PAYMENT_SETTLED", "mode": "MANUAL_USER", "evidence_output": ["payment breakdown", "IOF line", "service fee", "FX rate"],
              "stop_conditions": ["login required -> user only"], "why": "Air China reconciliation BRL 101.39 UNRESOLVED"}]
    write_json(out / "25_PENDING_BROWSER_TASKS.json", {"generated_at": opp["as_of"], "tasks": tasks})
    metrics = {"run_id": f"offline-{opp['as_of']}", "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "status": "NO_LIVE_CREDENTIALS",
               "pipeline_status": "SUCCESS (offline replay)", "live_collection": "NONE", "provider_calls": 0, "provider_errors": 0,
               "observations_ingested": len(obs), "observations_reliable": sum(o["reliable"] for o in obs),
               "observations_rejected": sum(not o["reliable"] for o in obs), "duplicate_count": "dedupe by obs_id at load (not counted separately)",
               "enrichment_count": 0, "baggage_known_count": sum("checked" in (o["baggage"] or {}) for o in obs), "checkout_verified_count": 0,
               "alerts_generated": 0, "alerts_sent": 0, "remaining_budget": "UNKNOWN (no key)",
               "data_freshness": {"latest_capture_day": max(m["day"] for m in metas), "manual_reads_today": sum(o["capture_day"] == opp["as_of"] for o in obs)},
               "duration_s": round(time.perf_counter() - t0, 2)}
    write_json(out / "30_CLOUD_RUN_METRICS.json", metrics)
    example_keys = ["MAD>BEIJING@2027-02-14", "PVG>MOSCOW@2027-03-12"]
    write_json(out / "37_FRONTEND_PAYLOAD_EXAMPLES.json", {"schema_version": opp["schema_version"], "generated_at": opp["as_of"], "source": "GET /api/intel/opportunities (subset)",
                                                         "series": [ser[k] for k in example_keys if k in ser]})
    t = time.perf_counter()
    res = unittest.TextTestRunner(stream=open(__import__("os").devnull, "w"), verbosity=0).run(unittest.defaultTestLoader.discover(str(ROOT / "tests")))
    write_json(out / "39_TEST_RESULTS.json", {"run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "python": sys.version.split()[0],
                                             "total": res.testsRun, "failed": len(res.failures), "errors": len(res.errors), "skipped": len(res.skipped),
                                             "xfailed": len(res.expectedFailures), "passed": res.testsRun - len(res.failures) - len(res.errors) - len(res.skipped),
                                             "duration_s": round(time.perf_counter() - t, 2), "command": "python -m unittest discover -s tests"})
    files = sorted(p for p in out.iterdir() if p.is_file() and p.name != "MANIFEST.json")
    write_json(out / "MANIFEST.json", {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                                      "files": [{"name": p.name, "bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]})
    return {"changed_series": sum(r["changed"] for r in ba), "tests": res.testsRun, "failures": len(res.failures) + len(res.errors)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(OUT))
    print(main(Path(ap.parse_args().out)))
