"""CA720 on the Air China Hungary storefront: native HUF fares, USD/EUR/BRL normalization, direct-vs-OTA spread,
Premium Economy upgrade cost and cabin quality premium. Read-only on the append-only observation log.

Rules:
  * the crossed-out price is `reference_price` (an advertised reference), never an observation of what the fare was; legacy rows
    that stored it as a price (fare_family '... (higher shown price)') are excluded from every price series;
  * the native HUF price is kept as read; USD/EUR are ECB reference conversions with the rate of the observation day (nearest earlier
    cached day) and are labelled as such; Revolut execution rates are used only if the ledger holds an HUF quote, else UNKNOWN;
  * BRL cost uses the ledger lot rates (historical) and today's reference rate (replacement), through the USD or the EUR balance;
  * unknown stays None, never zero. The USD 550 target is a USD target, so it is evaluated after normalization.
"""
import json
from datetime import datetime
from decimal import Decimal

from ..core import ROOT
from . import observations_log as L
from . import teac as T
from .money import D, q2

OFFICIAL = "Air China HU (airchina.hu)"
OTAS = ("Trip.com", "Google Flights")
TARGET_USD = Decimal(550)
CABIN_CFG = ROOT / "config" / "ca720_cabin.json"
PE = " PE"                                    # product suffix of the separately monitored Premium Economy product
ECONOMY_BASE = "Economy Standard"


def product(date, cabin="ECONOMY", time="19:35"):
    return f"CA720 BUD-PEK {date} {time}" + (PE if cabin == "PREMIUM_ECONOMY" else "")


def official_rows(read):
    """Observation dicts from a structured airchina.hu read:
    {at, date, fares:[{family, cabin, price, reference, klass, bag, change, refund, miles}],
     options:[{product, price, reference, itinerary}], no_service:[product...]}. Prices are HUF strings as displayed (no separators)."""
    base = dict(provider=OFFICIAL, currency="HUF", observed_at=read["at"], collection_method=read.get("method", "assistant_browser_read"),
                timestamp_precision=read.get("precision", "minute"), source_evidence_type=read.get("evidence", "page_text"),
                verification_status="OBSERVED", checkout_stage="list", final_price=None, storefront_language="en (HU site)", price_role="SALE")
    out = []
    for f in read.get("fares", []):
        out.append(dict(base, product=product(read["date"], f["cabin"]), fare_family=f["family"], booking_class=f.get("klass"),
                        price=str(f["price"]), reference_price=str(f["reference"]) if f.get("reference") else None, cabin=f["cabin"],
                        baggage=f.get("bag"), change_fee=f.get("change"), refund_fee=f.get("refund"), miles=f.get("miles")))
    for o in read.get("options", []):
        out.append(dict(base, product=o["product"], fare_family=o.get("family", "Economy (lowest shown; family and bag not opened)"),
                        booking_class=None, price=str(o["price"]), reference_price=str(o["reference"]) if o.get("reference") else None,
                        cabin="ECONOMY", itinerary=o.get("itinerary")))
    for p in read.get("no_service", []):
        out.append(dict(base, product=p, fare_family="no CA720 in results", booking_class=None, price="NO_SERVICE", cabin="ECONOMY",
                        checkout_stage="list_no_result", price_role="NONE"))
    return out


# ---------------------------------------------------------------- FX
def _rates(ref, day):
    days = sorted(d for d in ref if d <= day)
    return ref[days[-1]]["per_usd"] if days else None


def normalize_huf(huf, ref, day):
    """HUF -> {usd, eur, rate_day} with the ECB reference rate of that day; None fields if no rate is cached."""
    pu = _rates(ref, day)
    if huf is None or not pu or "HUF" not in pu:
        return {"usd": None, "eur": None, "huf_per_usd": None, "huf_per_eur": None}
    h = pu["HUF"]
    return {"usd": q2(huf / h), "eur": q2(huf * pu["EUR"] / h) if "EUR" in pu else None, "huf_per_usd": h,
            "huf_per_eur": q4(h / pu["EUR"]) if "EUR" in pu else None}


def q4(x):
    return x.quantize(Decimal("0.0001"))


