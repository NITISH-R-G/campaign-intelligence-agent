"""Render evaluation/usage_report.md from the ledger for the run that produced output.csv.

Covers every field problem_statement.md §Token Usage requires: providers and model names, model calls,
input and output tokens, total tokens, average tokens per request, estimated total cost and cost per
request (averages divide by the number of requests in the run), per-model breakdowns plus overall totals.
Also reports cached, cache-write and reasoning tokens, failed and orphaned calls, and the output.csv hash.
"""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from pathlib import Path

from .ledger import Ledger


def _charged(c: dict) -> float:
    if c["status"] == "settled":
        return c["actual_usd"] or 0.0
    if c["status"] == "failed_unbilled":
        return 0.0
    return max(c["reserved_usd"], c["actual_usd"] or 0.0)


def render(ledger: Ledger, run_id: str, output_csv: Path | None = None, n_requests: int | None = None,
           trace_dir: Path | None = None, judge_attempt_ids: list[str] | None = None) -> str:
    run = ledger.run(run_id)
    if run is None:
        raise KeyError(run_id)
    calls = ledger.calls(run_id)
    for attempt in judge_attempt_ids or []:
        calls.extend(ledger.calls(attempt))
    n = n_requests or run.get("n_requests") or len({c["case_id"] for c in calls if c["case_id"]})
    by_model: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    by_role: dict[str, dict] = defaultdict(lambda: defaultdict(float))
    for c in calls:
        for agg in (by_model[c["model"]], by_role[c["role"]]):
            agg["calls"] += 1
            agg["settled"] += c["status"] == "settled"
            agg["input"] += c["input_tokens"] or 0
            agg["cached"] += c["cached_tokens"] or 0
            agg["cache_write"] += c["cache_write_tokens"] or 0
            agg["output"] += c["output_tokens"] or 0
            agg["reasoning"] += c["reasoning_tokens"] or 0
            agg["usd"] += _charged(c)
    tot = defaultdict(float)
    for m in by_model.values():
        for k, v in m.items():
            tot[k] += v
    unsettled = [c for c in calls if c["status"] != "settled"]
    lines = [
        "# Token usage and cost report", "",
        f"Run `{run_id}` (envelope `{run['envelope']}`, started {run['started_at']}, status {run['status']}).",
        f"Requests in the run: **{n}**. Provider: **OpenAI** (Responses API). Prices: {ledger.prices.source} "
        f"(retrieved {ledger.prices.retrieved}); costs are estimates computed from the token usage the API reported.",
    ]
    if output_csv is not None and Path(output_csv).is_file():
        lines.append(f"`output.csv` produced by this run: sha256 `{hashlib.sha256(Path(output_csv).read_bytes()).hexdigest()}`.")
    if judge_attempt_ids:
        lines.append("Additional judge attempts for this CSV: " + ", ".join(f"`{n}`" for n in judge_attempt_ids) + ".")
    lines += ["", "## Totals", "",
              "| Metric | Value |", "|---|---|",
              f"| Model calls | {int(tot['calls'])} ({int(tot['settled'])} completed, {len(unsettled)} failed or unsettled) |",
              f"| Input tokens | {int(tot['input']):,} (cached {int(tot['cached']):,}; cache-write {int(tot['cache_write']):,}) |",
              f"| Output tokens | {int(tot['output']):,} (reasoning {int(tot['reasoning']):,}) |",
              f"| Total tokens | {int(tot['input'] + tot['output']):,} |",
              f"| Average tokens per request | {((tot['input'] + tot['output']) / n if n else 0):,.0f} |",
              f"| Estimated total cost | ${tot['usd']:.4f} |",
              f"| Estimated cost per request | ${(tot['usd'] / n if n else 0):.5f} |", "",
              "## Per model", "",
              "| Model | Calls | Input tokens | Cached | Cache-write | Output tokens | Reasoning | Total tokens | Est. cost |",
              "|---|---|---|---|---|---|---|---|---|"]
    for m, a in sorted(by_model.items()):
        lines.append(f"| {m} | {int(a['calls'])} | {int(a['input']):,} | {int(a['cached']):,} | {int(a['cache_write']):,} | "
                     f"{int(a['output']):,} | {int(a['reasoning']):,} | {int(a['input'] + a['output']):,} | ${a['usd']:.4f} |")
    lines.append(f"| **All models** | {int(tot['calls'])} | {int(tot['input']):,} | {int(tot['cached']):,} | {int(tot['cache_write']):,} | "
                 f"{int(tot['output']):,} | {int(tot['reasoning']):,} | {int(tot['input'] + tot['output']):,} | ${tot['usd']:.4f} |")
    lines += ["", "## Per role (agent, evaluator and retries are all included)", "",
              "| Role | Calls | Input tokens | Output tokens | Est. cost |", "|---|---|---|---|---|"]
    for r, a in sorted(by_role.items()):
        lines.append(f"| {r} | {int(a['calls'])} | {int(a['input']):,} | {int(a['output']):,} | ${a['usd']:.4f} |")
    if unsettled:
        lines += ["", "## Failed or unsettled calls", "",
                  "Counted at their full reservation unless the API rejected them before processing.", "",
                  "| Call | Case | Role | Model | Status | Charged | Error |", "|---|---|---|---|---|---|---|"]
        for c in unsettled:
            lines.append(f"| {c['call_id']} | {c['case_id']} | {c['role']} | {c['model']} | {c['status']} | ${_charged(c):.4f} | "
                         f"{(c['error'] or '').replace('|', '/')[:120]} |")
    if trace_dir is not None:
        lines += local_media_usage(trace_dir)
    return "\n".join(lines) + "\n"


