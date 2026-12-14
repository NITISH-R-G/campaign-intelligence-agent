"""Offline observability audit of a finished run (no API calls, read-only on the run).

For every case it reconciles the JSONL trace against the cost ledger, the checkpoint, the row file, output.csv and
the evaluation attempt, and REPLAYS the deterministic parts of the agent (plan.assemble, plan.verify,
review.deterministic, plan.sufficiency, best-plan selection) from the recorded inputs to prove that the recorded
decisions are reproducible. It also rebuilds each model call's input context from the trace and checks that the
rebuilt sequence is consistent with the recorded function calls.

Usage (from code/): python evaluation/audit/trace_audit.py RUN_ID [--ledger PATH] [--out DIR]
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import io
import json
import sqlite3
import sys
from pathlib import Path

CODE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CODE))
from campaign import plan as planmod  # noqa: E402
from campaign import review as reviewmod  # noqa: E402
from campaign.agent import PROMPT, SUBMIT_NAME  # noqa: E402
from campaign.data import Dataset, read_requests  # noqa: E402

ORDER_OK = {"case_start", "asset_observation", "model_response", "tool", "plan_submitted", "plan_review",
            "escalation_started", "case_done", "case_ledger"}
ERRORS = {"model_error", "budget_refused", "review_error", "sufficiency_error", "harness_error"}


def jl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]


def audit_case(cid, ev, req, ds, led_calls, row_file, csv_row, evals, chk, obs_index):
    f = collections.Counter()   # coverage counters
    gaps: list[str] = []        # anything missing, inconsistent or not reproducible
    names = [e["event"] for e in ev]
    for n in names:
        f["ev:" + n] += 1
    if names[0] != "case_start":
        gaps.append("first event is not case_start")
    if names[-1] != "case_ledger":
        gaps.append("last event is not case_ledger")
    if names.count("case_done") != 1:
        gaps.append(f"case_done count {names.count('case_done')}")
    for n in set(names) - ORDER_OK:
        gaps.append(f"unexpected event {n}" if n not in ERRORS else f"error event {n}")
    ts = [e["t"] for e in ev]
    if ts != sorted(ts):
        gaps.append("timestamps not monotonic")

    # ---- ledger reconciliation -------------------------------------------------------------
    by_role = collections.defaultdict(list)
    for c in led_calls:
        by_role[c["role"]].append(c)
    trace_ledger = ev[-1].get("calls", []) if names[-1] == "case_ledger" else []
    led_ids = {c["call_id"] for c in led_calls if c["role"] != "evaluator"}
    tl_ids = {c["call_id"] for c in trace_ledger}
    if led_ids != tl_ids:
        gaps.append(f"case_ledger call ids differ from ledger: missing {sorted(led_ids - tl_ids)} extra {sorted(tl_ids - led_ids)}")
    mr = [e for e in ev if e["event"] == "model_response"]
    led_main = [c for c in led_calls if c["role"] in ("agent", "repair", "escalation")]
    if [e["response_id"] for e in mr] != [c["response_id"] for c in sorted(led_main, key=lambda c: c["call_id"])]:
        gaps.append("model_response ids/order differ from ledger agent/repair/escalation calls")
    for e in mr:
        f["model_calls"] += 1
        if e.get("status") != "completed":
            gaps.append(f"model_response {e['response_id']} status {e.get('status')} (possible truncation)")
        if not e.get("usage"):
            gaps.append(f"model_response {e['response_id']} has no usage")
        for o in e.get("output", []):
            f["out:" + o.get("type", "?")] += 1
            if o.get("type") == "reasoning":
                f["reasoning_items"] += 1
                if o.get("summary"):
                    f["reasoning_with_summary"] += 1
    reviews = [e for e in ev if e["event"] == "plan_review"]
    crit_ids = [e.get("critic_response_id") for e in reviews]
    led_crit = [c["response_id"] for c in sorted(by_role["critic"], key=lambda c: c["call_id"])]
    if [x for x in crit_ids if x] != led_crit:
        gaps.append(f"critic response ids differ from ledger ({len([x for x in crit_ids if x])} vs {len(led_crit)})")
    f["critic_calls"] += len(led_crit)
    for c in led_calls:
        if c["status"] != "settled":
            gaps.append(f"ledger call {c['call_id']} status {c['status']}")

    # ---- function calls vs tool events (order and exact arguments) -------------------------
    seq_calls, seq_events = [], []
    for e in ev:
        if e["event"] == "model_response":
            for o in e.get("output", []):
                if o.get("type") == "function_call":
                    seq_calls.append(o)
        elif e["event"] in ("tool", "plan_submitted"):
            seq_events.append(e)
    if len(seq_calls) != len(seq_events):
        gaps.append(f"{len(seq_calls)} function calls but {len(seq_events)} tool/plan events")
    for o, e in zip(seq_calls, seq_events):
        f["function_calls"] += 1
        nm = o.get("name")
        if (nm == SUBMIT_NAME) != (e["event"] == "plan_submitted") or (e["event"] == "tool" and e.get("name") != nm):
            gaps.append(f"call/event mismatch {nm} vs {e['event']}:{e.get('name')}")
            continue
        try:
            a = json.loads(o.get("arguments") or "{}")
        except json.JSONDecodeError:
            f["unparsed_args"] += 1
            if len(o.get("arguments") or "") > 500:
                gaps.append("unparsed arguments truncated to 500 chars in tool event")
            continue
        rec = e.get("plan") if e["event"] == "plan_submitted" else e.get("args")
        if rec != a:
            gaps.append(f"recorded args differ from model arguments for {nm}")
        if e["event"] == "tool":
            if not isinstance(e.get("result"), str):
                gaps.append(f"tool {nm} has no result text")
            for att in e.get("attachments") or []:
                if att.get("type") == "input_image":
                    f["images_hashed" if att.get("sha256_of_data_url") else "images_unhashed"] += 1

    # ---- vision observations ------------------------------------------------------------------
    for e in ev:
        if e["event"] == "asset_observation":
            f["asset_obs"] += 1
            f["asset_cache_hit" if e.get("cache_hit") else "asset_new"] += 1
            if e.get("path") not in obs_index:
                gaps.append(f"no cached observation record for {e.get('path')}")

    # ---- replay deterministic components -----------------------------------------------------
    support = reviewmod.Support()
    support.add_text(json.dumps(ev[0]["packet"], ensure_ascii=False, default=str))
    inspected: dict[str, int] = {}
    reviewed, best, n_ver = False, None, 0
    subs = []
    for e in ev:
        if e["event"] == "tool":
            support.add_text(e["result"])
            if e["name"] == "inspect_creative" and '"error"' not in e["result"][:12]:
                ad = e["args"].get("ad_id")
                inspected[ad] = inspected.get(ad, 0) + len([i for i in e.get("attachments") or [] if i.get("type") == "input_image"])
        elif e["event"] == "plan_submitted":
            f["submissions"] += 1
            try:
                row, details = planmod.assemble(ds, req, e["plan"])
                issues = planmod.verify(ds, req, row, details)
            except Exception as x:  # noqa: BLE001
                row, details, issues = None, None, [f"plan could not be assembled: {type(x).__name__}: {x}"]
            if row != e.get("row"):
                gaps.append(f"replayed row differs for submission at t={e['t']}")
            else:
                f["replay_row_ok"] += 1
            if issues != e.get("issues"):
                gaps.append(f"replayed verify issues differ at t={e['t']}")
            else:
                f["replay_issues_ok"] += 1
            if not issues and row is not None:
                n_ver += 1
                sup = reviewmod.Support()
                sup.nums = support.nums + reviewmod.numbers(json.dumps(row, ensure_ascii=False) + " " + req.question)
                defs = reviewmod.deterministic(ds, req, e["plan"], row, inspected, sup)
                notes = []
                if not reviewed:
                    reviewed = True
                    notes = planmod.sufficiency(ds, req, e["plan"], row, details)
                rv = next((r for r in reviews if r["submission"] == n_ver), None)
                if rv is None:
                    gaps.append(f"verified submission {n_ver} has no plan_review")
                    continue
                if defs != rv["deterministic"]:
                    gaps.append(f"replayed deterministic review differs for submission {n_ver}")
                else:
                    f["replay_det_ok"] += 1
                if notes != rv["sufficiency"]:
                    gaps.append(f"replayed sufficiency differs for submission {n_ver}")
                else:
                    f["replay_suff_ok"] += 1
                all_defs = rv["deterministic"] + rv["critic"]
                if best is None or len(all_defs) <= best[1]:
                    best = (n_ver, len(all_defs), row)
                subs.append({"n": n_ver, "role": e["role"], "defs": len(all_defs), "row": row})
    done = next((e for e in ev if e["event"] == "case_done"), {})
    if best and done.get("chosen_submission") != best[0]:
        gaps.append(f"replayed selection {best[0]} != recorded {done.get('chosen_submission')}")
    elif best:
        f["replay_select_ok"] += 1
    final = best[2] if best and done.get("outcome") == "verified" else None

    # ---- final row provenance -----------------------------------------------------------------
    res_row = row_file.get("row")
    if final is not None and res_row != final:
        gaps.append("rows/<case>.json differs from the chosen submission's row")
    sha = hashlib.sha256(json.dumps(res_row, sort_keys=True).encode()).hexdigest()
    if not chk or chk["output_sha256"] != sha:
        gaps.append("checkpoint sha256 does not match rows/<case>.json")
    if csv_row is None:
        gaps.append("case missing from output.csv")
    elif {k: str(v) for k, v in res_row.items()} != csv_row:
        gaps.append("output.csv row differs from rows/<case>.json")
    if len(evals) != 1:
        gaps.append(f"{len(evals)} evaluation records")
    return f, gaps, {"submissions": subs, "outcome": done.get("outcome"), "chosen": done.get("chosen_submission"),
                     "escalated": any(n == "escalation_started" for n in names)}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("run_id")
    ap.add_argument("--ledger", type=Path, default=CODE / "runs" / "ledger.sqlite")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    run = CODE / "runs" / a.run_id
    out = a.out or CODE / "runs" / f"audit-{a.run_id}"
    out.mkdir(parents=True, exist_ok=True)
    man = json.loads(sorted(run.glob("manifest-*.json"))[-1].read_text(encoding="utf-8"))
    ds = Dataset(Path(man["dataset"]))
    reqs = {r.case_id: r for r in read_requests(Path(man["requests"]))}
    con = sqlite3.connect(f"file:{a.ledger.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    calls = [dict(r) for r in con.execute("select * from calls where run_id=? or run_id like ?", (a.run_id, a.run_id + "--eval%"))]
    chks = {r["case_id"]: dict(r) for r in con.execute("select * from checkpoints where run_id=?", (a.run_id,))}
    by_case = collections.defaultdict(list)
    for c in calls:
        by_case[c["case_id"]].append(c)
    csv_rows = {r["case_id"]: r for r in csv.DictReader(io.StringIO(Path(man["out"]).read_text(encoding="utf-8"), newline=""))}
    evals = collections.defaultdict(list)
    for x in json.loads((run / "evaluation-attempt-1.json").read_text(encoding="utf-8")):
        evals[x["case_id"]].append(x)
    obs_index = {}
    for p in (CODE / "runs" / "obs_cache").glob("*.json"):
        r = json.loads(p.read_text(encoding="utf-8"))
        obs_index[r["provenance"]["path"]] = r["provenance"]
    asset_led = {c["response_id"] for c in calls if c["role"] == "asset"}
    asset_cached = {v["response_id"] for v in obs_index.values()}

    total, per_case, all_gaps = collections.Counter(), {}, {}
    trace_files = sorted((run / "traces").glob("*.jsonl"))
    stray = [p.name for p in trace_files if ".attempt-" in p.name]
    for cid, req in sorted(reqs.items()):
        p = run / "traces" / f"{cid}.jsonl"
        if not p.is_file():
            all_gaps[cid] = ["trace file missing"]
            continue
        ev = jl(p)
        rf = json.loads((run / "rows" / f"{cid}.json").read_text(encoding="utf-8"))
        f, gaps, info = audit_case(cid, ev, req, ds, by_case.get(cid, []) + [c for c in by_case.get(cid, []) if False],
                                   rf, csv_rows.get(cid), evals.get(cid, []), chks.get(cid), obs_index)
        ev_calls = [c for c in by_case.get(cid, []) if c["role"] == "evaluator"]
        f["evaluator_calls"] += len(ev_calls)
        total.update(f)
        per_case[cid] = info
        if gaps:
            all_gaps[cid] = gaps
    pub = CODE / "traces" / a.run_id
    pub_diff = [p.name for p in trace_files if not (pub / p.name).is_file() or (pub / p.name).read_bytes() != p.read_bytes()]
    summary = {
        "run_id": a.run_id, "cases": len(reqs), "trace_files": len(trace_files), "stray_attempt_traces": stray,
        "published_traces_identical": not pub_diff, "published_diff": pub_diff[:20],
        "prompt_sha256_matches_manifest": hashlib.sha256(PROMPT.encode()).hexdigest() == man["prompt_sha256"],
        "ledger_calls_by_role": dict(collections.Counter(c["role"] for c in calls)),
        "asset_calls_in_ledger": len(asset_led), "asset_calls_with_cached_observation": len(asset_led & asset_cached),
        "checkpoints": len(chks), "coverage": dict(sorted(total.items())),
        "cases_with_gaps": len(all_gaps), "gap_kinds": dict(collections.Counter(g.split(" for ")[0].split(" at t=")[0][:70]
                                                                                for v in all_gaps.values() for g in v)),
    }
    (out / "trace_audit_summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
    (out / "trace_audit_gaps.json").write_text(json.dumps(all_gaps, indent=1), encoding="utf-8")
    (out / "trajectories.json").write_text(json.dumps(per_case, indent=0, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
