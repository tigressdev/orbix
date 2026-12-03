"""Data contracts: enums, field specs (type, unit, nullability, origin, rule) and a small validator.

Records are plain dicts (the codebase style). `CONTRACTS[name][field] = (type, unit, nullable, origin, rule)`.
Types: str, int, decimal (string-encoded Decimal in JSON), datetime_tz (ISO-8601 with offset), date, bool, enum:<NAME>, list, object.
"""
import re
from datetime import datetime

INFO_CLASS = ("VERIFIED", "USER_CONFIRMED", "OBSERVED", "INFERRED", "ESTIMATED", "UNKNOWN")
EVIDENCE_STAGES = ("SEARCH_CARD", "FARE_SELECTION", "BAGGAGE_SELECTION", "BUNDLE_SELECTION", "PRE_CHECKOUT",
                   "CHECKOUT_CONFIRMED", "BOOKED", "PAYMENT_SETTLED")
STAGE_RANK = {s: i for i, s in enumerate(EVIDENCE_STAGES)}
EQUIVALENCE = ("EXACT_MATCH", "FUNCTIONALLY_EQUIVALENT", "PARTIAL_MATCH", "NOT_COMPARABLE", "INSUFFICIENT_EVIDENCE")
QUALITY_FLAGS = ("INCOMPLETE_PAGE", "PREMIUM_FARE_CONTAMINATION", "CURRENCY_AMBIGUITY", "STALE_QUOTE", "OUTLIER_SUSPECTED",
                 "BAGGAGE_UNKNOWN", "FARE_NOT_COMPARABLE", "CHECKOUT_UNVERIFIED", "DATE_MISMATCH", "SOURCE_CONFLICT",
                 "PAYMENT_UNVERIFIED", "SOURCE_AVAILABILITY_CONFLICT", "POTENTIALLY_STALE_INVENTORY", "RESULTS_LOADED_UNCONFIRMED",
                 "CURRENCY_HEADER_MISSING", "CURRENCY_RECOVERED", "CURRENCY_INFERRED", "HISTORICAL_FX_ESTIMATED", "CURRENCY_UNRESOLVED",
                 "SUPERSEDED_BY_SAME_DAY_REREAD", "LOT_INSUFFICIENT", "LOT_BALANCE_UNKNOWN")
REGIMES = ("NEW_HISTORICAL_LOW", "NEAR_HISTORICAL_LOW", "PROMOTIONAL_WINDOW", "PRICE_RECOVERY", "RAPID_INCREASE", "RAPID_DECREASE",
           "PRICE_REVERSAL", "OPPORTUNITY_DECAY", "STABLE", "STALE", "INSUFFICIENT_DATA")
SIGNALS = ("BUY_CANDIDATE", "REVIEW_NOW", "WATCH", "WAIT_WITH_DEADLINE", "PRICE_TOO_HIGH", "INVALID_QUOTE", "NOT_COMPARABLE",
           "INSUFFICIENT_EVIDENCE")
POS_CAUSES = ("FX_CONVERSION", "POS_DIFFERENCE", "ACCOUNT_PROMOTION", "MEMBERSHIP", "TAX_DIFFERENCE", "INVENTORY_CHANGE",
              "PAYMENT_METHOD", "UNKNOWN")
CASHBACK_STATUS = ("PENDING", "CONFIRMED", "REJECTED", "EXPIRED")
FARE_COMPONENTS = ("base_fare", "taxes", "carrier_charges", "airport_charges", "booking_fee", "payment_fee", "fx_fee", "baggage_fee",
                   "seat_selection", "priority_boarding", "membership_discount", "membership_cost", "coupon", "cashback")
ENUMS = {"INFO_CLASS": INFO_CLASS, "EVIDENCE_STAGES": EVIDENCE_STAGES, "EQUIVALENCE": EQUIVALENCE, "QUALITY_FLAGS": QUALITY_FLAGS,
         "REGIMES": REGIMES, "SIGNALS": SIGNALS, "POS_CAUSES": POS_CAUSES, "CASHBACK_STATUS": CASHBACK_STATUS,
         "FARE_COMPONENTS": FARE_COMPONENTS}

