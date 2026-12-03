"""Cloud -> concierge investigation queue (append-only JSONL, data/queue/investigations.jsonl, git-ignored with data/queue/).
The cloud radar (SerpApi / GitHub Actions) or a scheduled local read enqueues; a local Claude browser session consumes.
A task is closed by appending a new line with the same task_id and status DONE/DISMISSED (no rewrite)."""
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
QUEUE = Path(os.getenv("ORBIX_INVESTIGATION_QUEUE") or ROOT / "data" / "queue" / "investigations.jsonl")
KINDS = ("THRESHOLD_CROSSED", "SIGNIFICANT_DROP", "SOURCE_DISCREPANCY", "MISSING_EXACT_FLIGHT", "LOW_CONFIDENCE", "ATTRACTIVE_FARE", "RESEARCH_REQUEST")
BRT = timezone(timedelta(hours=-3))


def enqueue(kind, product, detail, suggested_steps=(), path=QUEUE, now=None):
    if kind not in KINDS:
        raise ValueError(kind)
    now = now or datetime.now(BRT)
    tid = hashlib.sha256(f"{kind}|{product}|{detail}".encode()).hexdigest()[:12]
    open_ids = {t["task_id"] for t in pending(path)}
    if tid in open_ids:
        return None
    rec = {"task_id": tid, "created_at": now.isoformat(timespec="minutes"), "kind": kind, "product": product, "detail": detail,
           "suggested_steps": list(suggested_steps), "status": "OPEN"}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return tid


def _all(path=QUEUE):
    p = Path(path)
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


def pending(path=QUEUE):
    last = {}
    for r in _all(path):
        last[r["task_id"]] = r
    return [r for r in last.values() if r["status"] == "OPEN"]


def close(task_id, status="DONE", note="", path=QUEUE, now=None):
    now = now or datetime.now(BRT)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps({"task_id": task_id, "status": status, "closed_at": now.isoformat(timespec="minutes"), "note": note}) + "\n")
