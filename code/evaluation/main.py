#!/usr/bin/env python3
"""Evaluate an agent run: one verdict per case, from evidence retrieval to the recommendation.

  python code/evaluation/main.py --run-id <run>                      # scored run -> code/evaluation/evaluation.md + usage_report.md
  python code/evaluation/main.py --run-id <run> --references samples  # development: also compare with the worked plans

For each case it combines three independent views:
  1. Deterministic graders (graders.py, own SQL, imports nothing from the agent): contract, evidence
     (cutoff, scope, campaign, resolvable and retrieved ids), reasoning (metrics recomputed from the
     records), decision (budget, eligibility, caps, limits, secondary limit).
  2. Trajectory checks on the runtime trace: what the agent actually investigated before deciding
     (metrics computed by tool for every funded cell, comparisons analyzed by tool, creatives inspected
     and looked at before visual claims, review questions answered, repairs, fallbacks, budget refusals).
  3. Semantic judge (semantic.py, a model via costguard role "evaluator") for creative claims, credit
     attribution, test design, objective fit and rationale. Not calibrated: see calibration/.
Verdicts: PASS, PARTIAL, FAIL, UNKNOWN (semantic judge could not decide from the evidence shown).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import sys
import tomllib
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
CODE = HERE.parent
REPO = CODE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(CODE))

from graders import HEADER, Evidence, grade_row, timestamps_ms  # noqa: E402
from capability_checks import check_capabilities, tool_results  # noqa: E402
import semantic  # noqa: E402

RUNS = CODE / "runs"


def read_csv(path: Path) -> list[dict]:
    raw = Path(path).read_bytes()
    text = raw.decode("utf-8")
    rows = list(csv.DictReader(io.StringIO(text, newline="")))
    return rows


def file_checks(path: Path, req_ids: list[str]) -> list[str]:
    """SUBMISSION.md output.csv checks on the generated file itself."""
    problems = []
    raw = Path(path).read_bytes()
    if b"\r" in raw:
        problems.append("CRLF line endings")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return ["not UTF-8"]
    header = next(csv.reader(io.StringIO(text)))
    if header != HEADER:
        problems.append(f"header {header} != contract")
    rows = list(csv.DictReader(io.StringIO(text, newline="")))
    ids = [r["case_id"] for r in rows]
    if len(rows) != len(req_ids):
        problems.append(f"{len(rows)} records for {len(req_ids)} requests")
    if set(ids) != set(req_ids) or len(set(ids)) != len(ids):
        problems.append("case_id set differs from the requests or has duplicates")
    for r in rows:
        for c in HEADER:
            if c.endswith("_json") and ("\n" in r[c] or not r[c].startswith("[")):
                problems.append(f"{r['case_id']}: {c} is not single-line JSON array")
    return problems


# ---------------------------------------------------------------------------------------------- trajectory
def load_trace(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def trajectory(events: list[dict], parsed_row: dict) -> tuple[list[dict], dict]:
    """Findings about HOW the agent reached its plan. Outcome-agnostic: no tool order is required, only
    that the evidence behind each part of the final plan was actually examined in this run."""
    f = []

    def add(code, sev, msg):
        f.append({"code": code, "dimension": "trajectory", "severity": sev, "message": msg})
    if not events:
        add("trace_missing", "fail", "no runtime trace for this case")
        return f, {}
    tools = [e for e in events if e["event"] == "tool"]
    responses = [e for e in events if e["event"] == "model_response"]
    done = next((e for e in reversed(events) if e["event"] == "case_done"), None)
    outcome = done.get("outcome") if done else None
    roles = Counter(e["role"] for e in responses)
    stats = {"model_turns": len(responses), "roles": dict(roles), "tool_calls": Counter(t["name"] for t in tools),
             "outcome": outcome, "images_viewed": sum(sum(1 for a in (t.get("attachments") or []) if a.get("type") == "input_image")
                                                     for t in tools)}
    if done is None:
        add("trace_incomplete", "fail", "trace has no case_done event (run interrupted)")
    elif outcome == "fallback":
        add("fallback_plan", "fail", f"no verified model plan; no-spend fallback ({done.get('reason')})")
    elif outcome == "sanitized":
        add("sanitized_plan", "warn", f"parts of the model plan were removed by verification: {done.get('removed')}")
    elif outcome == "verified_kept":
        add("kept_earlier_plan", "warn", f"a later turn failed ({done.get('reason')}); the earlier verified plan was kept")
    for e in events:
        if e["event"] in ("budget_refused", "model_error", "harness_error"):
            add(e["event"], "warn" if done and outcome != "fallback" else "fail", e.get("error", "")[:200])
    computed = set()
    for t in tools:
        if t["name"] == "compute_cell_metrics":
            computed |= {(c["ad_id"], c["scope_id"]) for c in t["args"].get("cells", [])}
    for a in parsed_row.get("allocations_json", []):
        cell = (a.get("ad_variant_id"), (a.get("scope") or {}).get("scope_id"))
        if cell not in computed:
            add("funded_without_investigation", "warn", f"{cell[0]}/{cell[1]} funded without the agent computing its metrics first")
    analyzed_by_tool = {t["args"].get("comparison_id") for t in tools if t["name"] == "analyze_comparison"}
    for c in parsed_row.get("comparisons_json", []):
        if c.get("status") == "analyzed" and c.get("comparison_id") not in analyzed_by_tool:
            add("comparison_not_examined", "warn", f"{c.get('comparison_id')} reported without analyze_comparison")
    inspected = {t["args"].get("ad_id"): t for t in tools if t["name"] == "inspect_creative"}
    for c in parsed_row.get("creative_recommendations_json", []):
        ad = c.get("ad_variant_id")
        if ad and ad not in inspected:
            add("creative_not_inspected", "warn", f"creative recommendation for {ad} without inspecting it")
        elif ad and timestamps_ms(c.get("reference") or "") and not (inspected[ad].get("attachments") or []):
            add("visual_claim_unseen", "warn", f"timestamped claim about {ad} without viewing any frame")
    reviews = [e for e in events if e["event"] == "plan_review" and e.get("sufficiency")]
    if reviews:
        stats["review_questions"] = len(reviews[0]["sufficiency"])
    return f, stats


# ---------------------------------------------------------------------------------------------- report
def reason_line(det: dict, traj: list[dict], sem: dict | None) -> str:
    fails = [x for x in det["findings"] + traj if x["severity"] == "fail"]
    if fails:
        return "; ".join(f"{x['code']}: {x['message']}" for x in fails[:3])
    if sem and sem["overall"] in ("FAIL", "PARTIAL", "UNKNOWN"):
        bad = [c for c in sem["criteria"] if c["verdict"] in ("fail", "partial", "unknown")]
        return "; ".join(f"{c['criterion']} {c['verdict']}: {c['reason'][:140]}" for c in bad[:3]) or sem.get("summary", "Judge verdict unavailable.")
    warns = [x for x in det["findings"] + traj if x["severity"] == "warn"]
    if warns:
        return "; ".join(f"{x['code']}: {x['message']}" for x in warns[:3])
    return "evidence at the cutoff, metrics recomputed from records, limits and budget respected"


def steps_lines(det: dict, traj_stats: dict, retrieved: int, sem: dict | None, sem_mode: str) -> list[str]:
    d = det["dimensions"]
    tc = dict(traj_stats.get("tool_calls") or {})
    lines = [f"Retrieval: {traj_stats.get('model_turns', 0)} model turns, tools {tc or 'none'}, {retrieved} record ids retrieved, "
             f"{traj_stats.get('images_viewed', 0)} images/frames viewed; outcome {traj_stats.get('outcome')}.",
             f"Evidence: {d['evidence']}. Reasoning: {d['reasoning']}. Decision: {d['decision']}. Contract: {d['contract']}."]
    if traj_stats.get("review_questions"):
        lines.append(f"Decision-sufficiency review raised {traj_stats['review_questions']} question(s) before the final plan.")
    if det.get("score"):
        lines.append(f"Against the reference: {det['score']}.")
    if sem:
        details = ", ".join(f"{c['criterion']}={c['verdict']}" for c in sem["criteria"])
        lines.append("Semantic judge: " + (details or sem.get("summary", "verdict unavailable")).rstrip(".") + ".")
    else:
        lines.append(f"Semantic judge: {sem_mode}.")
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--dataset", type=Path, default=REPO / "dataset")
    ap.add_argument("--requests", type=Path, default=None)
    ap.add_argument("--output", type=Path, default=None, help="the CSV to grade (default: from the run manifest)")
    ap.add_argument("--references", choices=["none", "samples", "synthetic", "heldout"], default="none")
    ap.add_argument("--semantic", choices=["auto", "off", "mock", "live"], default="auto",
                    help="auto = live for a paid run, mock for a mock run")
    ap.add_argument("--judge-model", default="gpt-6.1-terra")
    ap.add_argument("--workers", type=int, default=6, help="cases graded at once; the report keeps the request order")
    ap.add_argument("--reuse-semantic", type=int, metavar="ATTEMPT", default=None,
                    help="recompute the deterministic and trajectory checks and reuse the judge verdicts recorded in that "
                         "evaluation attempt of the same run; no model call is made and the usage report is left as it is")
    ap.add_argument("--resume-semantic", type=int, metavar="ATTEMPT", default=None,
                    help="Keep completed judge results from this attempt and call the judge only for missing results")
    ap.add_argument("--require-complete", action="store_true", help="Report a blocker if the generated CSV or a required live judge result is missing")
    ap.add_argument("--ledger", type=Path, default=None)
    ap.add_argument("--budget-policy", type=Path, default=None)
    ap.add_argument("--out-md", type=Path, default=None)
    ap.add_argument("--usage-md", type=Path, default=None)
    a = ap.parse_args(argv)

    run_dir = RUNS / a.run_id
    manifests = sorted(run_dir.glob("manifest-*.json"))
    if not manifests:
        print(f"no run {a.run_id} under {RUNS}", file=sys.stderr)
        return 2
    man = json.loads(manifests[0].read_text(encoding="utf-8"))
    budget_policy = a.budget_policy or Path(man.get("budget_policy") or CODE / "config" / "budget.toml")
    mock = bool(man.get("mock"))
    requests_path = a.requests or Path(man["requests"])
    if a.require_complete and man.get("requests_sha256") and hashlib.sha256(requests_path.read_bytes()).hexdigest() != man["requests_sha256"]:
        print("STOPPED: the request file differs from the generation manifest.", file=sys.stderr)
        return 7
    sys.path.insert(0, str(CODE))
    from campaign.data import read_requests
    reqs = [r.as_dict() for r in read_requests(requests_path)]
    rows_dir = run_dir / "rows"
    reqs = [r for r in reqs if (rows_dir / f"{r['case_id']}.json").is_file()]
    if a.require_complete and len(reqs) != man["n_requests"]:
        print(f"STOPPED: only {len(reqs)} of {man['n_requests']} generation checkpoints are available.", file=sys.stderr)
        return 7
    scored = (not mock and Path(man["requests"]).resolve() == (REPO / "dataset" / "marketing_requests.csv").resolve()
              and Path(man.get("dataset", REPO / "dataset")).resolve() == (REPO / "dataset").resolve())
    out_csv = a.output or Path(man.get("out") or (REPO / "output.csv" if scored else run_dir / "output.csv"))
    if a.dataset == REPO / "dataset" and man.get("dataset"):
        a.dataset = Path(man["dataset"])
    out_md = a.out_md or (HERE / "evaluation.md" if scored else run_dir / "evaluation.md")
    usage_md = a.usage_md or (HERE / "usage_report.md" if scored else run_dir / "usage_report.md")

    refs = {}
    if a.references != "none":
        from suite import load_heldout, load_samples, load_synthetic
        tasks = {"samples": load_samples, "synthetic": load_synthetic, "heldout": load_heldout}[a.references]()
        refs = {t.request["case_id"]: t.reference for t in tasks}
    ev = Evidence(a.dataset)
    csv_rows = {r["case_id"]: r for r in read_csv(out_csv)} if out_csv.is_file() else {}
    file_problems = file_checks(out_csv, [r["case_id"] for r in reqs]) if out_csv.is_file() else [f"{out_csv} missing"]
    if a.require_complete and file_problems:
        print("STOPPED: " + "; ".join(file_problems), file=sys.stderr)
        return 7
    if a.require_complete and man.get("budget_policy_sha256") and hashlib.sha256(budget_policy.read_bytes()).hexdigest() != man["budget_policy_sha256"]:
        print("STOPPED: evaluation must use the same budget policy as generation.", file=sys.stderr)
        return 7
    if a.resume_semantic is not None and a.reuse_semantic is not None:
        ap.error("--resume-semantic cannot be combined with --reuse-semantic")

    # every evaluation is a numbered attempt; earlier attempts are never overwritten. A re-evaluation judges under
    # its own ledger run, so the per-case evaluator cap of the generation run is not hit and its usage stays separate.
    attempt = len(list(run_dir.glob("evaluation-attempt-*.json"))) + 1
    judge_run = a.run_id if attempt == 1 else f"{a.run_id}--eval{attempt}"
    sem_mode = a.semantic if a.semantic != "auto" else ("mock" if mock else "live")
    guard = ledger = None
    recorded = {}
    if a.reuse_semantic is not None:
        prior = run_dir / f"evaluation-attempt-{a.reuse_semantic}.json"
        recorded = {r["case_id"]: r.get("semantic") for r in json.loads(prior.read_text(encoding="utf-8"))}
        sem_mode = f"recorded verdicts of attempt {a.reuse_semantic}; no new judge call"
    elif a.resume_semantic is not None:
        prior = run_dir / f"evaluation-attempt-{a.resume_semantic}.json"
        for result in json.loads(prior.read_text(encoding="utf-8")):
            if (stored := result.get("semantic") or {}).get("criteria") and not stored.get("mock"):
                recorded[result["case_id"]] = stored
    if sem_mode in ("mock", "live"):
        from costguard import NotAuthorized, open_ledger
        from costguard.guarded import GuardedResponses
        if mock or sem_mode == "mock":
            from campaign.mock import MockClient, ScriptedPolicy
            if not mock:
                print("semantic=mock on a paid run: judge verdicts will be placeholders", file=sys.stderr)
            ledger = open_ledger(run_dir / "mock_ledger.sqlite", budget=run_dir / "mock_budget.toml") if mock else None
            client = MockClient(ScriptedPolicy())
        else:
            from campaign import settings
            if not settings.key_status()["configured"]:
                print("OPENAI_API_KEY not configured; rerun with --semantic off or configure the key", file=sys.stderr)
                return 2
            ledger, client = open_ledger(a.ledger, budget=budget_policy), settings.openai_client()
        if ledger is not None:
            try:
                ledger.start_run(judge_run, man["envelope"], n_requests=man["n_requests"], note=f"evaluation attempt {attempt} of {a.run_id}")
            except NotAuthorized as e:
                print(f"Refused before any judge call: {e}", file=sys.stderr)
                return 3
            guard = GuardedResponses(client, ledger, judge_run, max_concurrency=max(1, a.workers))
        else:
            sem_mode = "off (mock judge needs the mock run's ledger)"
    floor = float(tomllib.loads(budget_policy.read_text(encoding="utf-8")).get("reserve_per_case", {}).get("evaluation", 0))
    unjudged = [r["case_id"] for r in reqs if r["case_id"] not in recorded]
    keep_back = {cid: round((len(unjudged) - index - 1) * floor, 4) for index, cid in enumerate(unjudged)}
    judge_dir = run_dir / ("judge_inputs" if attempt == 1 else f"judge_inputs_attempt_{attempt}")

    def grade_case(item):
        i, req = item
        cid = req["case_id"]
        saved = json.loads((rows_dir / f"{cid}.json").read_text(encoding="utf-8"))
        row = csv_rows.get(cid) or saved["row"]
        det = grade_row(ev, req, row, refs.get(cid), set(saved.get("retrieved") or []))
        try:
            parsed = {c: (json.loads(row[c]) if c.endswith("_json") else row[c]) for c in HEADER}
        except Exception:
            parsed = {c: [] for c in HEADER if c.endswith("_json")}
        events = load_trace(run_dir / "traces" / f"{cid}.jsonl")
        contract_valid = det["dimensions"]["contract"] != "fail"
        traj, stats = trajectory(events, parsed if contract_valid else {})
        if contract_valid:
            traj.extend(check_capabilities(ev, req, parsed, events))
        sem = recorded.get(cid) if det["verdict"] != "FAIL" else None
        if guard is not None and det["verdict"] != "FAIL" and cid not in recorded:
            obs = {}
            for name, result in tool_results(events):
                if name in semantic.EVIDENCE_TOOLS:
                    owner = result.get("ad_id") or (result.get("peer") or {}).get("ad_id") or "case"
                    records = obs.setdefault(owner, {}).setdefault(name, [])
                    if result not in records:
                        records.append(result)
            seen: dict = {}
            try:
                brief = (ev.root / "campaign_briefs")
                bt = next((p.read_text(encoding="utf-8") for p in brief.glob("*.md") if req["campaign_id"] in p.read_text(encoding="utf-8")), "")
                sem = semantic.judge(guard, ev, req, row, parsed, det["findings"], a.judge_model, cid, bt, obs,
                                     keep_back_usd=keep_back[cid], record=seen)
                if mock or sem_mode == "mock":
                    sem["mock"] = True
            except Exception as e:  # noqa: BLE001 - budget refusal or API error: the verdict says so
                sem = {"overall": "UNKNOWN", "criteria": [], "summary": f"judge not run: {type(e).__name__}: {str(e)[:160]}"}
                seen["blocker"] = sem["summary"]
            finally:
                judge_dir.mkdir(exist_ok=True)
                (judge_dir / f"{cid}.json").write_text(json.dumps(seen, ensure_ascii=False), encoding="utf-8")
        traj_fail = any(x["severity"] == "fail" for x in traj)
        traj_warn = any(x["severity"] == "warn" for x in traj)
        verdict = semantic.combine(det["verdict"], None if (sem or {}).get("mock") else sem)
        if traj_fail:
            verdict = "FAIL"
        elif traj_warn and verdict == "PASS":
            verdict = "PARTIAL"
        return {"case_id": cid, "verdict": verdict, "deterministic": det, "trajectory": traj, "trajectory_stats": stats,
                "semantic": sem, "reason": reason_line(det, traj, None if (sem or {}).get("mock") else sem),
                "steps": steps_lines(det, stats, len(saved.get("retrieved") or []), None if (sem or {}).get("mock") else sem,
                                     "mock placeholder (not a judgment)" if (sem or {}).get("mock") else sem_mode)}

    with ThreadPoolExecutor(max_workers=max(1, a.workers)) as pool:
        results = list(pool.map(grade_case, enumerate(reqs)))
    if ledger is not None:
        ledger.finish_run(judge_run)

    counts = Counter(r["verdict"] for r in results)
    blocked = [r["case_id"] for r in results if r["deterministic"]["verdict"] != "FAIL"
               and not (r.get("semantic") or {}).get("criteria")]
    lines = ["# Evaluation report", "",
             f"Run `{a.run_id}` ({'MOCK RUN: offline harness test with a scripted mock model; these verdicts are NOT model performance' if mock else 'model run'}). "
             f"Graded file: `{out_csv.name}` with {len(csv_rows)} records for {len(reqs)} requests.", "",
             "Each case is reviewed from evidence retrieval to the recommendation: deterministic graders (contract, evidence at the cutoff "
             "and in scope, metrics recomputed from the records, budget/eligibility/caps/secondary limit), trajectory checks on the runtime "
             f"trace, and a semantic judge ({sem_mode}; not calibrated against human labels).", "",
             f"Verdicts: {dict(counts)}.", "",
             "Output file checks: " + ("PASS (UTF-8, LF, exact header, one record per request, single-line JSON arrays)" if not file_problems
                                       else "FAIL: " + "; ".join(file_problems)), ""]
    if a.require_complete and blocked:
        lines.extend([f"Evaluation incomplete. Missing judge results for {len(blocked)} cases: {', '.join(blocked)}", ""])
    if refs:
        exact = sum(1 for r in results if (r["deterministic"].get("score") or {}).get("exact"))
        lines += [f"Reference comparison ({a.references}): {exact}/{len(results)} allocations match the reference exactly.", ""]
    for r in results:
        lines += [f"## {r['case_id']}: {r['verdict']}", "", f"Reason: {r['reason']}", "", "Steps:"]
        lines += [f"{n}. {s}" for n, s in enumerate(r["steps"], 1)]
        lines.append("")
    lines.insert(1, f"Evaluation attempt {attempt} (judge ledger run `{judge_run}`).")
    (run_dir / f"evaluation-attempt-{attempt}.md").write_text("\n".join(lines), encoding="utf-8", newline="\n")
    (run_dir / f"evaluation-attempt-{attempt}.json").write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str),
                                                               encoding="utf-8", newline="\n")
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_md.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    (out_md.with_suffix(".json")).write_text(json.dumps(results, ensure_ascii=False, indent=1, default=str), encoding="utf-8", newline="\n")

    if a.reuse_semantic is None:  # an offline re-evaluation spends nothing and must not rewrite the run's usage report
        from costguard import open_ledger as _ol
        from costguard.report import render
        led = _ol(run_dir / "mock_ledger.sqlite", budget=run_dir / "mock_budget.toml") if mock else _ol(a.ledger, budget=budget_policy)
        judge_ids = [f"{a.run_id}--eval{n}" for n in range(2, attempt + 1) if led.run(f"{a.run_id}--eval{n}")]
        usage = render(led, a.run_id, out_csv if out_csv.is_file() else None, len(reqs), run_dir / "traces", judge_ids)
        if mock:
            usage = "> MOCK RUN: token counts are simulated by the offline mock client and costs are nominal. Not a real usage report.\n\n" + usage
        (run_dir / f"usage_report-attempt-{attempt}.md").write_text(usage, encoding="utf-8", newline="\n")
        usage_md.write_text(usage, encoding="utf-8", newline="\n")
    print(f"evaluated {len(results)} cases: {dict(counts)} -> {out_md}"
          + (f"; usage -> {usage_md}" if a.reuse_semantic is None else "; usage report unchanged")
          + (f"; output file problems: {file_problems}" if file_problems else ""))
    if a.require_complete and blocked:
        print(f"STOPPED: missing {len(blocked)} required judge results. See evaluation attempt {attempt}.", file=sys.stderr)
        return 8
    return 0


if __name__ == "__main__":
    sys.exit(main())
