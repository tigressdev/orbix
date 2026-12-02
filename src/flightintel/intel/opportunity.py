"""Opportunity intelligence: per-series metrics, regime classification, decision signals and opportunity memory.

A series is one route x flight date (block origin airport > destination city @ date); one point per capture day = the cheapest
reliable card that day. Descriptive statistics only: no forecast is produced (TEST 19); see `forecast_allowed`.

Thresholds (THRESHOLDS, overridable) and their rationale
  stable_pct 3      : the existing trends.py treats <3% moves as noise; with $1-4 jitter on $100-700 fares this is ~1-4 USD.
  rapid_pct 15      : a one-reading move >=15% is outside the noise band seen in 36 reliable series (median |move| ~2%).
  near_low_pct 5    : within 5% of the reliable minimum counts as "near" the low.
  decay_pct 15      : latest >=15% above the reliable minimum = the opportunity has materially decayed.
  reversal_abs_usd 20 / reversal_pct 10 : same bar as the 2026-11-30 delta report (>= USD 20) plus a relative floor.
  promo_pct 20      : >=20% below the median of earlier readings = a window that is open now (not a causal claim).
  stale_days 7      : project rule (quotes expire in 7 days).
"""
from datetime import date as Date
from statistics import median

from .contracts import STAGE_RANK
from .money import D, div, q2, sub

THRESHOLDS = {"stable_pct": D(3), "rapid_pct": D(15), "near_low_pct": D(5), "decay_pct": D(15), "reversal_abs_usd": D(20),
              "reversal_pct": D(10), "promo_pct": D(20), "stale_days": 7, "fresh_days": 1, "min_obs": 2, "min_obs_forecast": 30}


def freshness(last_day, as_of, th=THRESHOLDS):
    age = (Date.fromisoformat(as_of) - Date.fromisoformat(last_day)).days
    label = "FRESH" if age <= th["fresh_days"] else "RECENT" if age <= 3 else "AGING" if age <= th["stale_days"] else "STALE"
    return age, label


def metrics(points, as_of, th=THRESHOLDS):
    """points: [(capture_day, price)] for ONE series, reliable only, any currency (consistent). -> metrics dict."""
    pts = sorted((d, D(p)) for d, p in points)
    n = len(pts)
    m = {"observation_count": n}
    if not n:
        return m
    prices = [p for _, p in pts]
    first_d, first_p = pts[0]
    last_d, last_p = pts[-1]
    mn = min(prices)
    mn_day = next(d for d, p in pts if p == mn)
    mx = max(prices)
    age, fresh = freshness(last_d, as_of, th)
    span = max(1, (Date.fromisoformat(last_d) - Date.fromisoformat(first_d)).days)
    m.update({"first_reliable_day": first_d, "first_reliable_price": first_p, "latest_day": last_d, "latest_price": last_p,
              "historical_min": mn, "historical_min_day": mn_day, "historical_max": mx,
              "rolling_min_3": min(prices[-3:]), "rolling_median_3": D(median(prices[-3:])), "median_all": D(median(prices)),
              "historical_delta": last_p - first_p, "historical_delta_pct": div(last_p - first_p, first_p),
              "opportunity_decay": last_p - mn, "opportunity_decay_pct": div(last_p - mn, mn),
              "recovery_from_peak": mx - last_p, "price_age_days": age, "freshness": fresh,
              "observation_density_per_week": q2(D(n) * 7 / D(span)) if n > 1 else None,
              "historical_rank": sorted(prices).index(last_p) + 1})
    if n >= 2:
        prev_d, prev_p = pts[-2]
        m.update({"previous_day": prev_d, "previous_price": prev_p, "latest_delta": last_p - prev_p,
                  "latest_delta_pct": div(last_p - prev_p, prev_p)})
    return m