_S = "source"
CONTRACTS = {
    "evidence_reference": {
        "evidence_id": ("str", None, False, "derived", "sha1 prefix, unique"),
        "kind": ("str", None, False, _S, "quote_file_line|user_report|screenshot|ticket|statement"),
        "path": ("str", None, True, _S, "repo-relative path when on disk"),
        "line": ("int", None, True, _S, ">=1"),
        "sha256": ("str", None, True, "derived", "hash of the source file"),
        "captured_at": ("datetime_tz", None, False, _S, "ISO-8601 with offset"),
        "info_class": ("enum:INFO_CLASS", None, False, "derived", ""),
        "url": ("str", None, True, _S, "never contains personal data"),
    },
    "price_observation": {
        "obs_id": ("str", None, False, "derived", "dedupe key: sha1(series, captured_day, flight, price, currency)"),
        "series_key": ("str", None, False, "derived", "ORIGIN_AIRPORT>DEST_CITY@YYYY-MM-DD"),
        "origin": ("str", "IATA", False, _S, "3 letters"),
        "destination": ("str", "IATA", False, _S, "3 letters"),
        "dest_city": ("str", None, False, _S, ""),
        "flight_date": ("date", None, False, _S, "local departure date"),
        "dep_local": ("str", "HH:MM local", False, _S, ""),
        "arr_local": ("str", "HH:MM local", False, _S, ""),
        "plus_days": ("int", "days", False, _S, ">=0"),
        "price": ("decimal", "currency", False, _S, ">0"),
        "currency": ("str", "ISO-4217", False, "derived", "display currency as read"),
        "currency_source": ("str", None, False, "derived", "header|comment|default"),
        "price_usd": ("decimal", "USD", True, "derived", "price / per_usd(day); None if rate unknown"),
        "stops": ("int", None, False, _S, ">=0"),
        "duration_min": ("int", "minutes", False, _S, ">0"),
        "carriers": ("str", None, True, _S, ""),
        "baggage": ("object", None, False, _S, "carry_on/checked: included|not_included|fee|unknown"),
        "source": ("str", None, False, _S, "google_flights|booking|expedia|trip.com|kiwi|airline_direct|..."),
        "point_of_sale": ("str", None, False, _S, "e.g. BR (gl=br)"),
        "evidence_stage": ("enum:EVIDENCE_STAGES", None, False, "derived", ""),
        "captured_at": ("datetime_tz", None, False, _S, "file day at 12:00 local when no time"),
        "quality_flags": ("list", None, False, "derived", "subset of QUALITY_FLAGS"),
        "reliable": ("bool", None, False, "derived", "False if any blocking flag"),
        "evidence": ("object", None, False, "derived", "evidence_reference"),
    },
    "flight_quote": {
        "quote_id": ("str", None, False, "derived", ""),
        "marketing_carrier": ("str", None, True, _S, ""), "operating_carrier": ("str", None, True, _S, ""),
        "flight_numbers": ("list", None, True, _S, "never inferred"),
        "segments": ("list", None, False, _S, "origin,destination,dep_local,arr_local per segment"),
        "cabin": ("str", None, True, _S, ""), "fare_family": ("str", None, True, _S, "Basic|Smart|Go|..."),
        "booking_class": ("str", None, True, _S, "RBD; NEVER inferred from price"),
        "fare_basis": ("str", None, True, _S, "NEVER inferred from price"),
        "ticket_type": ("str", None, True, _S, "single|protected_connection|self_transfer"),
        "issuing_agency": ("str", None, True, _S, ""),
        "passengers": ("int", None, False, _S, ">=1"),
        "components": ("list", None, False, _S, "fare_component[]"),
        "baggage_options": ("list", None, False, _S, "baggage_option[]"),
        "refundable": ("bool", None, True, _S, ""), "change_rules": ("str", None, True, _S, ""),
        "membership_required": ("str", None, True, _S, "program id when price is member-only"),
        "display_currency": ("str", "ISO-4217", False, _S, ""), "settlement_currency": ("str", "ISO-4217", True, _S, "None=unknown"),
        "merchant_country": ("str", None, True, _S, "where the card is charged; drives IOF"),
        "evidence_stage": ("enum:EVIDENCE_STAGES", None, False, _S, ""),
        "availability": ("str", None, True, _S, "available|no_flights|unknown"),
    },
    "fare_component": {
        "kind": ("enum:FARE_COMPONENTS", None, False, _S, ""),
        "amount": ("decimal", "currency", True, _S, "None = UNKNOWN (never 0)"),
        "currency": ("str", "ISO-4217", False, _S, ""),
        "status": ("str", None, False, _S, "included|known|unknown|not_applicable"),
    },
    "baggage_option": {
        "kind": ("str", None, False, _S, "personal|cabin|checked"),
        "pieces": ("int", None, False, _S, ">=1"), "kg": ("decimal", "kg", True, _S, "per piece"),
        "dimensions_cm": ("str", None, True, _S, ""),
        "included": ("bool", None, False, _S, ""),
        "price": ("decimal", "currency", True, _S, "incremental price; None = unknown"),
        "currency": ("str", "ISO-4217", False, _S, ""),
        "per_segment": ("bool", None, True, _S, ""),
        "recheck_required": ("bool", None, True, _S, "self-transfer"),
    },
    "hotel_quote": {
        "hotel_id": ("str", None, False, _S, ""), "name": ("str", None, False, _S, ""), "city": ("str", None, False, _S, ""),
        "lat": ("decimal", "deg", True, _S, ""), "lon": ("decimal", "deg", True, _S, ""),
        "stars": ("int", None, True, _S, "1-5"), "rating": ("decimal", "/10", True, _S, ""), "reviews": ("int", None, True, _S, ""),
        "room_type": ("str", None, True, _S, ""), "occupancy": ("int", "persons", False, _S, ""),
        "check_in": ("date", None, False, _S, ""), "check_out": ("date", None, False, _S, "> check_in"),
        "nights": ("int", None, False, "derived", "check_out - check_in"),
        "breakfast": ("bool", None, True, _S, ""), "free_cancellation": ("bool", None, True, _S, "as advertised"),
        "prepayment": ("bool", None, True, _S, ""), "city_tax": ("decimal", "currency", True, _S, "None=unknown"),
        "deposit": ("decimal", "currency", True, _S, ""), "total": ("decimal", "currency", True, _S, ""),
        "currency": ("str", "ISO-4217", False, _S, ""), "evidence_stage": ("enum:EVIDENCE_STAGES", None, False, _S, ""),
    },
    "package_quote": {
        "package_id": ("str", None, False, _S, ""), "source": ("str", None, False, _S, ""),
        "flight": ("object", None, False, _S, "flight_quote subset"), "hotel": ("object", None, False, _S, "hotel_quote subset"),
        "passengers": ("int", None, False, _S, ""), "rooms": ("int", None, False, _S, ""),
        "total": ("decimal", "currency", False, _S, ""), "currency": ("str", "ISO-4217", False, _S, ""),
        "advertised_standalone": ("decimal", "currency", True, _S, "platform claim, not verified"),
        "observed_at": ("datetime_tz", None, False, _S, ""), "evidence_stage": ("enum:EVIDENCE_STAGES", None, False, _S, ""),
    },
    "fx_quote": {
        "fx_id": ("str", None, False, "derived", ""), "provider": ("str", None, False, _S, "revolut|arq|wise|bradesco|ecb|cbr"),
        "observed_at": ("datetime_tz", None, False, _S, ""), "sell": ("str", "ISO-4217", False, _S, ""), "buy": ("str", "ISO-4217", False, _S, ""),
        "sell_amount": ("decimal", "sell ccy", True, _S, ""), "buy_amount": ("decimal", "buy ccy", True, _S, ""),
        "nominal_rate": ("decimal", "sell per buy", True, _S, ""), "fees": ("decimal", "sell ccy", True, _S, "None=unknown"),
        "iof": ("decimal", "BRL", True, _S, ""), "vet": ("decimal", "BRL per unit", True, "derived", "total debited / received"),
        "status": ("str", None, False, _S, "quote|executed|statement"), "info_class": ("enum:INFO_CLASS", None, False, _S, ""),
    },
    "payment_policy": {
        "policy_id": ("str", None, False, _S, ""), "method": ("str", None, False, _S, ""),
        "valid_from": ("date", None, True, _S, ""), "valid_until": ("date", None, True, _S, ""),
        "parameter": ("str", None, False, _S, ""), "value": ("decimal", None, True, _S, "None=unknown"),
        "unit": ("str", None, False, _S, ""), "info_class": ("enum:INFO_CLASS", None, False, _S, ""),
        "evidence": ("str", None, False, _S, ""),
    },
    "opportunity_event": {
        "event_id": ("str", None, False, "derived", ""), "series_key": ("str", None, False, "derived", ""),
        "kind": ("str", None, False, "derived", "DISCOVERED|LOST|REAPPEARED|NEW_LOW|DECAY"),
        "at": ("date", None, False, "derived", "capture day"), "price_usd": ("decimal", "USD", False, "derived", ""),
        "reference_usd": ("decimal", "USD", True, "derived", ""),
    },
    "itinerary_candidate": {
        "itinerary_id": ("str", None, False, "derived", ""), "segments": ("list", None, False, "derived", ""),
        "flight_total_brl": ("decimal", "BRL", True, "derived", ""), "baggage_total_brl": ("decimal", "BRL", True, "derived", "None=unknown"),
        "accommodation_total_brl": ("decimal", "BRL", True, "derived", "ESTIMATED"), "total_cost_brl": ("decimal", "BRL", True, "derived", "None if any unknown"),
        "known_cost_brl": ("decimal", "BRL", False, "derived", "lower bound, known parts only"),
        "duration_h": ("decimal", "hours", False, "derived", ""), "connection_risk": ("decimal", "0..1", False, "derived", ""),
        "tourism_value": ("decimal", "0..10", False, "config", "user preference score (ESTIMATED)"),
        "unresolved_constraints": ("list", None, False, "derived", ""),
    },
    "scan_execution": {
        "run_id": ("str", None, False, "derived", ""), "started_at": ("datetime_tz", None, False, "derived", ""),
        "mode": ("str", None, False, "config", "wide|focused|conditional"), "searches_planned": ("int", None, False, "derived", ""),
        "searches_done": ("int", None, False, "derived", ""), "blocked_sources": ("list", None, False, "derived", ""),
        "checkpoint": ("str", None, True, "derived", ""),
    },
}


