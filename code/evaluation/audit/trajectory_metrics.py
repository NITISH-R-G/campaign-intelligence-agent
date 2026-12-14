"""Offline reconstruction of every case trajectory of a finished run (no API calls).

Writes runs/audit-<run>/trajectory_table.json: per case, every submission with its role, verification issues,
review findings (sufficiency / deterministic / critic kept + dropped), allocation fingerprint, metric statuses,
truncated model turns, round outcomes, the chosen submission and the evaluator verdict. Also writes
dossiers/<case>.json (request + compact trajectory) for read-only auditors.

Usage (from code/): python evaluation/audit/trajectory_metrics.py RUN_ID
"""
from __future__ import annotations

import collections
import json
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[2]


def alloc_fp(row: dict | None):
    if not row:
        return None
    a = sorted((x["ad_variant_id"], x["scope"]["scope_id"], float(x["allocation_usd"])) for x in json.loads(row["allocations_json"]))
    return {"cells": a, "unallocated": float(row["unallocated_budget_usd"])}


def metric_status(row: dict | None):
    if not row:
        return None
    return sorted((m["ad_variant_id"], m["scope"]["scope_id"], m["primary"]["status"], m["primary"]["value"],
                   (m.get("secondary") or {}).get("status")) for m in json.loads(row["decision_metrics_json"]))


