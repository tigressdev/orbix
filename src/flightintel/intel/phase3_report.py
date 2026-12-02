"""Writes artifacts/audit/2026-12-01_package_intelligence/ (CSV/JSON deliverables + progress checkpoint + manifest)."""
import csv
import hashlib
import json
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from . import phase3 as P
from .money import add, mul, q2, sub

OUT = P.ROOT / "artifacts" / "audit" / "2026-12-01_package_intelligence"

PACKAGE_COLS = ["package_id", "capture_timestamp", "timestamp_precision", "source", "source_url", "origin", "destination", "departure_date",
                "arrival_date", "airline", "flight_numbers", "departure_time", "arrival_time", "stops", "connection_type", "fare_family",
                "checked_baggage_kg", "carry_on", "hotel_name", "hotel_location", "hotel_stars", "hotel_rating", "review_count", "room_type",
                "check_in", "check_out", "nights", "breakfast", "cancellation", "spa", "pool", "sauna", "package_price", "standalone_price",
                "local_taxes", "payment_currency", "display_currency", "checkout_price", "iof", "equivalent_brl", "evidence_stage",
                "evidence_reference", "freshness", "confidence", "quality_flags", "fingerprint"]


def _s(v):
    if v is None:
        return "UNKNOWN"
    if isinstance(v, Decimal):
        return str(q2(v))
    return v


def _csv(path, rows, cols=None):
    cols = cols or list(rows[0].keys())
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: _s(r.get(k)) for k in cols})


def _package_rows(flights, packages):
    rows = []
    for p in packages:
        f = flights[p["flight"]]
        rows.append({"package_id": f"TC-{P.fingerprint(p, f)}", "capture_timestamp": p["capture_date"], "timestamp_precision": "day",
                     "source": "trip.com packages/list (browser)", "source_url": "see 09_EVIDENCE_MANIFEST.json", "origin": f["origin"],
                     "destination": f["dest"], "departure_date": f["dep"][:10], "arrival_date": f["arr"][:10], "airline": f["airline"],
                     "flight_numbers": f.get("flight_numbers"), "departure_time": f["dep"][11:], "arrival_time": f["arr"][11:], "stops": f["stops"],
                     "connection_type": "none" if f["stops"] == 0 else "single ticket", "fare_family": f.get("fare_family"),
                     "checked_baggage_kg": f.get("checked_kg"), "carry_on": f.get("carry_on"), "hotel_name": p["hotel"],
                     "hotel_location": p.get("district"), "hotel_stars": p.get("stars"), "hotel_rating": p.get("rating"), "review_count": None,
                     "room_type": p["room"], "check_in": p["check_in"], "check_out": p["check_out"], "nights": P.nights(p),
                     "breakfast": p.get("breakfast"), "cancellation": "free hotel cancellation" if p.get("free_cancel") else None,
                     "spa": p.get("spa"), "pool": p.get("pool"), "sauna": None, "package_price": p["package"], "standalone_price": p.get("separate"),
                     "local_taxes": p.get("at_hotel"), "payment_currency": None, "display_currency": "BRL", "checkout_price": None, "iof": None,
                     "equivalent_brl": P.package_total(p), "evidence_stage": "LIST_PRICE", "evidence_reference": p["evidence"],
                     "freshness": "fresh (captured today)", "confidence": "medium",
                     "quality_flags": ";".join(f.get("quality_flags", []) + (["standalone = Trip.com 'booked separately' claim"] if p.get("separate") else [])),
                     "fingerprint": P.fingerprint(p, f)})
    return rows


# (product, market, channel, amount, currency, stage, at_hotel_in_same_currency, note)
CURRENCY_OBS = [
    ("PKG Iberia IB869 + Novotel 12-14/02 2n", "global en-XX", "card", "2119.78", "BRL", "PASSENGER_PAGE", "28.71", ""),
    ("PKG Iberia IB869 + Novotel 12-14/02 2n", "global en-XX", "card", "380.00", "USD", "PASSENGER_PAGE", "5.14", "flow redone in USD"),
    ("Air China CA720 BUD-PEK 13/02 (23kg)", "global en-XX", "unspecified", "2851", "BRL", "LIST_PRICE", "0", "second price 2,904"),
    ("Air China CA720 BUD-PEK 13/02 (23kg)", "global en-XX", "unspecified", "511", "USD", "LIST_PRICE", "0", "second price 521"),
    ("Air China CA720 BUD-PEK 13/02 (23kg)", "Brasil br.trip.com", "Pix", "2805.02", "BRL", "PASSENGER_PAGE", "0", ""),
    ("Air China CA720 BUD-PEK 13/02 (23kg)", "Brasil br.trip.com", "any method (card, up to 12x)", "2874", "BRL", "FARE_DIALOG", "0", "struck-through 2,989"),
]