def _is_type(v, t):
    if t == "str":
        return isinstance(v, str)
    if t == "int":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "bool":
        return isinstance(v, bool)
    if t == "decimal":
        try:
            from decimal import Decimal
            Decimal(str(v))
            return not isinstance(v, float)            # binary floats are rejected for money
        except Exception:  # noqa: BLE001
            return False
    if t == "date":
        return isinstance(v, str) and re.fullmatch(r"\d{4}-\d\d-\d\d", v) is not None
    if t == "datetime_tz":
        try:
            return datetime.fromisoformat(v).tzinfo is not None
        except Exception:  # noqa: BLE001
            return False
    if t == "list":
        return isinstance(v, list)
    if t == "object":
        return isinstance(v, dict)
    if t.startswith("enum:"):
        return v in ENUMS[t[5:]]
    return True


def validate(name, rec, partial=False):
    """-> list of error strings ([] = valid). partial=True skips missing fields."""
    errs = []
    for f, (t, _unit, nullable, _origin, _rule) in CONTRACTS[name].items():
        if f not in rec:
            if not partial and not nullable:
                errs.append(f"{name}.{f}: missing")
            continue
        v = rec[f]
        if v is None:
            if not nullable:
                errs.append(f"{name}.{f}: null not allowed")
            continue
        if not _is_type(v, t):
            errs.append(f"{name}.{f}: expected {t}, got {v!r}")
    return errs


def as_json_schema():
    """Contracts as a JSON document (artifact 09)."""
    from . import SCHEMA_VERSION
    return {"schema_version": SCHEMA_VERSION, "enums": {k: list(v) for k, v in ENUMS.items()},
            "contracts": {n: {f: {"type": t, "unit": u, "nullable": nl, "origin": o, "rule": r} for f, (t, u, nl, o, r) in spec.items()}
                          for n, spec in CONTRACTS.items()}}