def classify(m, th=THRESHOLDS):
    """-> (primary_regime, [all regimes]). Multiple regimes can hold; primary follows the priority below."""
    n = m.get("observation_count", 0)
    if n == 0:
        return "INSUFFICIENT_DATA", ["INSUFFICIENT_DATA"]
    if m["freshness"] == "STALE":
        return "STALE", ["STALE"] + (["INSUFFICIENT_DATA"] if n < th["min_obs"] else [])
    if n < th["min_obs"]:
        return "INSUFFICIENT_DATA", ["INSUFFICIENT_DATA"]
    r = []
    ld, ldp = m["latest_delta"], m["latest_delta_pct"] * 100
    prior_move = m["previous_price"] - m["first_reliable_price"]
    if n >= 3 and prior_move * ld < 0 and abs(ld) >= th["reversal_abs_usd"] and abs(ldp) >= th["reversal_pct"]:
        r.append("PRICE_REVERSAL")
    if m["latest_price"] < min_excluding_last(m) * (1 - th["stable_pct"] / 100):
        r.append("NEW_HISTORICAL_LOW")
    elif m["opportunity_decay_pct"] * 100 <= th["near_low_pct"]:
        r.append("NEAR_HISTORICAL_LOW")
    if m["opportunity_decay_pct"] * 100 >= th["decay_pct"]:
        r.append("OPPORTUNITY_DECAY")
    if ldp >= th["rapid_pct"]:
        r.append("RAPID_INCREASE")
    elif ldp <= -th["rapid_pct"]:
        r.append("RAPID_DECREASE")
    if m.get("_median_before_last") and m["latest_price"] <= m["_median_before_last"] * (1 - th["promo_pct"] / 100):
        r.append("PROMOTIONAL_WINDOW")
    if m["recovery_from_peak"] > 0 and m["latest_price"] < m["historical_max"] * (1 - th["rapid_pct"] / 100) and "NEW_HISTORICAL_LOW" not in r \
            and "NEAR_HISTORICAL_LOW" not in r:
        r.append("PRICE_RECOVERY")
    if not r:   # moderate move (between stable and rapid): rising away from the low = decay; falling back from a peak = recovery
        r.append("STABLE" if abs(ldp) < th["stable_pct"] else "OPPORTUNITY_DECAY" if ld > 0 else "PRICE_RECOVERY")
    order = ("PRICE_REVERSAL", "OPPORTUNITY_DECAY", "NEW_HISTORICAL_LOW", "PROMOTIONAL_WINDOW", "RAPID_INCREASE", "RAPID_DECREASE",
             "NEAR_HISTORICAL_LOW", "PRICE_RECOVERY", "STABLE")
    r = sorted(set(r), key=order.index)
    return r[0], r


def min_excluding_last(m):
    return m["_min_before_last"] if m.get("_min_before_last") is not None else m["historical_min"]


def enrich(points, as_of, th=THRESHOLDS):
    m = metrics(points, as_of, th)
    pts = sorted((d, D(p)) for d, p in points)
    if len(pts) >= 2:
        before = [p for _, p in pts[:-1]]
        m["_min_before_last"] = min(before)
        m["_median_before_last"] = D(median(before))
    m["regime"], m["regimes"] = classify(m, th)
    return m


def confidence(m, evidence_stage="SEARCH_CARD", flags=(), payment_feasible=None, th=THRESHOLDS):
    """0..1 score + label. Data confidence (count, freshness) x checkout confidence (stage) x penalties (flags, payment)."""
    n = m.get("observation_count", 0)
    data = min(D(1), D(n) / D(4)) * {"FRESH": D(1), "RECENT": D("0.85"), "AGING": D("0.6"), "STALE": D("0.3")}.get(m.get("freshness"), D("0.3"))
    stage = D(STAGE_RANK.get(evidence_stage, 0) + 1) / D(6)
    stage = min(stage, D(1))
    pen = D(1)
    for f in flags:
        pen *= {"SOURCE_AVAILABILITY_CONFLICT": D("0.4"), "POTENTIALLY_STALE_INVENTORY": D("0.6"), "SOURCE_CONFLICT": D("0.6"),
                "BAGGAGE_UNKNOWN": D("0.85"), "CURRENCY_AMBIGUITY": D("0.5"), "OUTLIER_SUSPECTED": D("0.6"), "FARE_NOT_COMPARABLE": D("0.5")}.get(f, D(1))
    if payment_feasible is None:
        pen *= D("0.9")
    elif payment_feasible is False:
        pen *= D(0)
    score = (data * D("0.5") + stage * D("0.5")) * pen
    label = "HIGH" if score >= D("0.75") else "MEDIUM" if score >= D("0.45") else "LOW"
    return q2(score), label