def local_media_usage(trace_dir: Path) -> list[str]:
    observations = defaultdict(int)
    for path in trace_dir.glob("*.jsonl"):
        with path.open(encoding="utf-8") as events:
            for line in events:
                event = json.loads(line)
                if event.get("event") != "tool" or event.get("name") not in {"inspect_audio", "inspect_language"}:
                    continue
                result = json.loads(event["result"])
                if not isinstance(result, dict):
                    continue
                if event["name"] == "inspect_language":
                    observations["language"] += 1
                    observations["ocr"] += sum("method" in f for f in result.get("on_screen", []))
                    result = result.get("spoken") or {}
                for record in result.get("assets", []):
                    name = (record.get("provenance") or {}).get("asr_model")
                    if not name:
                        continue
                    observations[f"{name}:observations"] += 1
                    if record.get("cache_hit"):
                        observations[f"{name}:cache"] += 1
                        continue
                    for stream in record.get("streams", []):
                        observations[f"{name}:failures"] += int(stream.get("speech_status") == "transcription_failed")
                        observations[f"{name}:calls"] += stream.get("asr_invocations", 0)
                        observations[f"{name}:tokens"] += stream.get("asr_decoder_tokens", 0)
    if not observations:
        return []
    lines = ["", "## Local media inference", "",
             "Local media uses audio and image observations and does not incur API charges. Local decoder tokens, when available, "
             "are reported separately from provider-metered token totals.", ""]
    if "language" in observations:
        lines.append(f"- Lingua 2.2 local language queries: {observations['language']}. "
                     f"Local Tesseract OCR observations: {observations['ocr']}. These tools do not meter input or output tokens.")
    for name in sorted(k.removesuffix(":observations") for k in observations if k.endswith(":observations")):
        lines.append(f"- SYSTRAN faster-whisper `{name}`: {observations[f'{name}:calls']} completed decoder invocations, "
                     f"{observations[f'{name}:tokens']} decoded tokens returned, {observations[f'{name}:failures']} failed streams, "
                     f"and {observations[f'{name}:cache']} cached asset reads. Input is audio and has no metered tokens.")
    return lines
