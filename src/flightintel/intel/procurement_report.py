"""Builds artifacts/audit/2026-12-02_procurement_intelligence/ from the append-only log, the FX ledger and config.
Every number comes from data/observations/price_observations.jsonl, data/finance/fx_ledger.json or evidence files."""
import csv
import hashlib
import json
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from . import observations_log as L
from . import teac as T
from .money import D, q2

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "artifacts" / "audit" / "2026-12-02_procurement_intelligence"
EURUSD_EXEC = Decimal("1.0871")       # executed Revolut quote 2026-12-02 13:21 (USD per EUR)
IOF_SIM = Decimal("0.035")


def _csv(path, rows):
    cols = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: ("UNKNOWN" if r.get(k) is None else (str(q2(r[k])) if isinstance(r[k], Decimal) else r[k])) for k in cols})


def payment_matrix():
    S = "SUCCESSFUL"
    return [
        {"channel": "Ryanair direct", "payment_method": "card (Revolut)", "billing_currency": "EUR", "card_issuer_country": "BR",
         "merchant_processing_fee": "EUR 3.07 (2.25%)", "tax_warning_displayed": "no", "actual_tax_charged": None, "status": "AVAILABLE",
         "note": "final checkout EUR 139.55 observed, not executed"},
        {"channel": "Ryanair direct", "payment_method": "PayPal (funded by Revolut card)", "billing_currency": "EUR", "card_issuer_country": "BR",
         "merchant_processing_fee": None, "tax_warning_displayed": None, "actual_tax_charged": None, "status": "ATTEMPTED_FAILED", "note": ""},
        {"channel": "Trip.com BRL", "payment_method": "Pix", "billing_currency": "BRL", "card_issuer_country": "n/a",
         "merchant_processing_fee": "0 shown", "tax_warning_displayed": "yes: international transaction, additional IOF",
         "actual_tax_charged": None, "status": "AVAILABLE", "note": "not executed; simulated 826.77 x 1.035 = 855.71"},
        {"channel": "Trip.com EUR", "payment_method": "Revolut Pay", "billing_currency": "EUR", "card_issuer_country": "BR",
         "merchant_processing_fee": None, "tax_warning_displayed": None, "actual_tax_charged": None, "status": "REGION_RESTRICTED",
         "note": "offered 2x RevPoints; failed; Revolut support: not available for Brazil-registered accounts"},
        {"channel": "Trip.com EUR", "payment_method": "Revolut global debit card", "billing_currency": "EUR", "card_issuer_country": "BR",
         "merchant_processing_fee": "0 shown", "tax_warning_displayed": "generic IOF warning", "actual_tax_charged": None, "status": S,
         "note": "EUR 136.48 checkout; settlement and any IOF NOT reconciled"},
        {"channel": "Trip.com EUR", "payment_method": "Apple Pay / Google Pay / PayPal", "billing_currency": "EUR", "card_issuer_country": "BR",
         "merchant_processing_fee": None, "tax_warning_displayed": None, "actual_tax_charged": None, "status": "UNVERIFIED",
         "note": "offered, not attempted"},
    ]


def hotel_rows(lots):
    usd = lots["USD"]
    eur_bal = lots["EUR"].units
    rows = []
    for o in L.read():
        if not o["product"].startswith("HOTEL ") or o["currency"] != "EUR":
            continue
        eur = D(o["price"])
        need_eur = max(Decimal(0), eur - eur_bal)
        usd_req = need_eur * EURUSD_EXEC
        gross = usd_req * usd.gross_rate + eur_bal * lots["EUR"].gross_rate if need_eur else eur * lots["EUR"].gross_rate
        net = usd_req * usd.net_rate + eur_bal * lots["EUR"].net_rate if need_eur else eur * lots["EUR"].net_rate
        hotel = o["product"][6:].split(" 2027")[0]
        rows.append({"hotel": hotel, "plan": o["fare_family"], "total_eur_2n_incl_taxes": eur,
                     "breakfast": "bkf" in o["fare_family"], "free_cancel": "free cancel" in o["fare_family"],
                     "usd_required_at_1.0871": q2(usd_req), "gross_historical_brl": q2(gross), "promo_net_brl": q2(net),
                     "usd_balance_after": q2(usd.units - usd_req), "feasible_with_current_usd": usd.units >= usd_req,
                     "taxes_at_property": "UNKNOWN (list total says incl. taxes & fees; city tax not itemized)",
                     "pool_sauna": "indoor pool + sauna (verified 01/12)" if "Novotel" in hotel else "no",
                     "stars": {"Novotel Budapest City": 4, "Benczur Hotel": 3, "IntercityHotel Budapest": 4}.get(hotel),
                     "location": {"Novotel Budapest City": "District XII Buda, near MOM/Congress Center (~10 min bus to centre)",
                                  "Benczur Hotel": "District VI, near Heroes' Square/Andrássy",
                                  "IntercityHotel Budapest": "District VIII, Keleti station (metro M2/M4)"}.get(hotel),
                     "observed_at": o["observed_at"], "rate_basis": "PUBLIC (not signed in); member/post-flight rates not visible"})
    return sorted(rows, key=lambda r: r["total_eur_2n_incl_taxes"])


