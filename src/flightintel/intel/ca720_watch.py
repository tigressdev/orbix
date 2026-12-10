"""CA720 BUD->PEK watch: one alert rule shared by the local browser task and the (optional) SerpApi/GitHub Actions run.

Prices are tracked in USD. Every snapshot keeps fare_family, booking_class, advertised_price and final_price apart
(final_price stays None unless a checkout total was actually seen). Alerts compare a reading with the previous reading
of the SAME provider and product, never across providers."""
import json
import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from . import observations_log as L
from .money import D, q2

# Superseded on 2026-12-10: Helen bought Turkish Airlines (F03) instead of CA720. Snapshots and alerts are disabled; the history in
# data/observations/price_observations.jsonl stays untouched and readable. `alerts()` remains a pure function for the tests.
STATUS = "historical_superseded"
SUPERSEDED_ON = "2026-12-10"


def ensure_active():
    """Raise SystemExit: CA720 is no longer an acquisition, so no billed search or alert may run for it."""
    raise SystemExit(f"CA720 watch retired on {SUPERSEDED_ON} (F03 bought on Turkish Airlines): history only, no snapshot or alert.")


PRIMARY = "2027-02-14"
CONTROLS = ("2027-02-13", "2027-02-19", "2027-02-21")
BUY_DATES = (PRIMARY, "2027-02-13")          # dates that would actually be bought (13 Feb shortens Budapest by a night)
THRESHOLDS_USD = (Decimal(600), Decimal(550), Decimal(500), Decimal(475), Decimal(450))
DROP_PCT = (Decimal(5), Decimal(10))
BRT = timezone(timedelta(hours=-3))
ROOT = Path(__file__).resolve().parents[3]
ALERT_LOG = Path(os.getenv("ORBIX_CA720_ALERT_LOG") or ROOT / "artifacts" / "audit" / "2026-12-02_procurement_intelligence" / "CA720_daily_log.md")


def product(date):
    return f"CA720 BUD-PEK {date} 19:35"


def alerts(price, prev=None):
    """Alert labels for one USD reading. prev = previous reading of the same provider+product (or None)."""
    price = D(price)
    out = [f"<= USD {t}" for t in THRESHOLDS_USD if price <= t]
    out = out[-1:]                                     # only the most attractive band reached
    if prev is not None and D(prev) > 0:
        drop = (D(prev) - price) / D(prev) * 100
        for p in sorted(DROP_PCT, reverse=True):
            if drop >= p:
                out.append(f"drop >= {p}% ({q2(drop)}%)")
                break
    return out


def last_reading(provider, prod, before=None, path=L.LOG):
    rows = [o for o in L.series(prod, path) if o["provider"] == provider and o["currency"] == "USD"
            and o["price"] not in ("NO_SERVICE", None) and (before is None or o["observed_at"] < before)]
    return rows[-1] if rows else None


def serpapi_snapshot(dates=(PRIMARY,), provider=None, now=None):
    """One SerpApi google_flights search per date (USD). Returns observation dicts for the CA720 nonstop only.
    Each call is billed by SerpApi (cache hits within 1h are free); callers cap the number of dates."""
    if provider is None:
        from ..providers.serpapi import SerpApiProvider
        provider = SerpApiProvider({"search": {"currency": "USD", "passengers": 1, "gl": "br",
                                               # documented filters (serpapi.com/google-flights-api, read 2026-12-02):
                                               # stops=1 nonstop only; show_hidden = "View more flights"; deep_search = browser-identical results
                                               "serpapi_params": {"stops": 1, "show_hidden": "true", "deep_search": "true"}}})
    now = now or datetime.now(BRT)
    rows = []
    for d in dates:
        try:
            offers = provider.search("BUD", "PEK", d)
            status = "OBSERVED"
        except Exception as e:  # noqa: BLE001  (key never echoed: provider strips the URL)
            offers, status = [], f"FAILED: {str(e)[:80]}"
        ca = [o for o in offers if o.stops == 0 and "CA720" in (o.flight_numbers or "").replace(" ", "")]
        base = dict(observed_at=now.isoformat(timespec="minutes"), provider="SerpApi google_flights", product=product(d),
                    currency="USD", collection_method="github_actions_serpapi" if os.getenv("GITHUB_ACTIONS") else "serpapi_local",
                    timestamp_precision="minute", source_evidence_type="api_json", checkout_stage="list",
                    fare_family=None, booking_class=None, final_price=None)
        if ca:
            rows.append(dict(base, price=str(min(o.price for o in ca)), advertised_price=str(min(o.price for o in ca)),
                             verification_status=status))
        else:
            rows.append(dict(base, price="NO_RESULT", advertised_price=None, verification_status=status if status != "OBSERVED" else "NO_CA720_IN_RESULTS"))
    return rows


def check_and_log(rows, path=L.LOG, alert_log=ALERT_LOG):
    """Append rows, compute alerts against the previous same-provider reading, append a section to the alert log."""
    lines = []
    for r in rows:
        if r["price"] in ("NO_RESULT", "NO_SERVICE", None):               # None = PRICE_UNAVAILABLE: logged, never a price
            lines.append(f"- {r['product']} [{r['provider']}]: sem preço ({r['verification_status']})")
            continue
        prev = last_reading(r["provider"], r["product"], before=r["observed_at"], path=path) if r["currency"] == "USD" else None
        a = alerts(r["price"], prev["price"] if prev else None) if r["currency"] == "USD" else []
        if a and not any(r["product"] == product(dd) for dd in BUY_DATES):
            a = [x for x in a if not x.startswith("<=")]              # controls (19/21 Feb) never raise a buy-band alert
        prev_txt = f"anterior {prev['price']} em {prev['observed_at']}" if prev else "sem leitura anterior"
        lines.append(f"- {r['product']} [{r['provider']}]: {r['currency']} {r['price']} ({prev_txt})" + (f" **ALERTA: {', '.join(a)}**" if a else ""))
        if a and os.getenv("ORBIX_NO_QUEUE") != "1":
            from . import investigation_queue as Q
            Q.enqueue("THRESHOLD_CROSSED" if any(x.startswith("<=") for x in a) else "SIGNIFICANT_DROP", r["product"],
                      f"{r['provider']} USD {r['price']} ({', '.join(a)})",
                      ["re-read Trip.com + Google Flights + airchina.hu within 1h", "open fare details: family, booking class, 23kg",
                       "go to the last page before payment (no purchase) and record the total"])
    added = L.append(rows, path)
    if alert_log:
        Path(alert_log).parent.mkdir(parents=True, exist_ok=True)
        with open(alert_log, "a", encoding="utf-8") as f:
            f.write(f"\n## {rows[0]['observed_at'] if rows else datetime.now(BRT).isoformat(timespec='minutes')} ({rows[0]['collection_method'] if rows else ''})\n" + "\n".join(lines) + "\n")
    return lines, added
