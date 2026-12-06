"""Railway booking window, reference sampling and availability tracking (China Railway 12306 / Trip.com).

Opening rule (manifest rail_policy): tickets for travel day T go on sale on T - 14 calendar days (15-day inclusive window); the
station release time is not modelled and must be verified.

Two modes per segment:
  reference_only         before the window opens. There is NO inventory for T, so an empty search is `not_yet_on_sale`, never
                         `sold_out`. Planning uses (a) the manifest reference (historical_reference) and (b) reference SAMPLES:
                         the same station pair on the nearest visible date with the same weekday (sample_date), stored with
                         sample_travel_date / target_travel_date / observed_at / provider / train / times / class / amount / currency /
                         availability_on_sample_date. A sample's availability is NEVER copied to the target date.
  availability_tracking  once the window is open. Without an observation made after the opening the state is
                         `unknown_until_verified`; `sold_out` needs an explicit "no seats" observation made after the opening.
Nothing here buys anything (rail_policy.no_automatic_purchase)."""
import json
from datetime import date as Date, datetime, timedelta, timezone
from pathlib import Path

from .manifest import ROOT

STATES = ("not_yet_on_sale", "unknown_until_verified", "on_sale", "limited", "sold_out", "departed")
SOLD_OUT_WORDS = ("sold out", "no tickets", "无票", "售罄", "unavailable", "no seats")
SAMPLES = ROOT / "data" / "rail" / "reference_samples.jsonl"
SAMPLE_FIELDS = ("sample_travel_date", "target_travel_date", "observed_at", "provider", "train_number", "departure_local", "arrival_local",
                 "class", "original_amount", "currency", "availability_on_sample_date")


def opens_on(travel_date, window_days=15):
    return Date.fromisoformat(str(travel_date)[:10]) - timedelta(days=window_days - 1)


def status(travel_date, today=None, window_days=15, observation=None):
    """{state, mode, opens_on, days_until_open, note}. `observation` = {'observed_at', 'availability': text, 'seats': int|None}
    and must be about the TARGET date (samples are never passed here)."""
    today = today or datetime.now(timezone.utc).date()
    t = Date.fromisoformat(str(travel_date)[:10])
    o = opens_on(t, window_days)
    base = {"opens_on": o.isoformat(), "days_until_open": max(0, (o - today).days), "window_days": window_days}
    if today > t:
        return base | {"state": "departed", "mode": "closed", "note": "travel date passed"}
    if today < o:
        note = "outside the booking window: no inventory exists yet; an empty result is NOT sold out"
        if observation and _says_sold_out(observation):
            note += " (an observation claimed no seats before sales opened; ignored)"
        return base | {"state": "not_yet_on_sale", "mode": "reference_only", "note": note}
    track = base | {"mode": "availability_tracking"}
    seen = (observation or {}).get("observed_at")
    if not observation or (seen and Date.fromisoformat(str(seen)[:10]) < o):
        return track | {"state": "unknown_until_verified", "note": "window open; no availability observation since the opening"}
    if _says_sold_out(observation):
        return track | {"state": "sold_out", "note": "no seats observed after sales opened"}
    seats = observation.get("seats")
    if seats is not None and seats < 10:
        return track | {"state": "limited", "note": f"{seats} seats observed"}
    return track | {"state": "on_sale", "note": "seats observed"}


def _says_sold_out(obs):
    if obs.get("seats") == 0:
        return True
    text = str(obs.get("availability") or "").lower()
    return any(w in text for w in SOLD_OUT_WORDS)


def sample_date(target, visible_through):
    """Nearest visible date with the same weekday as the target (<= visible_through, never after the target)."""
    t = Date.fromisoformat(str(target)[:10])
    v = min(Date.fromisoformat(str(visible_through)[:10]), t)
    back = (v.weekday() - t.weekday()) % 7
    return (v - timedelta(days=back)).isoformat()


def check_sample(rec):
    """Raise ValueError if a sample misses a store field, or claims to be the target date itself."""
    missing = [f for f in SAMPLE_FIELDS if f not in rec]
    if missing:
        raise ValueError(f"sample missing {missing}")
    if rec["sample_travel_date"] == rec["target_travel_date"]:
        raise ValueError("a sample of the target date is an availability observation, not a reference sample")
    return rec


def read_samples(path=SAMPLES):
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def add_samples(recs, path=SAMPLES):
    """Append-only. Every record must carry the segment `id` and all store fields."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        for r in recs:
            if not r.get("id"):
                raise ValueError("sample needs the rail segment id (T01..)")
            f.write(json.dumps(check_sample(r), ensure_ascii=False) + "\n")
    return len(recs)


def schedule(m, today=None, samples=None):
    """Window state, mode, manifest reference and reference samples of every rail segment."""
    pol = m.get("rail_policy") or {}
    w = pol.get("booking_window_days_inclusive") or (m.get("monitoring") or {}).get("rail_booking_window_days", 15)
    visible = pol.get("user_reported_visible_through")
    samples = read_samples() if samples is None else samples
    out = []
    for t in m.get("rail_tracking", []):
        st = status(t["date"], today, w, t.get("availability_observation"))
        mine = sorted((s for s in samples if s.get("id") == t["id"]), key=lambda s: s.get("observed_at") or "")
        out.append({"id": t["id"], "date": t["date"], "origin": t["origin"], "destination": t["destination"],
                    "preferred_train": t.get("preferred_train"), "preferred_train_verified": t.get("preferred_train_verified"),
                    "comparison_only": t.get("comparison_only", False), "travelers": t.get("travelers"),
                    "reference": t.get("reference"), "suggested_sample_date": sample_date(t["date"], visible) if visible else None,
                    "samples": mine, **st})
    return out
