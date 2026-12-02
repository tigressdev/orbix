"""Bronze -> silver: every line of data/quotes/browser_quotes_*.txt becomes a price_observation with evidence and quality flags.

Bronze files are never modified. Currency resolution order: '#!currency=XXX' header (VERIFIED) > currency named in the
header comment, e.g. '(BR, BRL, ...)' (INFERRED, flag CURRENCY_AMBIGUITY) > project default BRL (flag CURRENCY_AMBIGUITY).
The 2026-11-09 files without a header are BRL: reading them as USD produced the "5-10x more expensive" anomaly in
ORBIX_PRICE_DELTAS_2026-11-30.md section 6.
"""
import hashlib
import re
from datetime import date as Date
from decimal import Decimal
from pathlib import Path

from .. import importer
from ..core import ROOT
from .money import D, div

QUOTE_DIR = ROOT / "data/quotes"
BLOCKING_FLAGS = {"CURRENCY_AMBIGUITY", "INCOMPLETE_PAGE", "PREMIUM_FARE_CONTAMINATION", "DATE_MISMATCH", "RESULTS_LOADED_UNCONFIRMED",
                  "CURRENCY_UNRESOLVED", "SUPERSEDED_BY_SAME_DAY_REREAD"}
PARSER_VERSION = "observations/2.0 (2026-11-30 phase II: currency recovery)"
# Currency basis (phase II): header '#!currency=XXX' = DECLARED_HEADER (no flag). Currency named in the file's own header comment
# ('(BR, BRL, ...)', '(mercado BR, BRL, ...)') = DECLARED_IN_COMMENT: the author stated it in the same file -> CURRENCY_HEADER_MISSING +
# CURRENCY_RECOVERED (not blocking). Nothing stated = DEFAULT -> CURRENCY_HEADER_MISSING + CURRENCY_UNRESOLVED (blocking).
# Price proximity to later readings is NEVER used as evidence of the currency. Non-USD prices converted with a dated reference rate
# also carry HISTORICAL_FX_ESTIMATED (reference rate, not the rate any seller would have used).
# A USD file that says it replaces the earlier BRL readings of the same routes/dates on the same day supersedes them (blocking).
SUPERSEDE_MARK = re.compile(r"substitui as leituras antigas \(em BRL\)", re.I)
BR_TZ = "-03:00"
ROUTINE_START = "2026-11-11"


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def file_meta(path):
    text = Path(path).read_text(encoding="utf-8")
    head = text.splitlines()[:6]
    m = re.search(r"quotes_(\d{4}-\d\d-\d\d)", Path(path).name)
    day = m.group(1) if m else None
    hdr = next((re.match(r"#!currency=([A-Z]{3})", l.strip()).group(1) for l in head if re.match(r"#!currency=([A-Z]{3})", l.strip())), None)
    if hdr:
        cur, src = hdr, "header"
    else:
        c = re.search(r"\((?:mercado )?BR,\s*([A-Z]{3})\b", " ".join(head))
        cur, src = (c.group(1), "comment") if c else ("BRL", "default")
    # "N results returned": explicit in the file (OBSERVED) or implied by the documented routine used from 2026-11-11 on
    # (docs/COLLECTION_ROUTINE.md, tools/gflights_extract.js) (INFERRED). Earlier files without the statement are unconfirmed.
    if "results returned" in text:
        basis = "explicit_in_file"
    elif day and day >= ROUTINE_START:
        basis = "documented_routine"
    else:
        basis = None
    return {"day": day, "currency": cur, "currency_source": src,
            "currency_basis": {"header": "DECLARED_HEADER", "comment": "DECLARED_IN_COMMENT"}.get(src, "DEFAULT_UNRESOLVED"),
            "supersedes_brl_same_day": bool(SUPERSEDE_MARK.search(" ".join(head))), "results_confirmed_in_file": basis is not None,
            "results_basis": basis, "sha256": sha256(path),
            "path": Path(path).relative_to(ROOT).as_posix() if Path(path).is_relative_to(ROOT) else str(path)}


def fx_per_usd(fx_rows):
    """data/fx.json rows -> {(day, ccy): per_usd} with nearest-earlier lookup."""
    tbl = {}
    for r in fx_rows:
        tbl.setdefault(r["day"], {})[r["currency"]] = D(r["per_usd"])
    def rate(ccy, day):
        if ccy == "USD":
            return D(1)
        days = sorted(d for d, v in tbl.items() if ccy in v and d <= day)
        return tbl[days[-1]][ccy] if days else None
    return rate


