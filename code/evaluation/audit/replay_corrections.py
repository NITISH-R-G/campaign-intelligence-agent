"""Counterfactual replay of the traced scored run through the CURRENT (corrected) code. No model calls.

1. Reassemble every traced submit_plan with the new plan.assemble and compare with the traced row.
2. Run the new verify() and status_checks() on each case's chosen plan.
3. Re-run the new select_candidate() over the traced candidates. Traced critic findings predate the severity/evidence
   fields, so they are mapped by the new rule's own definition: a missing_answer is 'unanswered' (backed); any other
   critic finding carried no verified evidence quote and is 'uncertain' (not backed). Deterministic and sufficiency
   findings are taken as traced. This is an assumption: the new critic sees more evidence and could back a finding.
"""
import collections
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "code" / "runs" / "audit-scored-v2-20261213"
OUT.mkdir(parents=True, exist_ok=True)
CODE = ROOT / "code"
RUN = CODE / "runs" / "scored-v2-20261213"
sys.path[:0] = [str(CODE)]
sys.dont_write_bytecode = True
from campaign import agent, plan as planmod, review as reviewmod  # noqa: E402
from campaign.data import Dataset, read_requests  # noqa: E402

reqs = {r.case_id: r for r in read_requests(ROOT / "dataset" / "marketing_requests.csv")}
ds = Dataset(ROOT / "dataset")
FIELDS = ("allocations_json", "unallocated_budget_usd", "decision_metrics_json", "creative_recommendations_json",
          "comparisons_json", "rationale", "evidence_refs_json")


def norm(row, k):
    v = row.get(k)
    if k.endswith("_json"):
        return json.loads(v or "[]")
    return v


diff = collections.defaultdict(list)
errors, verify_fail, status_flag, sel_changed, sel_rows = [], {}, {}, {}, {}
n_sub = 0
for cid, req in reqs.items():
    events = [json.loads(x) for x in (RUN / "traces" / f"{cid}.jsonl").read_text(encoding="utf-8").splitlines()]
    cands, rejected, chosen_old, pending = [], 0, None, None
    for e in events:
        if e["event"] == "plan_submitted":
            n_sub += 1
            if e.get("row") is None:
                rejected += 1
                continue
            try:
                row, details = planmod.assemble(ds, req, e["plan"])
            except Exception as ex:  # noqa: BLE001
                errors.append((cid, type(ex).__name__, str(ex)[:120]))
                continue
            for k in FIELDS:
                if k in e["row"] and norm(row, k) != norm(e["row"], k):
                    diff[k].append(cid)
            if e.get("issues"):
                rejected += 1
                continue
            pending = {"row": e["row"], "new_row": row, "details": details, "args": e["plan"], "role": e.get("role"),
                       "rejected_before": rejected}
            rejected = 0
        elif e["event"] == "plan_review" and pending:
            crit = [{**d, "severity": "unanswered" if d["kind"] == "missing_answer" else "uncertain",
                     "backed": d["kind"] == "missing_answer"} for d in e.get("critic", [])]
            pending.update(n=e.get("submission"), defs=list(e.get("deterministic", [])) + crit, notes=e.get("sufficiency", []))
            cands.append(pending)
            pending = None
        elif e["event"] == "case_done":
            chosen_old = e.get("chosen_submission")
    if not cands:
        continue
    pick = next((c for c in cands if c["n"] == chosen_old), cands[-1])
    issues = planmod.verify(ds, req, pick["new_row"], pick["details"])
    if issues:
        verify_fail[cid] = issues
    st = reviewmod.status_checks(ds, req, pick["args"])
    if st:
        status_flag[cid] = [s["quote"] for s in st]
    if len(cands) > 1:
        sel = agent.select_candidate(cands)
        new = next(c for c in cands if c["n"] == sel["chosen"])
        if sel["chosen"] != chosen_old:
            sel_changed[cid] = {"old": chosen_old, "new": sel["chosen"],
                                "alloc_changes": agent.decision_fp(pick["row"])[0] != agent.decision_fp(new["row"])[0],
                                "metric_changes": agent.decision_fp(pick["row"])[2] != agent.decision_fp(new["row"])[2],
                                "backed_new": [d["kind"] for d in new["defs"] if d.get("backed", True)],
                                "table": sel["table"]}
            sel_rows[cid] = new["row"]

out = {"submissions_replayed": n_sub, "assembly_errors": errors, "field_diffs": {k: sorted(set(v)) for k, v in diff.items()},
       "verify_fail_on_chosen": verify_fail, "status_check_flags": status_flag, "selection_changes": sel_changed}
(OUT / "replay.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
(OUT / "replay_rows.json").write_text(json.dumps(sel_rows), encoding="utf-8")
print("submissions replayed:", n_sub, "| assembly errors:", errors[:5])
print("reassembly differences by field:", {k: len(set(v)) for k, v in diff.items()})
for k, v in diff.items():
    print("  ", k, sorted(set(v))[:25])
print("verify failures on chosen plans:", {k: v[:2] for k, v in verify_fail.items()})
print("status_checks would now flag:", status_flag)
print("selection changes:", {k: {x: v[x] for x in ("old", "new", "alloc_changes", "metric_changes", "backed_new")} for k, v in sel_changed.items()})
