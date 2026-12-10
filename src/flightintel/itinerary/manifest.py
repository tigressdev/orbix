"""Canonical itinerary manifest: loading, schema mapping, stable ids and lookups.

config/itinerary/china_russia_2027.json is the user's manifest, kept byte-for-byte (schema 2.0). The ORBIX-only mapping (excluded
airport codes, which stays a leg connects, history links, known schedules, buffers, door-to-door profiles, images) lives in
china_russia_2027.repo.json. `load()` merges both into ONE internal model that the engine modules read:

  itinerary[]        stays  {id, destination, arrival, departure, nights, lat, lon, names{en,pt,ru}, travelers[], status, ...}
  anchors[]          purchased / reported-booked flights (never tracked)
  flight_tracking[]  {id, origin[], destination[], date, alternative_dates[], target_price, currency, observed_price, ...}
  rail_tracking[]    {id, date, origin, destination, reference{...}, preferred_train, preferred_train_verified, ...}
  transfers[]        local road legs
  hotels[]           one list {id, stay, checkin, checkout, payer, booking_status, amount, currency, price_kind, shared_cost, ...}

Historical price data never lives here: it stays in data/observations/price_observations.jsonl and data/quotes*.sqlite and is only
linked by product prefix (`history_products`)."""
import json
import re
from datetime import date as Date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "config" / "itinerary" / "china_russia_2027.json"

ID_RE = {"stay": r"^S\d{2}$", "flight": r"^F\d{2}$", "rail": r"^T\d{2}$", "transfer": r"^X\d{2}$", "hotel": r"^H_[A-Z]+_(\d{2}|[A-Z]+)$"}
PRIORITY = {"critical": 5, "high": 4, "medium": 3, "low": 2}
LOCALES = {"pt-BR": "pt", "ru-RU": "ru", "en": "en"}


def overlay_path(path):
    p = Path(path)
    return p.with_name(p.stem + ".repo.json")


def load_raw(path=MANIFEST):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load(path=MANIFEST, overlay=None):
    """Internal model. Schema 2.0 manifests are normalized with their .repo.json overlay; a legacy (v1) dict is returned as is."""
    raw = load_raw(path)
    if str(raw.get("schema_version", "1")).startswith("2"):
        ov = overlay if overlay is not None else (load_raw(overlay_path(path)) if overlay_path(path).exists() else {})
        return normalize(raw, ov)
    return raw


JOURNEY = MANIFEST.with_name("journey_daily.pt_ru.json")
JOURNEY_STATUSES = ("recommended", "recommended_conditional")