def execution_rates(ledger):
    """Revolut HUF execution quotes recorded by the user in fx_ledger.json (pair USDHUF / EURHUF). None = UNKNOWN."""
    q = [x for x in ledger.get("fx_quotes", []) if x.get("pair") in ("USDHUF", "EURHUF")]
    return {"USDHUF": [x for x in q if x["pair"] == "USDHUF"] or None, "EURHUF": [x for x in q if x["pair"] == "EURHUF"] or None,
            "status": "RECORDED" if q else "UNKNOWN",
            "note": "no Revolut USD-to-HUF or EUR-to-HUF execution quote is recorded; ECB reference rates are used as a labelled proxy"
                    if not q else "recorded by the user; compared with the ECB reference below",
            "how_to_record": "add {at, pair: 'USDHUF'|'EURHUF', side, huf_per_usd|huf_per_eur, executed} to data/finance/fx_ledger.json fx_quotes"}


def brl_cost(usd, eur, lots, ref_today):
    """Historical (lot basis) and replacement (today's reference) BRL cost through the USD balance or the EUR balance."""
    out = {}
    pu = ref_today
    for ccy, amt in (("USD", usd), ("EUR", eur)):
        lot = lots.get(ccy)
        if amt is None or lot is None:
            out[ccy] = None
            continue
        repl = pu["BRL"] if ccy == "USD" else pu["BRL"] / pu["EUR"]
        out[ccy] = {"amount": amt, "historical_gross_brl": q2(amt * lot.gross_rate), "historical_net_brl": q2(amt * lot.net_rate),
                    "replacement_brl": q2(amt * repl), "lot_gross_rate": q4(lot.gross_rate), "replacement_rate": q4(repl),
                    "basis": "ledger lot estimate (not reconciled with Revolut)"}
    return out


# ---------------------------------------------------------------- analysis
def _is_reference(o):
    return o.get("price_role") == "REFERENCE" or "higher shown price" in (o.get("fare_family") or "")


def _sale(o):
    return (o["provider"] == OFFICIAL and o["currency"] == "HUF" and not _is_reference(o)
            and o["price"] not in (None, "NO_SERVICE") and o.get("price_role", "SALE") == "SALE")


def _t(o):
    return datetime.fromisoformat(o["observed_at"])


def _pct(new, old):
    return q2((new - old) / old * 100) if old else None


def series(obs, ref, prod, family):
    rows = sorted((o for o in obs if _sale(o) and o["product"] == prod and o["fare_family"] == family), key=lambda o: o["observed_at"])
    out, prev = [], None
    for o in rows:
        huf = D(o["price"])
        n = normalize_huf(huf, ref, o["observed_at"][:10])
        out.append({"at": o["observed_at"], "huf": huf, "reference_huf": D(o.get("reference_price")), "change_huf": huf - prev if prev is not None else None,
                    "change_pct": _pct(huf, prev) if prev is not None else None, "usd": n["usd"], "eur": n["eur"], "huf_per_usd": n["huf_per_usd"],
                    "class": o.get("booking_class")})
        prev = huf
    return out


def target_eval(huf, ref, day):
    pu = _rates(ref, day)
    if huf is None or not pu:
        return None
    h = pu["HUF"]
    usd = huf / h
    need_rate = huf / TARGET_USD
    return {"target_usd": TARGET_USD, "price_usd": q2(usd), "gap_usd": q2(usd - TARGET_USD), "gap_pct": _pct(usd, TARGET_USD),
            "met": usd <= TARGET_USD, "rate_day": day, "huf_per_usd": h,
            "target_in_huf_today": q2(TARGET_USD * h), "target_in_eur_today": q2(TARGET_USD * pu["EUR"]),
            "fare_drop_needed_huf": q2(max(Decimal(0), huf - TARGET_USD * h)), "fare_drop_needed_pct": q2(max(Decimal(0), (huf - TARGET_USD * h) / huf * 100)),
            "huf_per_usd_needed_for_same_fare": q2(need_rate), "fx_move_needed_pct": q2((need_rate / h - 1) * 100)}


