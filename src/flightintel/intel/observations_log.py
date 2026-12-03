"""Append-only price observation log (data/observations/price_observations.jsonl).
Each line is one observation; obs_id is a content hash, so re-appending the same observation is a no-op and nothing is
ever rewritten or deleted. Provenance fields are mandatory."""
import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
LOG = Path(os.getenv("ORBIX_OBS_LOG") or ROOT / "data" / "observations" / "price_observations.jsonl")

REQUIRED = ("observed_at", "provider", "product", "currency", "price", "collection_method", "timestamp_precision",
            "source_evidence_type", "verification_status", "checkout_stage")


def obs_id(o):
    key = "|".join(str(o.get(k)) for k in ("observed_at", "provider", "product", "fare_family", "currency", "price", "checkout_stage"))
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def read(path=LOG):
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines() if line.strip()]


def append(observations, path=LOG):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    seen = {o["obs_id"] for o in read(p)}
    added = 0
    with open(p, "a", encoding="utf-8") as f:
        for o in observations:
            missing = [k for k in REQUIRED if k not in o]
            if missing:
                raise ValueError(f"observation missing provenance fields {missing}: {o.get('product')}")
            o = dict(o, obs_id=obs_id(o))
            if o["obs_id"] in seen:
                continue
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
            seen.add(o["obs_id"])
            added += 1
    return added


def series(product_prefix, path=LOG, **filters):
    rows = [o for o in read(path) if o["product"].startswith(product_prefix) and all(o.get(k) == v for k, v in filters.items())]
    return sorted(rows, key=lambda o: o["observed_at"])
