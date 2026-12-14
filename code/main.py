#!/usr/bin/env python3
"""Generate output.csv: one campaign plan per request, produced by the tool-using agent.

  python code/main.py                                   # scored run: dataset/marketing_requests.csv -> output.csv
  python code/main.py --requests dataset/sample_marketing_requests.csv --out code/runs/dev/sample_output.csv
  python code/main.py --mock scripted --run-id mock1     # offline harness test; no API calls (NOT model performance)

Every model call goes through costguard (code/costguard): a paid run needs an envelope the user has
authorized (`python -m costguard authorize <envelope> --note "..."`, run from code/), and is refused
before the first call otherwise. Work is checkpointed per case under code/runs/<run_id>/, so rerunning
with the same --run-id resumes; traces are written per case as JSONL and, for a scored run, published
to code/traces/<run_id>/ for code.zip. The CSV is written only by this program (UTF-8, LF, exact header).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import tomllib
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

CODE = Path(__file__).resolve().parent
REPO = CODE.parent
sys.path.insert(0, str(CODE))

from campaign import media, settings  # noqa: E402
from campaign import plan as planmod  # noqa: E402
from campaign.agent import PROMPT, AccountError, AgentConfig, Trace, is_account_error, run_case  # noqa: E402
from campaign.data import Dataset, read_requests  # noqa: E402
from campaign.tools import Toolbox  # noqa: E402
from costguard import NotAuthorized, open_ledger  # noqa: E402
from costguard.guarded import GuardedResponses  # noqa: E402

HEADER = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json", "creative_recommendations_json",
          "comparisons_json", "evidence_refs_json", "rationale"]
RUNS = CODE / "runs"
OBS_CACHE = RUNS / "obs_cache"
BUDGET = CODE / "config" / "budget.toml"


def parse_args(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dataset", type=Path, default=REPO / "dataset")
    ap.add_argument("--requests", type=Path, default=None, help="default: <dataset>/marketing_requests.csv")
    ap.add_argument("--out", type=Path, default=REPO / "output.csv")
    ap.add_argument("--run-id", default=None, help="reuse to resume; default: timestamped")
    ap.add_argument("--envelope", default="full_run", help="costguard envelope (must be authorized for paid runs)")
    ap.add_argument("--model", default="gpt-6.1-terra")
    ap.add_argument("--escalation-model", default="gpt-6.2-sol", help="'none' disables escalation")
    ap.add_argument("--vision-model", default="gpt-6.1-terra", help="model for cached factual asset observations")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--cases", default="", help="comma-separated case ids (default: all in the request file)")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-eval-reserve", action="store_true", help="do not hold back money for evaluating every case")
    ap.add_argument("--traces-out", type=Path, default=None, help="publish traces here (default for a scored run: code/traces/<run_id>)")
    ap.add_argument("--ledger", type=Path, default=None)
    ap.add_argument("--budget-policy", type=Path, default=BUDGET, help="Costguard policy and generation/evaluation reserve settings")
    ap.add_argument("--require-complete", action="store_true", help="Pause on an incomplete case and keep completed checkpoints without publishing a fallback CSV")
    ap.add_argument("--mock", choices=["scripted"], default=None, help="offline mock model (harness test only)")
    return ap.parse_args(argv)


def mock_ledger(run_dir: Path):
    """A throwaway ledger for an offline mock run, with an auto-authorized 'mock' envelope. Never the real ledger."""
    text = BUDGET.read_text(encoding="utf-8").replace("global_cap_usd = 100.0", "global_cap_usd = 1000000.0")
    text += '\n[envelopes.mock]\nlimit_usd = 1000000.0\npurpose = "offline mock run: no API calls, simulated usage"\n'
    budget = run_dir / "mock_budget.toml"
    budget.write_text(text, encoding="utf-8", newline="\n")
    ledger = open_ledger(run_dir / "mock_ledger.sqlite", budget=budget)
    ledger.authorize("mock", "offline mock run; MockClient makes no network calls")
    return ledger


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(HEADER)
        for r in rows:
            w.writerow([r[k] for k in HEADER])
    os.replace(tmp, path)


def _atomic_json(path: Path, obj) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str), encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def _git_head() -> str | None:
    try:
        return subprocess.run(["git", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10).stdout.strip() or None
    except Exception:
        return None


def main(argv=None, mock_policy=None) -> int:
    """mock_policy: tests only, a policy object for the offline MockClient (requires --mock)."""
    a = parse_args(argv)
    requests_path = a.requests or a.dataset / "marketing_requests.csv"
    reqs = read_requests(requests_path)
    if a.cases:
        want = {c.strip() for c in a.cases.split(",") if c.strip()}
        reqs = [r for r in reqs if r.case_id in want]
    if a.limit:
        reqs = reqs[: a.limit]
    if not reqs:
        print("no requests selected", file=sys.stderr)
        return 2
    run_id = a.run_id or ("mock-" if a.mock else "run-") + dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_dir = RUNS / run_id
    rows_dir, traces_dir = run_dir / "rows", run_dir / "traces"
    rows_dir.mkdir(parents=True, exist_ok=True)
    traces_dir.mkdir(parents=True, exist_ok=True)
    policy_hash = hashlib.sha256(a.budget_policy.read_bytes()).hexdigest()
    requests_hash = hashlib.sha256(requests_path.read_bytes()).hexdigest()
    old_manifest = run_dir / "manifest-1.json"
    if a.require_complete and old_manifest.exists():
        previous = json.loads(old_manifest.read_text(encoding="utf-8"))
        if (previous.get("budget_policy_sha256") != policy_hash or previous.get("requests_sha256") != requests_hash
                or previous.get("selected_cases") != [r.case_id for r in reqs]
                or previous.get("dataset") != str(a.dataset.resolve())):
            print("STOPPED: resume must use the original budget policy, dataset and exact request selection.", file=sys.stderr)
            return 7

    if a.mock:
        from campaign.mock import MockClient, ScriptedPolicy
        ledger, envelope, client = mock_ledger(run_dir), "mock", MockClient(mock_policy or ScriptedPolicy())
        print("MOCK RUN: offline harness test with a scripted mock model. Outputs are NOT model performance.")
    else:
        status = settings.key_status()
        if not status["configured"]:
            print("OPENAI_API_KEY is not configured (environment or code/.env); no call was made.", file=sys.stderr)
            return 2
        ledger, envelope = open_ledger(a.ledger, budget=a.budget_policy), a.envelope
        client = settings.openai_client()
    ledger.recover()
    try:
        ledger.start_run(run_id, envelope, n_requests=len(reqs), note=f"main.py {requests_path.name}")
    except NotAuthorized as e:
        print(f"Refused before any model call: {e}. Authorize the envelope only after explicit approval.", file=sys.stderr)
        return 3
    guard = GuardedResponses(client, ledger, run_id, max_concurrency=a.workers)
    cfg = AgentConfig(model=a.model, escalation_model=None if a.escalation_model == "none" else a.escalation_model)
    ds = Dataset(a.dataset)
    cache = media.ObservationCache(OBS_CACHE)

    reserve = tomllib.loads(a.budget_policy.read_text(encoding="utf-8")).get("reserve_per_case", {})
    gen_floor, eval_floor = float(reserve.get("generation", 0.0)), float(reserve.get("evaluation", 0.0))
    done = {p.stem for p in rows_dir.glob("*.json")}
    todo = [r for r in reqs if r.case_id not in done]
    lock = threading.Lock()
    pending = {"n": len(todo)}
    abort = threading.Event()

    def keep_back() -> float:
        # money the rest of the run still needs: generation of the other unfinished cases + evaluation of all cases
        with lock:
            others = max(0, pending["n"] - 1)
        return round(others * gen_floor + (0 if a.no_eval_reserve else len(reqs) * eval_floor), 4)

    manifest = {"run_id": run_id, "started": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "mock": a.mock,
                "requests": str(requests_path), "requests_sha256": requests_hash, "selected_cases": [r.case_id for r in reqs],
                "n_requests": len(reqs), "model": cfg.model, "escalation_model": cfg.escalation_model,
                "vision_model": a.vision_model, "envelope": envelope, "dataset": str(a.dataset.resolve()), "out": str(a.out.resolve()),
                "workers": a.workers, "argv": sys.argv[1:] if argv is None else list(argv), "git_head": _git_head(),
                "budget_policy": str(a.budget_policy.resolve()),
                "budget_policy_sha256": policy_hash, "require_complete": a.require_complete,
                "prompt_sha256": hashlib.sha256(PROMPT.encode("utf-8")).hexdigest(), "resumed_cases": sorted(done)}
    _atomic_json(run_dir / f"manifest-{len(list(run_dir.glob('manifest-*.json'))) + 1}.json", manifest)

    def one(req):
        if abort.is_set():
            return req.case_id, "skipped"
        tpath = traces_dir / f"{req.case_id}.jsonl"
        if tpath.exists():  # an unfinished earlier attempt: keep it beside the new trace
            tpath.rename(tpath.with_suffix(f".attempt-{dt.datetime.now().strftime('%H%M%S%f')}.jsonl"))
        trace = Trace(tpath)
        t_case = time.monotonic()

        def observer(rel):
            attempts = []

            def journal(entry):
                attempts.append(entry)
                trace.add("asset_attempt", path=rel, **entry)

            t0 = time.monotonic()
            obs = media.observe_asset(guard, cache, ds.root, rel, a.vision_model, journal=journal)
            ids = {e["response_id"] for e in attempts if e.get("response_id")}
            new = [c for c in ledger.calls(run_id) if c["role"] == "asset" and c["response_id"] in ids] if ids else []
            trace.add("asset_observation", path=rel, seconds=round(time.monotonic() - t0, 2), cache_hit=not attempts, observation=obs,
                      calls=[{k: c[k] for k in ("call_id", "step", "model", "status", "response_status", "max_output_tokens", "input_tokens", "cached_tokens", "cache_write_tokens",
                                                 "output_tokens", "reasoning_tokens", "actual_usd", "response_id")} for c in new])
            return obs
        tb = Toolbox(ds, req, obs_cache=cache, obs_model=a.vision_model, observer=observer)
        if abort.is_set():
            return req.case_id, "skipped"
        try:
            res = run_case(guard, ds, req, cfg, trace, tb, keep_back=keep_back)
        except AccountError:
            abort.set()  # not checkpointed: the case reruns once the account is fixed
            raise
        except Exception as e:  # noqa: BLE001 - the case gets an honest no-spend row, the run continues
            if is_account_error(e):  # e.g. raised from a vision call inside a tool
                trace.add("model_error", role="asset", error=f"{type(e).__name__}: {e}")
                abort.set()
                raise AccountError(f"{type(e).__name__}: {e}") from e
            trace.add("harness_error", error=f"{type(e).__name__}: {e}", tb=traceback.format_exc()[-2000:])
            res = {"row": planmod.fallback_row(ds, req, f"internal error {type(e).__name__}"), "status": "error"}
        case_calls = [c for c in ledger.calls(run_id) if c["case_id"] == req.case_id]
        trace.add("case_ledger", calls=[{k: c[k] for k in ("call_id", "role", "step", "model", "status", "response_status",
                                                           "max_output_tokens", "input_tokens", "cached_tokens",
                                                           "cache_write_tokens", "output_tokens", "reasoning_tokens", "actual_usd",
                                                           "response_id", "error")} for c in case_calls],
                  total_usd=round(sum(c["actual_usd"] or 0 for c in case_calls), 6), seconds=round(time.monotonic() - t_case, 1))
        res["retrieved"] = sorted(tb.retrieved)
        res["tool_calls"] = tb.calls
        if a.require_complete and res["status"] not in {"verified", "verified_kept"}:
            held = run_dir / "blocked"
            held.mkdir(exist_ok=True)
            blocked = held / f"{req.case_id}-{dt.datetime.now(dt.timezone.utc):%Y%m%dT%H%M%S%fZ}.json"
            _atomic_json(blocked, res)
            abort.set()
            return req.case_id, "blocked"
        _atomic_json(rows_dir / f"{req.case_id}.json", res)
        row_sha = hashlib.sha256(json.dumps(res["row"], sort_keys=True).encode()).hexdigest()
        ledger.checkpoint(run_id, req.case_id, res["status"], row_sha)
        with lock:
            pending["n"] -= 1
        return req.case_id, res["status"]

    counts: dict[str, int] = {}
    account_error = ""
    with ThreadPoolExecutor(max_workers=max(1, a.workers)) as ex:
        futs = [ex.submit(one, r) for r in todo]
        for f in as_completed(futs):
            try:
                cid, st = f.result()
            except AccountError as e:
                account_error = str(e)
                continue
            counts[st] = counts.get(st, 0) + 1
            print(f"{cid}: {st}", flush=True)
    if abort.is_set():
        ledger.finish_run(run_id)
        blocker = f"provider account refusal ({account_error[:300]})" if account_error else "an incomplete case; see blocked/ and traces/"
        print(f"STOPPED: {blocker}. No CSV was written; completed cases are checkpointed under {run_id}.", file=sys.stderr)
        return 5 if account_error else 7

    rows = []
    for r in reqs:
        rows.append(json.loads((rows_dir / f"{r.case_id}.json").read_text(encoding="utf-8"))["row"])
    write_csv(a.out, rows)
    ledger.finish_run(run_id)

    key = os.environ.get(settings.KEY, "")
    if key:  # never print it; only prove it is absent from everything this run wrote
        leaked = [p.name for p in [a.out, *traces_dir.glob("*.jsonl"), *rows_dir.glob("*.json")] if key in p.read_text(encoding="utf-8", errors="ignore")]
        if leaked:
            print(f"ABORT: the API key value appears in {len(leaked)} run files; they must not be shared.", file=sys.stderr)
            return 4
    scored = (a.dataset.resolve() == (REPO / "dataset").resolve() and requests_path.resolve() == (REPO / "dataset" / "marketing_requests.csv").resolve()
              and not a.cases and not a.limit)
    publish = a.traces_out or (CODE / "traces" / run_id if scored and not a.mock else None)
    if publish:
        publish.mkdir(parents=True, exist_ok=True)
        for p in traces_dir.glob("*.jsonl"):
            shutil.copy2(p, publish / p.name)
    print(f"run {run_id}: {len(rows)} rows -> {a.out}; statuses {counts or 'all resumed'}; traces {traces_dir}"
          + (f"; published {publish}" if publish else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
