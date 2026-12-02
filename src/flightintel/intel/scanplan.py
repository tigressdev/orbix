"""Uncertainty-driven scan priority: spend collection effort where a new reading can change a decision.

score = 0.30*staleness + 0.25*volatility + 0.20*threshold_proximity + 0.15*trip_relevance + 0.10*thin_history   (0..1)
Collection is a manual/agent browser routine on public result pages; the schedule is deliberately polite (budgets, jitter,
backoff) and never bypasses CAPTCHA, login walls or blocks.
"""
from .money import D, q2

WEIGHTS = {"staleness": D("0.30"), "volatility": D("0.25"), "threshold": D("0.20"), "relevance": D("0.15"), "thin": D("0.10")}


def score(m, relevance, target=None):
    """m: opportunity metrics; relevance 0..1 from the stage priority in config/trip.json; target: price threshold."""
    age = m.get("price_age_days", 99)
    staleness = min(D(1), D(age) / D(7))
    vol = min(D(1), abs(m.get("latest_delta_pct") or D(0)) / D("0.30"))
    if target is not None and m.get("latest_price") is not None:
        thr = max(D(0), D(1) - abs(m["latest_price"] - D(target)) / D(target) / D("0.25"))
    else:
        thr = D(0)
    thin = D(1) if m.get("observation_count", 0) <= 1 else D("0.5") if m["observation_count"] == 2 else D(0)
    parts = {"staleness": staleness, "volatility": vol, "threshold": thr, "relevance": D(relevance), "thin": thin}
    s = sum(WEIGHTS[k] * v for k, v in parts.items())
    return q2(s), {k: q2(v) for k, v in parts.items()}


def mode(s, pinned=False):
    if pinned or s >= D("0.55"):
        return "FOCUSED"
    return "WIDE" if s >= D("0.25") else "BACKGROUND"


def relevance_for(origin_airport, dest_city, stages, airports):
    """Max stage priority (1..5 -> 0.2..1.0) of any enabled stage that contains this route."""
    best = 0
    for st in stages:
        if st.get("enabled") is False:
            continue
        tos = {airports.get(t, {}).get("city") for t in st.get("to", [])}
        if origin_airport in st.get("from", []) and dest_city in tos:
            best = max(best, st.get("priority", 1))
    return D(best) / D(5)