def currency_row(product, market, channel, amount, cur, stage, at_hotel, note):
    amt, hotel = Decimal(amount), Decimal(at_hotel)
    total = amt + hotel
    if cur == "USD":
        brl_equiv = q2(total * P.REVOLUT_HIST_BRL_PER_USD)
        iof_case = brl_equiv
        feas = "SUFFICIENT" if total <= P.REVOLUT_USD_BALANCE else f"INSUFFICIENT: short USD {q2(total - P.REVOLUT_USD_BALANCE)}"
    else:
        brl_equiv, iof_case, feas = total, q2(amt * (1 + P.IOF_CARD_BRL) + hotel) if channel != "Pix" else None, "BRL card/Pix"
    return {"product": product, "market": market, "payment_channel": channel, "display_currency": cur, "announced_price": amt,
            "local_taxes_at_hotel": hotel, "checkout_price": amt if stage == "PASSENGER_PAGE" else None, "evidence_stage": stage,
            "known_iof": None, "brl_equivalent_no_iof": brl_equiv, "brl_if_iof_3_5pct_added": iof_case,
            "historical_revolut_cost_brl": brl_equiv if cur == "USD" else None, "replacement_cost": None,
            "available_currency_lot_usd": P.REVOLUT_USD_BALANCE if cur == "USD" else None, "payment_feasibility": feas,
            "notes": (note + "; " if note else "") + "IOF line not shown before payment step; cashback PENDING not applied"}


def watchlist(flights):
    wl = [
        ("IB_MAD_BUD_0212_0720", "OBSERVED", None),
        ("W6_MAD_BUD_0212_2000", "OBSERVED", None),
        ("CA_BUD_PEK_0214_1935", "OBSERVED", None),
        ("CA_BUD_PEK_0213_1935", "OBSERVED (confirmed same schedule as 14/02)", None),
    ]
    out = []
    for fid, status, _ in wl:
        f = flights[fid]
        out.append({"selected_flight": fid, "preferred_airline": f["airline"], "preferred_departure": f["dep"], "preferred_arrival": f["arr"],
                    "flight_numbers": f.get("flight_numbers"), "baggage_requirement": "23kg checked", "observed_checked_kg": f.get("checked_kg"),
                    "latest_price_brl": f.get("standalone_brl"), "latest_price_usd": f.get("standalone_usd"),
                    "package_delta_vs_wizz_brl": f.get("package_delta_vs_wizz_brl"), "status": status, "capture": "2026-12-01"})
    out[0].update({"maximum_acceptable_premium": "TO BE SET BY USER", "alternative_flight": "W6_MAD_BUD_0212_2000",
                   "relative_cost_brl": 871, "relative_cost_basis": "Iberia pkg delta +892 minus Wizz 1x20kg fare +21 (same hotel/nights)", "incremental_tourism_time_h": None,
                   "alert_rule": "notify when Iberia package total - Wizz package total (same hotel, same nights) <= user premium"})
    out += [
        {"selected_flight": "RJ_FCO_PEK_0215_1330", "status": "NOT RE-QUOTED; arrives 17/02 -> EXCEPTIONAL_ALTERNATIVE under addendum", "last_seen_brl": 1875},
        {"selected_flight": "RJ_STN_PEK_0215_1445", "status": "NOT RE-QUOTED; arrives 17/02 -> EXCEPTIONAL_ALTERNATIVE", "last_seen_brl": 1638},
        {"selected_flight": "EY_MAD_BJS_0216/0217", "status": "NOT RE-QUOTED; arrives 17/18 -> EXCEPTIONAL/OUT", "last_seen_usd": 429},
        {"selected_flight": "CZ_SHA_SVO_0312", "status": "DEPRIORITIZED by addendum (China exit 15-16/03)", "history_usd": [394, 372, 337]},
        {"selected_flight": "CZ_PVG_SVO_0316_1045", "status": "NEW P0", "latest_price_brl": 1874, "via": "WUH", "observed_checked_kg": None},
        {"selected_flight": "MU_PVG_SVO_0316_1150", "status": "NEW P0 (nonstop)", "latest_price_brl": 3500},
        {"selected_flight": "CA_PVG_SVO_0315_0930", "status": "NEW P0", "latest_price_brl": 2069, "via": "PEK"},
    ]
    return out