def load(quote_dir=QUOTE_DIR, fx_rows=None, airports=None):
    """-> (observations, files_meta). Deduplicated: identical observations (same series, capture day, flight, price, currency)
    appear once however many times the loader runs or a file repeats them (idempotency)."""
    import json
    fx_rows = fx_rows if fx_rows is not None else json.loads((ROOT / "data/fx.json").read_text(encoding="utf-8"))
    rate = fx_per_usd(fx_rows)
    obs, seen, metas = [], set(), []
    for path in sorted(Path(quote_dir).glob("browser_quotes_*.txt")):
        meta = file_meta(path)
        metas.append(meta)
        lines = Path(path).read_text(encoding="utf-8").splitlines()
        rows = importer.parse(path)
        # map parsed rows back to their line numbers (parse skips comments/blocks in order)
        data_lines = [i + 1 for i, l in enumerate(lines) if l.strip() and not l.strip().startswith(("#", "@"))]
        for (block, o, d, dep, arr, plus, price, stops, dur, airlines, via, bags), ln in zip(rows, data_lines):
            price_d = D(int(price)) if price == int(price) else D(price)
            flags = []
            if meta["currency_source"] != "header":
                flags.append("CURRENCY_HEADER_MISSING")
                flags.append("CURRENCY_RECOVERED" if meta["currency_source"] == "comment" else "CURRENCY_UNRESOLVED")
            if meta["currency"] != "USD":
                flags.append("HISTORICAL_FX_ESTIMATED")
            if not meta["results_confirmed_in_file"]:
                flags.append("RESULTS_LOADED_UNCONFIRMED")
            if "checked" not in bags:
                flags.append("BAGGAGE_UNKNOWN")
            flags.append("CHECKOUT_UNVERIFIED")
            per_usd = rate(meta["currency"], meta["day"])
            key = f"{block[0]}>{block[1]}@{block[2]}"
            oid = hashlib.sha1(f"{key}|{meta['day']}|{o}>{d}|{dep}|{arr}|{airlines}|{price_d}|{meta['currency']}".encode()).hexdigest()[:16]
            if oid in seen:
                continue
            seen.add(oid)
            obs.append({"obs_id": oid, "series_key": key, "origin": o, "destination": d, "block_origin": block[0], "dest_city": block[1],
                        "flight_date": block[2], "dep_local": dep, "arr_local": arr, "plus_days": plus, "price": price_d,
                        "currency": meta["currency"], "currency_source": meta["currency_source"],
                        "price_usd": div(price_d, per_usd), "stops": stops, "duration_min": dur, "carriers": airlines or None,
                        "via": via, "baggage": bags, "source": "google_flights", "point_of_sale": "BR (gl=br)",
                        "evidence_stage": "SEARCH_CARD", "captured_at": f"{meta['day']}T12:00:00{BR_TZ}", "capture_day": meta["day"],
                        "currency_basis": meta["currency_basis"], "parser_version": PARSER_VERSION, "fx_per_usd": per_usd,
                        "quality_flags": flags, "reliable": not (set(flags) & BLOCKING_FLAGS),
                        "evidence": {"kind": "quote_file_line", "path": meta["path"], "line": ln, "sha256": meta["sha256"],
                                     "info_class": "OBSERVED"}})
    _mark_superseded(obs, metas)
    return obs, metas


def _mark_superseded(obs, metas):
    """Same capture day, same series: a USD re-read whose file declares it replaces the BRL readings supersedes them."""
    replacing = {m["path"] for m in metas if m["supersedes_brl_same_day"]}
    covered = {(o["series_key"], o["capture_day"]) for o in obs if o["evidence"]["path"] in replacing}
    for o in obs:
        if o["currency"] != "USD" and (o["series_key"], o["capture_day"]) in covered and "SUPERSEDED_BY_SAME_DAY_REREAD" not in o["quality_flags"]:
            o["quality_flags"].append("SUPERSEDED_BY_SAME_DAY_REREAD")
            o["reliable"] = False


def daily_floor(obs, series_key=None, include_unreliable=False):
    """{series_key: {capture_day: floor observation}} - cheapest card per series and capture day."""
    out = {}
    for o in obs:
        if series_key and o["series_key"] != series_key:
            continue
        if not include_unreliable and not o["reliable"]:
            continue
        if o["price_usd"] is None:
            continue
        cur = out.setdefault(o["series_key"], {}).get(o["capture_day"])
        if cur is None or o["price_usd"] < cur["price_usd"]:
            out[o["series_key"]][o["capture_day"]] = o
    return out


def route_floor_is_not_date_price(route_floor_obs, flight_date):
    """TEST 18 helper: a route floor may only be presented for a date if an observation for THAT date exists."""
    return route_floor_obs["flight_date"] == flight_date


def days_between(a, b):
    return (Date.fromisoformat(b) - Date.fromisoformat(a)).days


Decimal  # re-export for type hints