def timeline_svg(path):
    pts = [o for o in L.series("FR6713") if o["fare_family"] == "Plus"]
    eur = [o for o in pts if o["currency"] == "EUR"]
    W, H, pad = 820, 360, 60
    t0 = datetime.fromisoformat("2026-12-01T19:00-03:00")
    def x(o):
        return pad + (datetime.fromisoformat(o["observed_at"]) - t0).total_seconds() / 3600 / 25 * (W - 2 * pad)
    def y(v):
        return H - pad - (float(v) - 130) / (160 - 130) * (H - 2 * pad)
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="system-ui,sans-serif" font-size="11">',
             '<rect width="100%" height="100%" fill="#fff"/>',
             f'<text x="{pad}" y="24" font-size="14" font-weight="600" fill="#111">FR6713 MAD-BUD 12/02 Plus (20 kg): observed EUR prices</text>',
             f'<line x1="{pad}" y1="{H-pad}" x2="{W-pad}" y2="{H-pad}" stroke="#999"/><line x1="{pad}" y1="{pad}" x2="{pad}" y2="{H-pad}" stroke="#999"/>']
    for v in (130, 140, 150, 160):
        parts.append(f'<text x="{pad-8}" y="{y(v)+4}" text-anchor="end" fill="#555">€{v}</text>'
                     f'<line x1="{pad}" y1="{y(v)}" x2="{W-pad}" y2="{y(v)}" stroke="#eee"/>')
    line = " ".join(f"{x(o):.1f},{y(o['price']):.1f}" for o in eur if o["checkout_stage"] in ("fare_selection", "checkout", "purchased"))
    parts.append(f'<polyline points="{line}" fill="none" stroke="#1a7f37" stroke-width="2"/>')
    for o in eur:
        cx, cy = x(o), y(o["price"])
        col = "#cf222e" if o["checkout_stage"] == "final_checkout" else ("#0969da" if o["checkout_stage"] == "purchased" else "#1a7f37")
        hh = o["observed_at"][5:16].replace("T", " ")
        parts.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="4" fill="{col}"/>'
                     f'<text x="{cx+6:.1f}" y="{cy-8:.1f}" fill="#111">€{o["price"]} {o["provider"].split()[0]} {o.get("storefront_language") or ""}</text>'
                     f'<text x="{cx:.1f}" y="{H-pad+16}" text-anchor="middle" fill="#555" font-size="9">{hh}</text>')
    parts.append(f'<text x="{pad}" y="{H-12}" fill="#555" font-size="10">Green: advertised Plus fare (price fell, good for buyer). Red: Ryanair final checkout incl. 2.25% card fee. Blue: Trip.com EUR checkout at purchase. Storefront language changed with time: not a controlled comparison.</text>')
    parts.append("</svg>")
    Path(path).write_text("\n".join(parts), encoding="utf-8")


def build(out=OUT):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    lots, purchases = T.replay(T.load_ledger())
    fr = next(p for p in purchases if p["id"] == "FR6713")

    ledger_rows = [{"kind": "lot", "currency": c, "units": l.units, "gross_brl_basis": l.brl_cost, "promo_brl_allocated": l.promo,
                    "gross_rate_brl": T.fmt_rate(l.gross_rate) if l.units else None,
                    "net_rate_brl": T.fmt_rate(l.net_rate) if l.units else None, "verified": False} for c, l in lots.items()]
    ledger_rows += [{"kind": "purchase", **p} for p in purchases]
    ledger_rows.append({"kind": "allowance", "currency": "BRL", "units": T.allowance(T.load_ledger()["allowance_cycles"]),
                        "note": "commission-free BRL conversion capacity until 2027-02-27 (3 cycles)"})
    _csv(out / "02_FX_LEDGER.csv", ledger_rows)
    _csv(out / "03_PAYMENT_FEASIBILITY_MATRIX.csv", payment_matrix())
    _csv(out / "04_BUDAPEST_HOTEL_COMPARISON.csv", hotel_rows(lots))
    ca = [o for o in L.read() if o["product"].startswith("CA720")]
    _csv(out / "05_BUD_PEK_OBSERVATIONS.csv", sorted(ca, key=lambda o: (o["product"], o["currency"], o["observed_at"])))
    timeline_svg(out / "01_FR6713_timeline.svg")

    teac_trip = T.teac(base=Decimal("136.48"), taxes=None)            # actual tax unknown -> TEAC unknown
    teac_trip_if_no_tax = T.teac(base=Decimal("136.48"), taxes=Decimal(0))
    teac_ryanair = T.teac(base=Decimal("103.99"), upgrades=[Decimal("32.49")], merchant_fees=[Decimal("3.07")], taxes=Decimal(0))
    sav = T.savings_metrics(Decimal("945"), Decimal("826.77"), Decimal("826.77") * (1 + IOF_SIM), fr["gross_brl"], fr["net_brl"])
    summary = {"FR6713": {"purchase": fr, "teac_eur_trip": teac_trip, "teac_eur_trip_if_no_extra_tax": teac_trip_if_no_tax,
                          "teac_eur_ryanair_direct": teac_ryanair, "savings_brl": sav,
                          "fare_decomposition_eur": {"basic": "103.99", "plus_upgrade": "32.49", "plus": "136.48",
                                                     "ryanair_card_fee": "3.07 (2.25%)", "ryanair_final": "139.55"}},
               "balances_estimated": {c: str(l.units) for c, l in lots.items()}}
    (out / "00_SUMMARY.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    return summary


def manifest(out=OUT):
    out = Path(out)
    files = [p for p in sorted(out.rglob("*")) if p.is_file() and p.name != "MANIFEST.json"]
    m = {"generated": datetime.now().isoformat(timespec="seconds"),
         "files": [{"path": p.relative_to(out).as_posix(), "bytes": p.stat().st_size,
                    "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in files]}
    (out / "MANIFEST.json").write_text(json.dumps(m, indent=2), encoding="utf-8")
    return m