def load_journey(m, path=None):
    """Recommended daily agenda (PT/RU, local dates) delivered with the 2026-12-07 kit. A recommendation only: never a booking and
    never a scheduler input. Each day keeps its stay id; `text` is keyed by the internal locale (pt/ru). Raises on an unknown stay
    id, a day outside the travel period, a duplicate date or a missing translation, so the screens can trust the list."""
    p = Path(path) if path else JOURNEY
    if not p.exists():
        return []
    days = json.loads(p.read_text(encoding="utf-8"))
    sids = {s["id"] for s in m["itinerary"]}
    seen, out, seen_bookings = set(), [], set()
    for x in days:
        if x["stay_id"] not in sids:
            raise ValueError(f"journey {x['date']}: unknown stay {x['stay_id']}")
        if x["date"] in seen:
            raise ValueError(f"journey: duplicate date {x['date']}")
        if x.get("status") not in JOURNEY_STATUSES:
            raise ValueError(f"journey {x['date']}: status {x.get('status')!r}")
        if not (x.get("pt-BR") and x.get("ru-RU")):
            raise ValueError(f"journey {x['date']}: missing pt-BR or ru-RU text")
        seen.add(x["date"])
        for part in ("morning", "afternoon", "evening"):                  # editorial guide (2026-12-10): substantive PT and RU required
            if "plan" in x and not all((x["plan"].get(part) or {}).get(k) for k in ("pt-BR", "ru-RU")):
                raise ValueError(f"journey {x['date']}: {part} needs pt-BR and ru-RU")
        for b in x.get("bookings") or []:
            if not re.match(r"^B_[A-Z0-9_]+$", b.get("id") or "") or b["id"] in seen_bookings:
                raise ValueError(f"journey {x['date']}: bad or duplicate booking id {b.get('id')!r}")
            seen_bookings.add(b["id"])
        if x.get("effort") not in (None, "low", "moderate", "high"):
            raise ValueError(f"journey {x['date']}: effort {x.get('effort')!r}")
        out.append({"date": x["date"], "stay_id": x["stay_id"], "status": x["status"], "conditional": x["status"] == "recommended_conditional",
                    "text": {LOCALES[k]: x[k] for k in ("pt-BR", "ru-RU", "en") if x.get(k)}, "chapter": x.get("chapter"), "effort": x.get("effort"),
                    "plan": {k: _names(v) for k, v in (x.get("plan") or {}).items()},
                    **{k: _names(x[k]) for k in ("context", "logistics", "weather_alternative") if x.get(k)},
                    "bookings": [dict(b, label=_names(b["label"]), recommendation_only=True, confirmed=False) for b in x.get("bookings") or []],
                    "optional": [_names(o) for o in x.get("optional") or []]})
    out.sort(key=lambda x: x["date"])
    for a, b in zip(out, out[1:]):
        if (d(b["date"]) - d(a["date"])).days != 1:
            raise ValueError(f"journey: gap between {a['date']} and {b['date']}")
    return out


def exists(path=MANIFEST):
    return Path(path).exists()


def d(iso):
    return Date.fromisoformat(str(iso)[:10])


def _names(labels):
    return {LOCALES.get(k, k): v for k, v in (labels or {}).items()}


def _stay_for(stays, city, checkin):
    for s in stays:
        if s["destination"] == city and (s["arrival"] is None or s["arrival"] <= checkin) and checkin < s["departure"]:
            return s["id"]
    return None


