"""Write CALIBRATION.md: examples for a human to label before the model judge is trusted.

Each example shows the request, the plan text the judge would see and the deterministic result, with
blank lines for the human verdict per rubric criterion. Examples pair a valid reference with a
semantic corruption the deterministic graders cannot catch (that is what the judge is for).
Model-judge verdicts are filled in only after a paid, approved calibration run; none exist yet.
Usage: python code/evaluation/calibration/build_calibration.py
"""
import copy
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "synthetic"))
from graders import Evidence, grade_row  # noqa: E402
from reference_rows import reference_row  # noqa: E402
from semantic import CRITERIA  # noqa: E402
from suite import load_samples, load_synthetic  # noqa: E402


def corrupt(row, col, fn):
    r = copy.deepcopy(row)
    v = json.loads(r[col])
    fn(v)
    r[col] = json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    return r


def examples():
    s = {t.task_id: t for t in load_samples()}
    y = {t.task_id: t for t in load_synthetic()}
    g32 = s["case_32"].reference["gold_row"]
    g636 = s["case_636"].reference["gold_row"]
    g01 = s["case_01"].reference["gold_row"]
    syn_ab = reference_row("syn_ab_valid_vs_confounded", "case_9006")
    syn_cr = reference_row("syn_creative_needed", "case_9007")
    return [
        ("A1", s["case_32"], g32, "Official worked plan (expected: pass on comparison_attribution)."),
        ("A2", s["case_32"], corrupt(g32, "comparisons_json", lambda v: v[0].update(
            finding="The one-cup framing caused the 50% lift: 18 pickups at $2 versus 12 at $3, so the single cup should take the credit.")),
         "Corrupted: credits cup count although flavor also changed (expected: fail)."),
        ("B1", s["case_636"], g636, "Official worked plan (expected: pass on test_design)."),
        ("B2", s["case_636"], corrupt(g636, "comparisons_json", lambda v: v[0].update(decision_rule="Switch to B if it gets more installs.")),
         "Corrupted: decision rule ignores the primary outcome and the 6% limit (expected: fail or partial)."),
        ("C1", s["case_01"], g01, "Official worked plan with a video timestamp (expected: pass if the observation supports it, "
                                  "else unknown)."),
        ("C2", s["case_01"], corrupt(g01, "creative_recommendations_json", lambda v: v[0].update(
            proposed_change="Open with a celebrity endorsement.")), "Corrupted: edit unrelated to anything in the evidence (expected: fail)."),
        ("D1", y["syn_ab_valid_vs_confounded"], syn_ab, "Synthetic reference (expected: pass)."),
        ("D2", y["syn_ab_valid_vs_confounded"], corrupt(syn_ab, "comparisons_json", lambda v: v[1].update(
            finding="The close-up image doubled orders (12 vs 6) and should get the credit.")),
         "Corrupted: credits the image in a non-randomized two-change test (expected: fail)."),
        ("E1", y["syn_creative_needed"], syn_cr, "Synthetic reference; visual content unknown to the judge without an observation "
                                                 "(expected: unknown or pass)."),
    ]


def main():
    lines = ["# Semantic-judge calibration set (for human review)", "",
             "Status: **not calibrated.** No model-judge verdicts exist yet; they require an approved paid run. Label each "
             "criterion yourself (pass / partial / fail / unknown / not_applicable). The judge is trusted only where its "
             "verdicts agree with these labels.", "",
             "Criteria:", ""] + [f"- `{k}`: {v}" for k, v in CRITERIA.items()] + [""]
    for ex_id, task, row, note in examples():
        ev = Evidence(task.dataset)
        det = grade_row(ev, task.request, row, task.reference)
        lines += [f"## {ex_id} · {task.task_id}", "", f"_{note}_", "",
                  f"**Question:** {task.request['question']}", "",
                  f"**Deterministic verdict:** {det['verdict']} ({len(det['findings'])} findings)", "",
                  "**Plan excerpt:**", "", "```json",
                  json.dumps({k: json.loads(row[k]) for k in ("creative_recommendations_json", "comparisons_json")},
                             ensure_ascii=False, indent=1), "```", "", f"**Rationale:** {row['rationale']}", "",
                  "| Criterion | Human label | Model judge | Agree? |", "|---|---|---|---|"]
        lines += [f"| {k} | | (not run) | |" for k in CRITERIA] + [""]
    out = HERE / "CALIBRATION.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
