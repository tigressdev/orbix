"""One-off, user-authorized manifest revision 2026-12-07 -> 2026-12-10 (ORBIX 4.0 directive, Phase 1).

Helen bought Turkish Airlines through Trip.com (BUD-IST-PEK, 14 Feb 2027) instead of Air China CA720. This script:
  1. archives the 2026-12-07 manifest byte for byte (config/itinerary/archive/china_russia_2027.v3-2026-12-07.json);
  2. writes the 2026-12-10 manifest: F03 leaves flight_tracking and becomes a booked obligation with two explicit segments
     (payment approved, ticketing pending); CA720 moves to `superseded_acquisitions` (history only, never collected);
     Beijing arrives 15 Feb (4 nights); a separate unbooked obligation H_BEIJING_02 covers 15-16 Feb (BRL 219 observed, not a
     reservation); the confirmed Anjia (16-19 Feb) is untouched;
  3. updates financial_snapshot.json (mirror of financial_ledger.snapshot) with the flight obligation figures.

Nothing is invented: ticket number, booking reference, seat, settlement and the first segment's flight number stay null.
Idempotent: refuses to run when the live manifest is already 2026-12-10. Run: python scripts/manifest_v2026_12_10.py [--dry-run]"""
import copy
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ITIN = ROOT / "config" / "itinerary"
LIVE = ITIN / "china_russia_2027.json"
ARCHIVE = ITIN / "archive" / "china_russia_2027.v3-2026-12-07.json"
SNAPSHOT = ITIN / "financial_snapshot.json"
VERSION = "2026-12-10"

TURKISH = {
    "id": "F03", "origin": "BUD", "destination": "PEK", "date": "2027-02-14", "travelers": ["Helen"],
    "status": "payment_approved_ticketing_pending",
    "carrier": "Turkish Airlines", "carrier_code": "TK", "provider": "Trip.com", "traveler": "Helen", "payer": "Helen",
    "depart_local": "2027-02-14T09:10", "arrive_local": "2027-02-15T05:10",
    "segments": [
        {"seq": 1, "origin": "BUD", "destination": "IST", "flight": None, "flight_number_status": "unknown_until_verified",
         "depart_local": "2027-02-14T09:10", "arrive_local": "2027-02-14T13:25", "depart_timezone": "Europe/Budapest", "arrive_timezone": "Europe/Istanbul"},
        {"seq": 2, "origin": "IST", "destination": "PEK", "flight": "TK196", "flight_number_status": "reported",
         "depart_local": "2027-02-14T15:15", "arrive_local": "2027-02-15T05:10", "depart_timezone": "Europe/Istanbul", "arrive_timezone": "Asia/Shanghai"},
    ],
    "connection": {"airport": "IST", "minutes": 110, "overnight": False, "kind": "transit"},
    "elapsed_minutes": 780,
    "baggage": {"checked_kg": 20, "cabin_kg": 8, "personal_item_kg": 4},
    "payment": {
        "status": "approved",
        "checkout_total": {"amount": 2675.00, "currency": "BRL", "kind": "confirmed_commitment"},
        "card_authorization": {"amount": 2768.63, "currency": "BRL", "kind": "authorized_payment"},
        "authorization_difference": {"amount": 93.63, "currency": "BRL",
                                     "interpretation": "consistent with 3.5% IOF on the checkout total (2675.00 x 0.035 = 93.625); inferred, not stated by the card issuer"},
        "settlement": None, "settlement_status": "unverified",
    },
    "ticketing": {"status": "pending", "issue_deadline": "2026-12-11T17:14:00+01:00", "ticket_number": None, "booking_reference": None, "seat": None},
    "acquired_on": "2026-12-10",
    "supersedes": "CA720",
}

BEIJING_EXTRA = {
    "id": "H_BEIJING_02", "city": "Beijing", "name": None, "checkin": "2027-02-15", "checkout": "2027-02-16", "nights": 1, "guests": 1,
    "guests_basis": "minimum: Helen lands on TK196 at 05:10; add Dmitriy only if C03 confirms his arrival by 15 Feb",
    "booking_status": "undecided", "obligation": "uncovered_arrival_night", "created_by": "F03", "payer": "Helen", "payer_is_proposal": True,
    "shared_cost": False,
    "price": {"amount": 219, "currency": "BRL", "kind": "observed", "observed_at": "2026-12-10", "is_reservation": False,
              "note": "observed offer, not a reservation; property not chosen"},
    "early_arrival_note": "TK196 lands 05:10; standard check-in is later in the day (verify early check-in or day-use with the property)",
}