def build(out=OUT):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    flights, packages, meta = P.load()
    files = []

    _csv(out / "01_PACKAGE_QUOTES.csv", _package_rows(flights, packages), PACKAGE_COLS)
    fl_rows = [{"id": k, **{c: v.get(c) for c in ("airline", "origin", "dest", "dep", "arr", "dep_term", "arr_term", "stops", "via",
                "checked_kg", "standalone_brl", "standalone_brl_alt", "standalone_usd", "package_flight_component_brl", "package_delta_vs_wizz_brl",
                "evidence")}, "quality_flags": ";".join(v.get("quality_flags", [])), "capture": "2026-12-01", "evidence_stage": "LIST_PRICE"}
               for k, v in flights.items()]
    _csv(out / "02_FLIGHT_QUOTES.csv", fl_rows)

    # 03 hotel: implied hotel-only price from Trip.com "separate" minus standalone flight where the flight was quoted standalone
    hrows = []
    for p in packages:
        f = flights[p["flight"]]
        implied = sub(p.get("separate"), f.get("standalone_brl")) if f.get("standalone_brl") and p.get("separate") else None
        hrows.append({"hotel": p["hotel"], "city": f["dest"], "district": p.get("district"), "stars": p.get("stars"), "rating": p.get("rating"),
                      "room": p["room"], "check_in": p["check_in"], "check_out": p["check_out"], "nights": P.nights(p),
                      "breakfast": p.get("breakfast"), "free_cancel": p.get("free_cancel"), "pool": p.get("pool"), "spa": p.get("spa"),
                      "sauna": None, "at_hotel_brl": p.get("at_hotel"), "implied_standalone_hotel_brl": implied,
                      "implied_per_night_brl": None if implied is None else implied / P.nights(p), "basis": "derived: separate - standalone flight" if implied else ""})
    _csv(out / "03_HOTEL_QUOTES.csv", hrows)

    combos = P.double_packages(flights, packages)
    _csv(out / "04_DOUBLE_PACKAGE_ITINERARIES.csv", sorted(combos, key=lambda r: r["total_known_brl"]))

    # 05 currency/market: same product, one variable changed at a time (evidence C1). IOF never shown before the payment step.
    cur = [currency_row(*r) for r in CURRENCY_OBS]
    _csv(out / "05_CURRENCY_COMPARISON.csv", cur)

    # 06 time yield: golden case + 1-night variant
    dep14, dep13 = datetime(2027, 2, 14, 19, 35), datetime(2027, 2, 13, 19, 35)
    ib, wz = datetime(2027, 2, 12, 10, 30), datetime(2027, 2, 12, 23, 15)
    ty = []
    for label, arr, dep, n, cost in (("Iberia 07:20 + 2n Novotel, dep CA 14/02", ib, dep14, 2, Decimal(2149)),
                                     ("Wizz 20:00 +1x20kg (+21) + 2n Novotel, dep CA 14/02", wz, dep14, 2, Decimal(1274)),
                                     ("Iberia 07:20 + 1n, dep CA 13/02", ib, dep13, 1, None),
                                     ("Wizz 20:00 + 1n, dep CA 13/02", wz, dep13, 1, None)):
        r = P.time_yield(arr, dep, n, n)
        ty.append({"scenario": label, "package_a_total_brl": cost, **r})
    ih = ty[0]["usable_tourism_hours"]; wh = ty[1]["usable_tourism_hours"]
    ty[0]["incremental_cost_per_extra_hour_vs_wizz"] = P.incremental_cost_per_hour(2149, 1274, ih, wh)
    _csv(out / "06_DESTINATION_TIME_YIELD.csv", ty)

    front = P.pareto([dict(c) for c in combos])
    _csv(out / "07_PARETO_FRONTIER.csv", front)

    (out / "08_PREFERRED_FLIGHT_WATCHLIST.json").write_text(json.dumps(watchlist(flights), indent=2, default=str), encoding="utf-8")

    ev = sorted((out / "evidence").glob("*.txt"))
    from .tripcom import package_url, flights_url
    manifest_ev = {"captured": "2026-12-01", "browser": "Claude desktop built-in browser (user-visible pane)", "files": [
        {"path": f"evidence/{e.name}", "sha256": hashlib.sha256(e.read_bytes()).hexdigest()} for e in ev],
        "urls": {"A1": package_url("MAD", "BUD", "2027-02-12", "2027-02-12", "2027-02-14"),
                 "A1_spa": package_url("MAD", "BUD", "2027-02-12", "2027-02-12", "2027-02-14", filters=("seed_29", "breakfast", "spa")),
                 "A2": package_url("BUD", "BJS", "2027-02-14", "2027-02-15", "2027-02-18", filters=("seed_29", "breakfast", "spa")),
                 "A4": package_url("BUD", "BJS", "2027-02-13", "2027-02-14", "2027-02-17", filters=("seed_29", "breakfast", "spa")),
                 "A3_0213_BRL": flights_url("BUD", "BJS", "2027-02-13"), "A3_0213_USD": flights_url("BUD", "BJS", "2027-02-13", curr="USD"),
                 "A3_0214": flights_url("BUD", "BJS", "2027-02-14"), "A3_0215": flights_url("BUD", "BJS", "2027-02-15"),
                 "SHA_MOW_0315": flights_url("SHA", "MOW", "2027-03-15"), "SHA_MOW_0316": flights_url("SHA", "MOW", "2027-03-16")},
        "screenshots": "none persisted (text captures only; screenshots were transient in the pane)"}
    (out / "09_EVIDENCE_MANIFEST.json").write_text(json.dumps(manifest_ev, indent=2), encoding="utf-8")

    mig = [P.china_stay(date(2027, 2, e), date(2027, 3, x)) for e in (14, 15) for x in (15, 16)]
    pending = {"migration_matrix": mig, "tasks": [
        "Verify official China visa-free text (NIA/MFA) for Brazil: 30 days, counting rule, validity to 31/12/2028",
        "USER: on br.trip.com go to the payment step (no pay) for CA720 13/02 Pix R$2,805.02 and card R$2,874, and Iberia+Novotel package; note whether IOF is added",
        "Confirm Wizz checked-baggage kg in the 12/02 20:00 package (card shows 1x10kg only)",
        
        "Quote Iberia 07:20 + 1 night (12-13/02) package to complete the 13/02 corridor",
        "Batch B Rome / Batch C London: Royal Jordanian 15/02 arrives 17/02 = EXCEPTIONAL; re-quote only RJ departures arriving 14-15/02",
        "Batch D reverse hubs (VIE/PRG/WAW/IST) for China arrival 14-15/02",
        "Moscow -> Madrid 20-24/03 (96-168h after SVO arrival)",
        "Confirm Revolut USD balance and cashback status (user)"]}
    (out / "10_PENDING_VALIDATIONS.json").write_text(json.dumps(pending, indent=2), encoding="utf-8")

    progress = {"latest_checkpoint": datetime.now().isoformat(timespec="seconds"),
                "completed_batches": ["A (Budapest: MAD-BUD packages Iberia/Wizz 2n, BUD-PEK flights 13/14/15, Beijing 3n packages 13/14)",
                                      "E-partial (SHA/PVG-MOW 15-16/03 flights)"],
                "pending_batches": ["A-currency: BR-market package checkout (br.trip.com) + payment-step IOF (needs user)", "B Rome", "C London", "D Reverse hubs", "E Moscow-Madrid", "China domestic"],
                "successful_queries": 19, "checkout_validation": "done to passenger page: IB869+Novotel BRL/USD (global), CA720 BR Pix/card + global BRL/USD; see evidence/C1", "failed_queries": 0,
                "blocked_sources": [{"source": "trip.com seed URL", "issue": "oDate ignored for MAD-BUD (opens 1 night); fix in UI"}],
                "next_action": "python trip.py packages --hub BUD --urls  (re-run collection) ; then checkout-stage validations in 10_PENDING_VALIDATIONS.json",
                "evidence_paths": [f"evidence/{e.name}" for e in ev], "data_file": "data/packages/tripcom_2026-12-01.json"}
    (out / "ORBIX_PHASE_III_PROGRESS.json").write_text(json.dumps(progress, indent=2), encoding="utf-8")
    return {"out": out, "combos": combos, "front": front, "time_yield": ty, "migration": mig, "currency": cur}


def write_manifest(out=OUT):
    out = Path(out)
    files = [p for p in sorted(out.rglob("*")) if p.is_file() and p.name != "MANIFEST.json"]
    m = {"generated": datetime.now().isoformat(timespec="seconds"),
         "files": [{"path": p.relative_to(out).as_posix(), "bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]}
    (out / "MANIFEST.json").write_text(json.dumps(m, indent=2), encoding="utf-8")
    return m