def signal(m, evidence_stage="SEARCH_CARD", baggage_known=False, total_cost_known=False, payment_feasible=None, flags=(),
           target_price=None, comparable=True, th=THRESHOLDS):
    """Decision-support signal (never an action). BUY_CANDIDATE needs: stage >= PRE_CHECKOUT, baggage + total known, payment
    feasible, fresh, attractive regime, no availability conflict."""
    if not comparable:
        return "NOT_COMPARABLE", "fare not comparable after normalization"
    if m.get("observation_count", 0) == 0:
        return "INVALID_QUOTE", "no reliable observation"
    if m["regime"] == "STALE":
        return "WATCH", f"last reading {m['price_age_days']} days old: refresh before deciding"
    if m["regime"] == "INSUFFICIENT_DATA":
        return "INSUFFICIENT_EVIDENCE", "single reading: no baseline"
    attractive = set(m["regimes"]) & {"NEW_HISTORICAL_LOW", "NEAR_HISTORICAL_LOW", "PROMOTIONAL_WINDOW"}
    if "SOURCE_AVAILABILITY_CONFLICT" in flags:
        return "REVIEW_NOW" if attractive else "WATCH", "aggregator shows a price the airline does not confirm"
    if attractive and STAGE_RANK.get(evidence_stage, 0) >= STAGE_RANK["PRE_CHECKOUT"] and baggage_known and total_cost_known \
            and payment_feasible is True and m["freshness"] in ("FRESH", "RECENT"):
        return "BUY_CANDIDATE", "attractive, verified at checkout, baggage/total/payment known"
    if attractive:
        missing = [x for x, ok in (("checkout evidence", STAGE_RANK.get(evidence_stage, 0) >= STAGE_RANK["PRE_CHECKOUT"]),
                                   ("baggage", baggage_known), ("total cost", total_cost_known), ("payment feasibility", payment_feasible is True)) if not ok]
        return "REVIEW_NOW", "attractive; still missing: " + ", ".join(missing) if missing else "attractive"
    if target_price is not None and m["latest_price"] > D(target_price):
        return "PRICE_TOO_HIGH", f"latest {m['latest_price']} above target {target_price}"
    if set(m["regimes"]) & {"OPPORTUNITY_DECAY", "PRICE_REVERSAL", "RAPID_INCREASE"}:
        return "WAIT_WITH_DEADLINE", f"decayed {q2(m['opportunity_decay_pct'] * 100)}% from reliable min {m['historical_min']} ({m['historical_min_day']})"
    return "WATCH", m["regime"]


def memory(points, th=THRESHOLDS, tol_pct=None):
    """Opportunity memory: best reliable price, discovery, window duration, losses and reappearances.
    A reading within `tol_pct` (default near_low_pct) of the best price counts as 'the opportunity is open'."""
    pts = sorted((d, D(p)) for d, p in points)
    if not pts:
        return {}
    tol = (tol_pct if tol_pct is not None else th["near_low_pct"]) / 100
    events, open_, best, window = [], False, None, []
    for d, p in pts:
        if best is None or p < best * (1 - th["stable_pct"] / 100):
            events.append({"kind": "NEW_LOW" if best is not None else "DISCOVERED", "at": d, "price": p, "reference": best})
            best, open_ = p, True
            window = [d]
            continue
        best = min(best, p)
        is_open = p <= best * (1 + tol)
        if open_ and not is_open:
            events.append({"kind": "LOST", "at": d, "price": p, "reference": best})
        elif not open_ and is_open:
            events.append({"kind": "REAPPEARED", "at": d, "price": p, "reference": best})
            window = [d]
        if is_open:
            window.append(d)
        open_ = is_open
    best_day = next(d for d, p in pts if p == min(x for _, x in pts))
    last_open = window[-1] if window else best_day
    return {"best_price": min(p for _, p in pts), "best_day": best_day, "currently_open": open_,
            "window_days_observed": (Date.fromisoformat(last_open) - Date.fromisoformat(window[0])).days if window else 0,
            "reappearances": sum(e["kind"] == "REAPPEARED" for e in events), "losses": sum(e["kind"] == "LOST" for e in events),
            "events": events, "last_day": pts[-1][0], "last_price": pts[-1][1],
            "decay": sub(pts[-1][1], min(p for _, p in pts))}