def spread(obs, ref, prod, family=ECONOMY_BASE, window_min=120, limit=6):
    """Direct vs OTA, same product: each official read paired with the nearest Trip.com / Google Flights USD read within the window."""
    off = [o for o in obs if _sale(o) and o["product"] == prod and o["fare_family"] == family]
    rows = []
    for o in sorted(off, key=lambda o: o["observed_at"])[-limit:]:
        n = normalize_huf(D(o["price"]), ref, o["observed_at"][:10])
        row = {"official_at": o["observed_at"], "official_huf": D(o["price"]), "official_usd": n["usd"], "ota": []}
        for prov in OTAS:
            c = [x for x in obs if x["provider"] == prov and x["product"] == prod and x["currency"] == "USD" and x["price"] not in (None, "NO_SERVICE")
                 and abs((_t(x) - _t(o)).total_seconds()) <= window_min * 60]
            if not c or n["usd"] is None:
                row["ota"].append({"provider": prov, "usd": None, "spread_usd": None, "spread_pct": None})
                continue
            x = min(c, key=lambda x: abs((_t(x) - _t(o)).total_seconds()))
            usd = D(x["price"])
            row["ota"].append({"provider": prov, "at": x["observed_at"], "usd": usd, "spread_usd": usd - n["usd"], "spread_pct": _pct(usd, n["usd"])})
        rows.append(row)
    return rows


def upgrade(latest, ref, day, hours, lots, ref_today):
    pe = latest.get(("PREMIUM_ECONOMY", "Premium Economy Flex"))
    if not pe:
        return None
    rows = []
    for fam in ("Economy Standard", "Economy Flex", "Economy Latitude"):
        e = latest.get(("ECONOMY", fam))
        if not e:
            continue
        d = pe["huf"] - e["huf"]
        n = normalize_huf(d, ref, day)
        rows.append({"versus": fam, "economy_at": e["at"], "premium_at": pe["at"], "economy_huf": e["huf"], "premium_huf": pe["huf"], "upgrade_huf": d, "upgrade_pct": _pct(pe["huf"], e["huf"]),
                     "upgrade_usd": n["usd"], "upgrade_eur": n["eur"], "usd_per_flight_hour": q2(n["usd"] / hours) if n["usd"] is not None else None,
                     "brl": brl_cost(n["usd"], n["eur"], lots, ref_today), "premium_costs_more": d > 0})
    return rows


def departure_test(obs, ref, dates=("2027-02-14", "2027-02-15"), entry_target="2027-02-15"):
    """Cheapest official fare per departure date, CA720 availability and the day of arrival in China."""
    out = []
    for d in dates:
        sale = [o for o in obs if _sale(o) and f" {d} " in o["product"] + " " and o.get("cabin", "ECONOMY") == "ECONOMY"]
        # latest read of each product/family, then the lowest
        latest = {}
        for o in sorted(sale, key=lambda o: o["observed_at"]):
            latest[(o["product"], o["fare_family"])] = o
        ca = [o for o in latest.values() if o["product"].startswith("CA720 ")]
        other = [o for o in latest.values() if not o["product"].startswith("CA720 ")]
        no_ca = any(o["provider"] == OFFICIAL and o["product"].startswith("CA720 BUD-PEK " + d) and o["price"] == "NO_SERVICE" for o in obs)
        best = min(other, key=lambda o: D(o["price"])) if other else None
        n = normalize_huf(D(best["price"]), ref, best["observed_at"][:10]) if best else None
        ca_best = min(ca, key=lambda o: D(o["price"])) if ca else None
        arrive = None
        if best and best.get("itinerary"):
            arrive = best["itinerary"].get("arrive_date")
        out.append({"date": d, "ca720_nonstop": {"offered": bool(ca_best) and not no_ca, "huf": D(ca_best["price"]) if ca_best else None,
                                                   "family": ca_best["fare_family"] if ca_best else None},
                    "ca720_not_in_results": no_ca,
                    "cheapest_connection": {"product": best["product"], "huf": D(best["price"]), "usd": n["usd"], "itinerary": best.get("itinerary")} if best else None,
                    "arrives": arrive, "meets_entry_target": arrive == entry_target if arrive else None})
    return out


