"""ORBIX Travel Intelligence layer (2026-11-30 upgrade).

Additive to the existing flight engine: nothing here changes how `flightintel.itineraries`, `trends` or the web app work.
Standard library only. Money is `decimal.Decimal`; an unknown amount is `None` and propagates (never silently zero).

Modules
  money        Decimal helpers, unknown propagation
  contracts    data contracts (schemas, enums, validation)
  fares        fare normalization, fingerprint/equivalence, baggage optimizer, bundles, membership economics
  finance      FX benchmark, IOF, historical vs replacement cost, cashback ledger, payment-route optimizer
  observations bronze -> silver loader for data/quotes/*.txt with currency detection, dedupe and quality flags
  opportunity  per-series metrics, regimes, signals, opportunity memory (reappearance)
  packages     flight + hotel package comparison
  routegraph   temporal route graph, self-transfer risk, Pareto frontier
  scanplan     uncertainty-driven scan priority and schedule
  audit        generates the audit artifacts (python trip.py intel)
"""
SCHEMA_VERSION = "1.0.0"