def main(run_id: str):
    run = CODE / "runs" / run_id
    out = CODE / "runs" / f"audit-{run_id}"
    (out / "dossiers").mkdir(parents=True, exist_ok=True)
    evals = {x["case_id"]: x for x in json.loads((run / "evaluation-attempt-1.json").read_text(encoding="utf-8"))}
    table = {}
    for p in sorted((run / "traces").glob("*.jsonl")):
        cid = p.stem
        ev = [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
        subs, rounds, cur = [], [], None
        trunc = collections.Counter()
        n_ver = 0
        reviews = {e["submission"]: e for e in ev if e["event"] == "plan_review"}
        for i, e in enumerate(ev):
            if e["event"] == "model_response":
                role = e["role"]
                if cur is None or cur["role"] != role or (role == "repair" and cur.get("closed")):
                    pass
                if e.get("status") != "completed":
                    trunc[role] += 1
            if e["event"] == "plan_submitted":
                s = {"idx": i, "role": e["role"], "issues": e["issues"], "verified": not e["issues"] and e.get("row") is not None}
                if s["verified"]:
                    n_ver += 1
                    r = reviews.get(n_ver, {})
                    s.update(n=n_ver, alloc=alloc_fp(e["row"]), metrics=metric_status(e["row"]),
                             sufficiency=r.get("sufficiency", []), deterministic=[d.get("kind") for d in r.get("deterministic", [])],
                             critic=[{"kind": c.get("kind"), "quote": c.get("quote", "")[:200], "problem": c.get("problem", "")[:300],
                                      "fix": c.get("fix", "")[:200]} for c in r.get("critic", [])],
                             critic_dropped=[{"kind": c.get("kind"), "why": c.get("dropped")} for c in r.get("critic_dropped", [])],
                             review_idx=next((j for j, x in enumerate(ev) if x["event"] == "plan_review" and x["submission"] == n_ver), None),
                             responses=[{"action": x.get("action"), "finding": (x.get("finding") or "")[:160], "reason": (x.get("reason") or "")[:240]}
                                        for x in e["plan"].get("review_responses") or []])
                subs.append(s)
        done = next(e for e in ev if e["event"] == "case_done")
        roles_seen = [e["role"] for e in ev if e["event"] == "model_response"]
        ver = [s for s in subs if s["verified"]]
        first, chosen = (ver[0] if ver else None), next((s for s in ver if s["n"] == done.get("chosen_submission")), None)
        led = ev[-1]
        e8 = evals.get(cid, {})
        sem = e8.get("semantic") or {}
        table[cid] = {
            "outcome": done["outcome"], "chosen": done.get("chosen_submission"), "remaining_deficiencies": done.get("remaining_deficiencies"),
            "n_submissions": len(subs), "n_verified": len(ver), "n_rejected": len(subs) - len(ver),
            "repair_turns": roles_seen.count("repair"), "escalation_turns": roles_seen.count("escalation"),
            "escalated": any(e["event"] == "escalation_started" for e in ev), "truncated_turns": dict(trunc),
            "first_clean": bool(first and not first["sufficiency"] and not first["deterministic"] and not first["critic"]),
            "alloc_changed": bool(first and chosen and first["alloc"] != chosen["alloc"]),
            "metrics_changed": bool(first and chosen and first["metrics"] != chosen["metrics"]),
            "chosen_role": chosen["role"] if chosen else None, "first": first, "chosen_sub": chosen,
            "later_unchosen": [s["n"] for s in ver if s is not chosen and s is not first],
            "cost_usd": led.get("total_usd"), "seconds": led.get("seconds"),
            "eval": {"verdict": e8.get("verdict"), "det": (e8.get("deterministic") or {}).get("verdict"),
                     "det_findings": [f"{f['code']}: {f['message'][:200]}" for f in (e8.get("deterministic") or {}).get("findings", [])
                                      if f.get("severity") not in ("info",)],
                     "semantic": {c["criterion"]: c["verdict"] for c in sem.get("criteria", [])},
                     "semantic_reasons": {c["criterion"]: c["reason"][:400] for c in sem.get("criteria", [])
                                          if c["verdict"] not in ("pass", "not_applicable")}},
        }
        packet = ev[0]["packet"]
        (out / "dossiers" / f"{cid}.json").write_text(json.dumps({
            "case_id": cid, "trace_file": f"code/runs/{run_id}/traces/{cid}.jsonl", "request": packet.get("request"),
            "trajectory": {k: v for k, v in table[cid].items()}}, indent=1, ensure_ascii=False), encoding="utf-8")
    (out / "trajectory_table.json").write_text(json.dumps(table, indent=0, ensure_ascii=False), encoding="utf-8")

    # ---- aggregate component metrics ------------------------------------------------------------
    T = table.values()
    agg = collections.Counter()
    for t in T:
        agg["cases"] += 1
        agg["first_verified"] += t["first"] is not None
        agg["first_clean"] += t["first_clean"]
        agg["first_flagged"] += t["first"] is not None and not t["first_clean"]
        agg["had_rejected_submission"] += t["n_rejected"] > 0
        agg["entered_repair"] += t["repair_turns"] > 0
        agg["escalated"] += t["escalated"]
        agg["chosen_is_first"] += t["chosen"] == 1
        agg["chosen_is_later"] += (t["chosen"] or 0) > 1
        agg["alloc_changed_by_review"] += t["alloc_changed"]
        agg["metrics_changed_by_review"] += t["metrics_changed"]
        agg["final_with_remaining_deficiencies"] += (t["remaining_deficiencies"] or 0) > 0
        agg["cases_with_truncated_turn"] += bool(t["truncated_turns"])
        agg["truncated_repair_or_escalation_turns"] += t["truncated_turns"].get("repair", 0) + t["truncated_turns"].get("escalation", 0)
        f = t["first"] or {}
        agg["first_flag_sufficiency"] += bool(f.get("sufficiency"))
        agg["first_flag_deterministic"] += bool(f.get("deterministic"))
        agg["first_flag_critic"] += bool(f.get("critic"))
        agg["first_flag_critic_only"] += bool(f.get("critic")) and not f.get("deterministic") and not f.get("sufficiency")
        agg["eval_" + str(t["eval"]["verdict"])] += 1
    (out / "component_metrics.json").write_text(json.dumps(dict(agg), indent=1), encoding="utf-8")
    print(json.dumps(dict(agg), indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
