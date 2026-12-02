"""API quota ledger and allocation (FinOps). Nothing here calls the network.

Billing semantics (SerpApi, read 2026-11-30 from https://serpapi.com/pricing and /google-flights-api):
  - only SUCCESSFUL searches count; cached (identical params within 1 h), errored and failed searches do not;
  - an empty result set still counts as 1 search;
  - the Account API (/account) is free and returns plan_searches_left / this_month_usage / plan_renewal_date;
  - whether a booking_token / departure_token follow-up counts is NOT documented: modelled as 1 search (conservative).
Plans observed: Free 250/month (50/h), Starter USD 25 -> 1,000/month (200/h), Developer USD 75 -> 5,000. Never upgraded automatically.
"""
from dataclasses import dataclass, field

PLANS = {"FREE_BUDGET": 250, "STARTER_BUDGET": 1000}
COUNTED = {"success", "empty"}            # outcomes that consume a search
NOT_COUNTED = {"cached", "error", "failed"}


@dataclass
class Ledger:
    monthly_limit: int
    reserve: int = 0                       # kept back for enrichment / validation of real opportunities
    daily_limit: int | None = None
    used_month: int = 0                    # from /account this_month_usage when available, else local count
    used_today: int = 0
    provider_reported: bool = False
    events: list = field(default_factory=list)

    @property
    def remaining(self):
        return max(0, self.monthly_limit - self.used_month)

    def can_spend(self, n=1, kind="discovery"):
        """Hard stop: discovery may not eat the reserve; enrichment/validation may. Daily cap applies to both."""
        floor = self.reserve if kind == "discovery" else 0
        if self.remaining - n < floor:
            return False, "QUOTA_EXHAUSTED" if self.remaining < n else "RESERVE_PROTECTED"
        if self.daily_limit is not None and self.used_today + n > self.daily_limit:
            return False, "DAILY_BUDGET_REACHED"
        return True, "OK"

    def record(self, kind, outcome, route=None):
        """kind: discovery|enrichment|health|retry|manual; outcome: success|empty|cached|error|failed."""
        counted = outcome in COUNTED and kind != "health"            # health checks use the free Account API
        if counted:
            self.used_month += 1
            self.used_today += 1
        self.events.append({"kind": kind, "outcome": outcome, "route": route, "counted": counted})
        return counted

    def sync_from_account(self, account):
        """Prefer the provider's own numbers (Account API payload)."""
        if account.get("this_month_usage") is not None:
            self.used_month = int(account["this_month_usage"])
            self.provider_reported = True
        if account.get("searches_per_month"):
            self.monthly_limit = int(account["searches_per_month"])

    def summary(self):
        by = {}
        for e in self.events:
            k = f"{e['kind']}:{'counted' if e['counted'] else 'free'}"
            by[k] = by.get(k, 0) + 1
        return {"monthly_limit": self.monthly_limit, "reserve": self.reserve, "used_month": self.used_month, "remaining": self.remaining,
                "used_today": self.used_today, "provider_reported": self.provider_reported, "by_kind": by}


# Searches per week per priority class (one search = one route x date page). Rotating classes spread dates across weeks.
DEFAULT_CADENCE = {"P0": 7, "P1": 2, "P2": 1, "P3": 0.25}


def allocate(routes, monthly_limit, reserve_pct=20, cadence=None, weeks=4.3):
    """routes: [{route, priority_class, dates}] -> (plan rows, totals). Scales cadence down proportionally (P3 first, then P2, P1)
    until discovery fits monthly_limit - reserve. Explicit about what does NOT fit."""
    cadence = dict(cadence or DEFAULT_CADENCE)
    reserve = int(monthly_limit * reserve_pct / 100)
    budget = monthly_limit - reserve

    def need(c):
        return sum(c.get(r["priority_class"], 0) * weeks * max(1, r.get("dates_per_scan", 1)) for r in routes)
    for cls in ("P3", "P2", "P1", "P0"):
        while need(cadence) > budget and cadence.get(cls, 0) > 0:
            cadence[cls] = round(cadence[cls] / 2, 3) if cadence[cls] > 0.25 else 0
        if need(cadence) <= budget:
            break
    rows = [{**r, "searches_per_week": cadence.get(r["priority_class"], 0) * max(1, r.get("dates_per_scan", 1)),
             "searches_per_month": round(cadence.get(r["priority_class"], 0) * weeks * max(1, r.get("dates_per_scan", 1)), 1)} for r in routes]
    total = round(sum(r["searches_per_month"] for r in rows), 1)
    return rows, {"monthly_limit": monthly_limit, "reserve_for_enrichment": reserve, "discovery_budget": budget, "discovery_planned": total,
                  "fits": total <= budget, "cadence": cadence}