def migrate(raw):
    m = copy.deepcopy(raw)
    if m.get("version") == VERSION:
        raise SystemExit("manifest is already 2026-12-10")
    m["version"] = VERSION
    m["revision"] = {"from": raw["version"], "date": VERSION, "authorized_by": "Helen",
                     "authorization": "ORBIX 4.0 directive 2026-12-10 (Turkish Airlines purchase replaces CA720; Beijing arrival 15 Feb, 4 nights)",
                     "archived_previous": "config/itinerary/archive/china_russia_2027.v3-2026-12-07.json"}
    old = next(f for f in m["flight_tracking"] if f["id"] == "F03")
    m["flight_tracking"] = [f for f in m["flight_tracking"] if f["id"] != "F03"]
    m["superseded_acquisitions"] = [old | {"enabled": False, "status": "historical_superseded", "superseded_on": VERSION,
                                           "superseded_by": "F03 Turkish Airlines via Trip.com", "product": "CA720",
                                           "alerts": "disabled", "collection": "disabled", "history_preserved": True}]
    booked = [b for b in m["booked_flights"] if b["id"] != "F03"]
    i = next(k for k, b in enumerate(booked) if b["id"] == "F02") + 1
    m["booked_flights"] = booked[:i] + [copy.deepcopy(TURKISH)] + booked[i:]
    for s in m["itinerary"]:
        if s["id"] == "S02":
            s["arrival"], s["nights"] = "2027-02-15", 4
            s["arrival_is_hotel_anchor"] = False
            s["arrival_note"] = "TK196 lands PEK 05:10 on 15 Feb; Anjia (confirmed) keeps 16-19 Feb; 15-16 Feb is H_BEIJING_02"
    hotels = m["hotels"]
    j = next(k for k, h in enumerate(hotels) if h["id"] == "H_BEIJING_01")
    m["hotels"] = hotels[:j] + [copy.deepcopy(BEIJING_EXTRA)] + hotels[j:]
    for c in m["contingencies"]:
        if c["id"] == "C01":
            c["status"] = "triggered"
            c["resolution"] = "F03 (TK196) arrives 2027-02-15: night 15-16 Feb is the separate obligation H_BEIJING_02; Anjia unchanged"
        if c["id"] == "C02":
            c["status"] = "not_triggered"
            c["resolution"] = "F03 departs 2027-02-14 as planned: no Budapest extension"
    mp = m["map"]
    mp["include_transfer_waypoints"] = list(dict.fromkeys(list(mp.get("include_transfer_waypoints") or []) + ["Istanbul"]))
    mp["transit_waypoints"] = [{"name": "Istanbul", "code": "IST", "leg": "F03", "kind": "transit_connection", "overnight": False,
                                "connection_minutes": 110}]
    mon = m["monitoring"]
    mon["flight_date_requests"] = sum(len(f.get("dates") or []) for f in m["flight_tracking"])
    mon["superseded_products"] = ["CA720 BUD-PEK"]
    fl = m["financial_ledger"]
    snap = fl["snapshot"]
    snap["as_of"] = VERSION
    snap["accommodation_unchanged_since"] = "2026-12-07"
    snap["flight_obligations"] = flight_obligations()
    pj = snap["projection"]
    pj["missing"] = list(pj.get("missing") or []) + ["Beijing 15-16 Feb (H_BEIJING_02: BRL 219 observed, not booked)"]
    pj.setdefault("payer_targets", {}).setdefault("solo", []).append("H_BEIJING_02")
    return m


def flight_obligations():
    return [{"id": "F03", "payer": "Helen", "solo": True, "carrier": "Turkish Airlines", "provider": "Trip.com",
             "confirmed_commitment": {"BRL": 2675.00}, "authorized_payment": {"BRL": 2768.63}, "inferred_iof": {"BRL": 93.63, "rate_pct": 3.5},
             "settled_payment": None, "ticketing_status": "pending", "counted_once": "the authorization includes the inferred IOF; neither the IOF nor the segments are added again"}]


def main(argv):
    raw_bytes = LIVE.read_bytes()
    raw = json.loads(raw_bytes.decode("utf-8"))
    new = migrate(raw)
    text = json.dumps(new, ensure_ascii=False, indent=2) + "\n"
    snap = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    snap["as_of"] = VERSION
    snap["accommodation_unchanged_since"] = "2026-12-07"
    snap["flight_obligations"] = flight_obligations()
    snap["projection"] = new["financial_ledger"]["snapshot"]["projection"]
    if "--dry-run" in argv:
        print(f"would archive {len(raw_bytes)} bytes to {ARCHIVE.relative_to(ROOT)} and write {len(text.encode())} bytes")
        return
    if ARCHIVE.exists() and ARCHIVE.read_bytes() != raw_bytes:
        raise SystemExit(f"{ARCHIVE} exists with different content")
    shutil.copyfile(LIVE, ARCHIVE)
    LIVE.write_text(text, encoding="utf-8", newline="\n")
    SNAPSHOT.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"archived -> {ARCHIVE.relative_to(ROOT)}; wrote {LIVE.relative_to(ROOT)} ({VERSION})")


if __name__ == "__main__":
    main(sys.argv[1:])