def normalize(raw, ov):
    """Schema 2.0 manifest + repo overlay -> internal model. Pure: neither input is modified."""
    legs_ov = ov.get("legs") or {}
    stays = []
    for s in raw["itinerary"]:
        c = s.get("coordinates") or {}
        stays.append({k: v for k, v in s.items() if k not in ("labels", "coordinates")} |
                     {"lat": c.get("lat"), "lon": c.get("lon"), "coord_precision": c.get("precision"), "names": _names(s.get("labels"))})
    anchors = []
    for a in raw.get("booked_flights", []):
        o = legs_ov.get(a["id"], {}) | (ov.get("anchors") or {}).get(a["id"], {})     # a booked leg (F03 since 2026-12-10) keeps its overlay mapping
        anchors.append(a | o | {"kind": "flight", "anchor": True, "track": False, "booking_status": a.get("status"),
                                "flight": o.get("flight") or a.get("flight") or a.get("flight_reference")})
    flights = []
    for f in raw.get("flight_tracking", []):
        o = legs_ov.get(f["id"], {})
        dates = list(f.get("dates") or [])
        first = f.get("preferred_date") if f.get("preferred_date") in dates else (dates[0] if dates else None)
        ref = f.get("reference") or {}
        tp = f.get("target_price") or {}
        flights.append(f | o | {
            "date": first, "alternative_dates": [x for x in dates if x != first],
            "target_price": tp.get("amount"), "currency": tp.get("currency"),
            "observed_price": ref.get("amount"), "observed_currency": ref.get("currency"), "observed_at": ref.get("observed_at"),
            "reference_kind": ref.get("kind"), "reference_times": {k: ref[k] for k in ("departure_local", "arrival_local") if k in ref} or None,
            "priority": f.get("priority") or ov.get("default_priority", "high"),
            "track": f.get("enabled", True), "booking_status": f.get("status"), "compare_rail": f.get("compare_rail")})
    rails = []
    for t in raw.get("rail_tracking", []):
        o = legs_ov.get(t["id"], {})
        ref = t.get("reference") or {}
        rails.append(t | o | {"preferred_train": ref.get("train"), "preferred_train_verified": ref.get("confirmed") if ref.get("train") else None,
                              "booking_status": t.get("status"), "comparison_only": t.get("mode") == "comparison_only"})
    transfers = [x | legs_ov.get(x["id"], {}) | {"booking_status": x.get("status")} for x in raw.get("transfers", [])]
    transfers += [x | {"booking_status": x.get("status")} for x in ov.get("extra_transfers", [])]
    hotels = []
    for h in raw.get("hotels", []):
        p = h.get("price") or {}
        hotels.append({k: v for k, v in h.items() if k != "price"} | {
            "stay": _stay_for(stays, h["city"], h["checkin"]), "amount": p.get("amount"), "currency": p.get("currency"),
            "price_kind": p.get("kind"), "_source": "hotels"} | ({"observed_at": p["observed_at"]} if p.get("observed_at") else {}))
    fl = raw.get("financial_ledger") or {}
    rp = raw.get("rail_policy") or {}
    mon = dict(raw.get("monitoring") or {})
    mon.setdefault("observation_fresh_days", 7)
    mon.setdefault("checked_baggage_kg", 20)
    mon["payment_split"] = fl.get("split_target") or {"Helen": 0.5, "Dmitriy": 0.5}
    mon["rail_booking_window_days"] = rp.get("booking_window_days_inclusive", 15)
    events = []
    for i, e in enumerate(raw.get("events", []), 1):
        events.append({"id": f"E{i:02d}", "event": e.get("name")} | e)
    names = list(raw.get("travelers") or [])
    first_day = min([a["date"] for a in anchors] or [stays[0]["arrival"]])
    last = max([a.get("arrive_local") or a["date"] for a in anchors] or [stays[-1]["departure"]])
    return {
        "schema_version": raw.get("schema_version"), "project": raw.get("project"), "trip_id": raw["trip_id"], "version": raw["version"],
        "manifest_revision": raw.get("version"), "mode": raw.get("mode"), "itinerary_locked": raw.get("itinerary_locked"),
        "travelers": len(names), "traveler_names": names, "base_currency": raw.get("base_currency", "EUR"),
        "comparison_currencies": ["EUR", "USD", "BRL", "RUB", "CNY"], "timezone": raw.get("timezone"), "locales": raw.get("locales"),
        "travel_period": {"start": first_day, "end": str(last)[:10]},
        "excluded_destinations": list(raw.get("excluded_destinations") or []), "excluded_codes": ov.get("excluded_codes") or {},
        "policy": raw.get("policy") or {}, "anchors": anchors, "itinerary": stays, "flight_tracking": flights, "rail_tracking": rails,
        "transfers": transfers, "hotels": hotels, "fixed_experiences": events,
        "critical_constraints": ov.get("critical_constraints") or {}, "buffers": ov.get("buffers") or {},
        "mode_profiles": ov.get("mode_profiles") or {}, "waypoints": ov.get("waypoints") or {}, "assets": ov.get("assets") or {},
        "monitoring": mon, "rail_policy": rp, "financial_ledger": fl, "contingencies": raw.get("contingencies") or [],
        "map": raw.get("map") or {}, "editorial": _editorial(raw, ov), "integration": raw.get("integration") or {},
        "finance": ov.get("finance") or {},
        "superseded_acquisitions": [s | {"history_products": ((ov.get("superseded") or {}).get(s.get("product")) or {}).get("history_products") or []}
                                    for s in raw.get("superseded_acquisitions", [])],
        "revision": raw.get("revision"),
        "acquisition_policy": ov.get("acquisition_policy") or {}, "rail_stations": {k: v for k, v in (ov.get("rail_stations") or {}).items() if not k.startswith("_")},
    }


