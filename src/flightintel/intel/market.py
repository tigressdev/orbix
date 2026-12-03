"""Market movement between snapshots of the SAME product (exact flight / exact itinerary), kept apart from 'best route price'.
Snapshots come from data/packages/market_snapshots_*.json (real browser reads; page clock in America/Sao_Paulo).
Classification: |delta| < STABLE_PCT -> STABLE. Nothing here is interpolated; missing snapshots stay missing."""
import json
from decimal import Decimal
from pathlib import Path

from .money import D, q2

ROOT = Path(__file__).resolve().parents[3]
STABLE_PCT = Decimal("0.5")


def load(path=None):
    files = [Path(path)] if path else sorted((ROOT / "data" / "packages").glob("market_snapshots_*.json"))
    obs = []
    for f in files:
        obs += json.loads(f.read_text(encoding="utf-8"))["observations"]
    return obs


def pairs(obs, a_label, b_label):
    """Match observations by (match_type, product, currency) between two snapshot labels."""
    idx = {}
    for o in obs:
        idx.setdefault((o["match"], o["product"], o["cur"]), {})[o["snap"]] = o
    out = []
    for (match, product, cur), snaps in sorted(idx.items()):
        a, b = snaps.get(a_label), snaps.get(b_label)
        if not a or not b:
            continue
        pa, pb = D(a["price"]), D(b["price"])
        pct = q2((pb - pa) / pa * 100)
        out.append({"match_type": match, "product": product, "currency": cur, "t0": a["t"], "p0": pa, "t1": b["t"], "p1": pb,
                    "delta": pb - pa, "delta_pct": pct,
                    "direction": "STABLE" if abs(pct) < STABLE_PCT else ("UP" if pct > 0 else "DOWN"),
                    "source": a["source"], "note": b.get("note", "")})
    return out


def breadth(rows, match_types=("EXACT_FLIGHT",)):
    r = [x for x in rows if x["match_type"] in match_types]
    n = len(r) or 1
    c = {k: sum(x["direction"] == k for x in r) for k in ("UP", "DOWN", "STABLE")}
    med = sorted(x["delta_pct"] for x in r)[len(r) // 2] if r else None
    return {"n": len(r), **c, **{f"pct_{k.lower()}": q2(Decimal(v) * 100 / n) for k, v in c.items()}, "median_delta_pct": med}


def implied_fx(brl, usd):
    return None if not brl or not usd else q2(D(brl) / D(usd))