def build(obs=None, ref=None, ledger=None, cabin_cfg=None, day=None):
    from . import audit
    obs = L.read() if obs is None else obs
    ledger = ledger if ledger is not None else T.load_ledger()
    ref = ref if ref is not None else audit.reference_fx(days=(), fetch=False)
    cabin = cabin_cfg or json.loads(CABIN_CFG.read_text(encoding="utf-8"))
    sales = [o for o in obs if _sale(o)]
    day = day or (max(o["observed_at"][:10] for o in sales) if sales else None)
    if not sales or not ref:
        return {"status": "NO_DATA", "fares": [], "note": "no official Air China Hungary observations or no cached reference rates"}
    ref_today = _rates(ref, day)
    lots, _ = T.replay(ledger)
    hours = Decimal(cabin["duration_min"]) / 60
    keys = sorted({(o["product"], o["fare_family"]) for o in sales if o["product"].startswith("CA720 BUD-PEK 2027-02-14 19:35")})
    fares, latest = [], {}
    for prod, fam in keys:
        s = series(obs, ref, prod, fam)
        last = s[-1]
        cab = "PREMIUM_ECONOMY" if prod.endswith(PE) else "ECONOMY"
        latest[(cab, fam)] = {**last, "family": fam}
        raw = [o for o in sales if o["product"] == prod and o["fare_family"] == fam][-1]
        fares.append({"product": prod, "cabin": cab, "family": fam, "class": last["class"], "latest": last, "series": s,
                      "baggage": raw.get("baggage"), "change_fee": raw.get("change_fee"), "refund_fee": raw.get("refund_fee"), "miles": raw.get("miles"),
                      "advertised_reference_huf": last["reference_huf"],
                      "reference_note": "crossed-out price: an advertised reference, not an observed fare; excluded from the series",
                      "target": target_eval(last["huf"], ref, last["at"][:10]) if fam == ECONOMY_BASE and cab == "ECONOMY" else None})
    base = latest.get(("ECONOMY", ECONOMY_BASE))
    total_usd = normalize_huf(base["huf"], ref, day)["usd"] if base else None
    pe_prod = product("2027-02-14", "PREMIUM_ECONOMY")
    ups = upgrade(latest, ref, day, hours, lots, ref_today)
    std = next((u for u in ups or [] if u["versus"] == ECONOMY_BASE), None)
    flex = next((u for u in ups or [] if u["versus"] == "Economy Flex"), None)
    return {
        "status": "OK", "day": day, "fx_basis": f"ECB reference rate of {day} (Frankfurter); Revolut HUF execution rates below",
        "fx_today": {"huf_per_usd": ref_today["HUF"], "usd_per_eur": q4(1 / ref_today["EUR"]), "brl_per_usd": ref_today["BRL"]},
        "execution_rates": execution_rates(ledger), "fares": fares,
        "brl_economy_standard": brl_cost(total_usd, normalize_huf(base["huf"], ref, day)["eur"], lots, ref_today) if base else None,
        "spread": {"economy_standard": spread(obs, ref, product("2027-02-14")), "premium_economy": None,
                   "note": "OTAs sell only the Economy fare here; no Premium Economy price from Trip.com or Google Flights was read"},
        "upgrade": ups,
        "cabin_quality": {
            "cabin": "PREMIUM_ECONOMY", "product": pe_prod, "flight_hours": q2(hours),
            "price_for_upgrade": {"versus_standard": std, "versus_flex": flex},
            "benefits_gained": ["2 checked bags of 23 kg instead of 1", "miles 90% instead of 50%", "refund allowed (EUR 250) where Standard is not permitted"],
            "benefits_lost": ["change fee EUR 200 instead of EUR 150"],
            "comfort": cabin["comfort"], "verified": cabin["premium_economy"], "unverified": cabin["unverified"], "aircraft": cabin["aircraft"],
            "third_party_conflicting": cabin["third_party_conflicting"],
            "quality_premium_usd": None, "quality_premium_status": "PENDING_COMFORT_VERIFICATION",
            "note": "the upgrade price is known; what it buys in comfort is not, so no quality premium or score is assigned",
        },
        "departure_test": departure_test(obs, ref),
        "basis": "observation log; HUF native, USD/EUR ECB reference conversion, BRL from ledger lots (estimates)",
    }