def forecast_allowed(n_obs, th=THRESHOLDS):
    """No price prediction until a series has enough history AND a backtested model exists (none does today)."""
    if n_obs < th["min_obs_forecast"]:
        return False, f"{n_obs} observations < {th['min_obs_forecast']}; no validated model (see 44_KNOWN_LIMITATIONS)"
    return False, "no backtested model registered"


def campaign_period(day):
    """Calendar label for a capture day (descriptive only; never used as a cause)."""
    d = Date.fromisoformat(day)
    y = d.year
    bf = Date(y, 11, 27) if y == 2026 else None              # Black Friday 2026 = Fri 27/11
    if bf is None:
        return "OTHER"
    if d < bf:
        return "PRE_BLACK_FRIDAY"
    if d == bf:
        return "BLACK_FRIDAY"
    if d <= Date(y, 11, 29):
        return "BLACK_FRIDAY_WEEKEND"
    if d == Date(y, 11, 30):
        return "CYBER_MONDAY"
    if d < Date(y, 12, 24):
        return "POST_CYBER_MONDAY"
    if d <= Date(y, 12, 26):
        return "CHRISTMAS"
    return "NEW_YEAR"


# ---------------------------------------------------------------- product comparability (2026-11-30 phase II fix)
# A series floor is "the cheapest reliable card of the day" whatever the flight. When the reliable minimum and the latest
# reading are different products (e.g. 2 stops / 29 h vs 1 stop / 17 h), "decay from the minimum" compares fares that are not
# equivalent. This check never changes the floor; it flags the comparison and adds a same-flight track.
def flight_identity(o):
    return (o["origin"], o["destination"], o["dep_local"], o["arr_local"], o["plus_days"], o.get("carriers"), o["stops"])


def comparability(min_obs, last_obs, series_obs, max_duration_ratio=D("1.3")):
    """-> dict: comparable (bool), reasons, and the price track of the LATEST flight identity across capture days
    (cheapest reliable card of that exact flight per day). series_obs: every observation of the series."""
    reasons = []
    if flight_identity(min_obs) != flight_identity(last_obs):
        if min_obs["stops"] != last_obs["stops"]:
            reasons.append(f"minimum has {min_obs['stops']} stop(s), latest has {last_obs['stops']}")
        lo, hi = sorted((D(min_obs["duration_min"]), D(last_obs["duration_min"])))
        if hi > lo * max_duration_ratio:
            reasons.append(f"duration {min_obs['duration_min'] // 60}h vs {last_obs['duration_min'] // 60}h")
        if min_obs.get("carriers") != last_obs.get("carriers"):
            reasons.append(f"carriers '{min_obs.get('carriers')}' vs '{last_obs.get('carriers')}'")
        if not reasons:
            reasons.append("different departure/arrival times")
    ident = flight_identity(last_obs)
    track = {}
    for o in series_obs:
        if o["reliable"] and o["price_usd"] is not None and flight_identity(o) == ident:
            d = o["capture_day"]
            if d not in track or o["price_usd"] < track[d]:
                track[d] = o["price_usd"]
    same = flight_identity(min_obs) == ident
    material = any(r.startswith(("minimum has", "duration")) for r in reasons)
    return {"same_flight": same, "comparable": same or not material, "reasons": reasons,
            "latest_flight_track": sorted(track.items())}
