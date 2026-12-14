"""Prove that a run's traces reconstruct what every model call saw (offline, read-only).

For each case trace: rebuild the input list from the `input_item` events and check it against the item count and hash
recorded on every solver response; check that every tool call has its result, every review has its critic input and
candidate selection, and list the truncated responses.

Usage: python evaluation/audit/reconstruct_inputs.py <run_id> [<run_id> ...]   (run from code/)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CODE))
sys.dont_write_bytecode = True
from campaign.agent import _sha  # noqa: E402


def check(path: Path) -> dict:
    events = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
    items, problems, calls, truncated = [], [], 0, 0
    start = events[0] if events else {}
    for k in ("packet", "tools", "critic_instructions", "versions"):
        if k not in start:
            problems.append(f"case_start lacks {k}")
    for e in events:
        if e["event"] == "input_item":
            if e["index"] != len(items):
                problems.append(f"input_item index {e['index']} out of order")
            items.append(e["item"])
    reviews = [e for e in events if e["event"] == "plan_review"]
    for e in events:
        if e["event"] in ("model_response", "truncated_response"):
            calls += 1
            truncated += e["event"] == "truncated_response" or e.get("status") == "incomplete"
            n = e.get("input_items")
            if n is None or n > len(items) or _sha(items[:n]) != e.get("input_sha256"):
                problems.append(f"input of {e.get('response_id')} cannot be reconstructed")
    answered = {i.get("call_id") for i in items if isinstance(i, dict) and i.get("type") == "function_call_output"}
    asked = [c for i in items if isinstance(i, dict) and i.get("type") == "function_call" for c in [i.get("call_id")]]
    missing = [c for c in asked if c not in answered]
    if missing:
        problems.append(f"{len(missing)} tool calls have no recorded result")
    if reviews and len([e for e in events if e["event"] == "critic_call"]) != len(reviews) and not any(
            e["event"] == "review_error" for e in events):
        problems.append("a review has no recorded critic input")
    if len([e for e in events if e["event"] == "candidate_selection"]) != len(reviews):
        problems.append("a review has no candidate selection")
    return {"case": path.stem, "calls": calls, "items": len(items), "truncated": truncated, "reviews": len(reviews),
            "problems": problems}


def main(argv) -> int:
    bad = 0
    for run_id in argv:
        results = [check(p) for p in sorted((CODE / "runs" / run_id / "traces").glob("case_*.jsonl")) if ".attempt-" not in p.name]
        failed = [r for r in results if r["problems"]]
        bad += len(failed)
        print(f"{run_id}: {len(results)} traces, {sum(r['calls'] for r in results)} solver responses, "
              f"{sum(r['truncated'] for r in results)} truncated, {sum(r['reviews'] for r in results)} reviews, "
              f"{len(failed)} traces with problems")
        for r in failed[:10]:
            print("   ", r["case"], r["problems"][:4])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