def _editorial(raw, ov):
    """Manifest editorial block; the seven ORBIX 4.0 chapters (overlay `editorial_chapters`) replace the four kit chapters."""
    ed = dict(raw.get("editorial") or {})
    if ov.get("editorial_chapters"):
        ed["kit_chapters"] = ed.get("chapters")
        ed["chapters"] = [c | {"title": _names(c.get("title")), "lede": _names(c.get("lede"))} for c in ov["editorial_chapters"]]
    return ed


def stays(m):
    return list(m["itinerary"])


def hotels(m):
    """Every hotel record. Legacy (v1) manifests split them into confirmed_hotels / planned_hotels."""
    if "hotels" in m:
        return [dict(h, _source=h.get("_source", "hotels")) for h in m["hotels"]]
    return [dict(h, _source="confirmed_hotels") for h in m.get("confirmed_hotels", [])] + \
           [dict(h, _source="planned_hotels") for h in m.get("planned_hotels", [])]


def legs(m):
    """Every transport leg with a `kind`: anchors (purchased), tracked flights, rail and local transfers."""
    out = [dict(a, kind=a.get("kind", "flight"), anchor=True) for a in m.get("anchors", [])]
    out += [dict(f, kind="flight") for f in m.get("flight_tracking", [])]
    out += [dict(t, kind="rail") for t in m.get("rail_tracking", [])]
    out += [dict(x, kind="transfer") for x in m.get("transfers", [])]
    return out


def leg_dates(leg):
    """All candidate travel dates of a leg (date, alternative dates, or an inclusive date range)."""
    if leg.get("date_range"):
        a, b = d(leg["date_range"]["start"]), d(leg["date_range"]["end"])
        return [Date.fromordinal(o).isoformat() for o in range(a.toordinal(), b.toordinal() + 1)]
    return [x for x in [leg.get("date")] + list(leg.get("alternative_dates") or []) if x]


def leg_travelers(m, leg):
    """Traveler names on a leg (manifest list) or every traveler when the leg does not say."""
    return list(leg.get("travelers") or m.get("traveler_names") or [])


def ids(m):
    """{id: (kind, record)} over stays, legs and hotels. Raises on duplicates or malformed ids (ids must stay stable)."""
    out = {}
    items = [("stay", s) for s in stays(m)] + [(lg["kind"], lg) for lg in legs(m)] + [("hotel", h) for h in hotels(m)]
    for kind, rec in items:
        i = rec.get("id")
        if not i or not re.match(ID_RE["flight" if kind == "flight" else kind], i):
            raise ValueError(f"missing or malformed {kind} id: {i!r}")
        if i in out:
            raise ValueError(f"duplicate id {i}")
        out[i] = (kind, rec)
    return out


def excluded_tokens(m):
    """Upper-case tokens (city keys and airport codes) that must never appear in active tracking."""
    toks = set()
    for name in m.get("excluded_destinations", []):
        toks.add(name.upper().replace(" ", "_"))
        toks.add(name.upper())
        toks.update(c.upper() for c in (m.get("excluded_codes") or {}).get(name, []))
    return toks


def is_excluded(m, *values, airports=None):
    """True if any value (airport code, 'PEK,PKX' group, city key or free-text station/city name) is an excluded destination."""
    toks = excluded_tokens(m)
    for v in values:
        if v is None:
            continue
        for part in str(v).replace("/", ",").split(","):
            p = part.strip().upper()
            if not p:
                continue
            if p in toks or p.replace(" ", "_") in toks:
                return True
            if airports and p in airports and airports[p]["city"] in toks:
                return True
            if any(t in p for t in toks if len(t) > 3):        # 'Chengdu East', 'Hong Kong West Kowloon'
                return True
    return False


def name(stay, lang="en"):
    return (stay.get("names") or {}).get(lang) or stay["destination"]
