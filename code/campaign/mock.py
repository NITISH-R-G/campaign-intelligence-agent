"""OFFLINE MOCK of the Responses API, for harness tests only. It makes no network calls and its outputs
are NOT model performance.

`MockClient` mimics `client.responses.with_raw_response.create(**params)`. A policy object decides
each response from the request params, so the real agent loop, tools, assembly, verification, ledger
and traces all run unchanged. Token usage is estimated from the request size and is labelled simulated.

Policies:
  ScriptedPolicy - generic and naive: computes metrics for every delivered cell, funds passing
                   confirmed cells in objective order, analyzes completed comparisons, submits.
                   It reads only the case packet and tool results (never references).
  Test policies (oracle replays, fault injection) live in code/tests/, not here.
"""
from __future__ import annotations

import itertools
import json
import threading
from types import SimpleNamespace

_ids = itertools.count(1)
_lock = threading.Lock()


def _nid(prefix):
    with _lock:
        return f"{prefix}_mock_{next(_ids)}"


def fcall(name, args):
    return {"type": "function_call", "name": name, "arguments": json.dumps(args), "call_id": _nid("call"), "id": _nid("fc"),
            "status": "completed"}


def message(text):
    return {"type": "message", "role": "assistant", "id": _nid("msg"), "status": "completed",
            "content": [{"type": "output_text", "text": text, "annotations": []}]}


def _size(obj) -> int:
    return len(json.dumps(obj, default=str))


class MockClient:
    """Drop-in for openai.OpenAI(max_retries=0) as used by costguard.GuardedResponses."""

    def __init__(self, policy):
        self.max_retries = 0
        self.policy = policy
        outer = self

        class _Raw:
            def create(self, **params):
                resp = outer._respond(params)
                return SimpleNamespace(parse=lambda: resp, headers={"x-ratelimit-remaining-tokens": "mock"})
        self.responses = SimpleNamespace(with_raw_response=_Raw())

    def _respond(self, params):
        out = self.policy(params)
        if isinstance(out, str):
            output, text = [message(out)], out
        else:
            output, text = out, "".join(c["text"] for o in out if o["type"] == "message" for c in o["content"])
        in_tok = _size(params.get("input")) // 4 + _size(params.get("tools") or []) // 4
        out_tok = min(params.get("max_output_tokens", 1000), _size(output) // 4 + 50)
        usage = SimpleNamespace(input_tokens=in_tok, output_tokens=out_tok,
                                input_tokens_details=SimpleNamespace(cached_tokens=0, cache_write_tokens=0),
                                output_tokens_details=SimpleNamespace(reasoning_tokens=0))
        return SimpleNamespace(id=_nid("resp"), model=params["model"], service_tier="default", status="completed",
                               output=output, output_text=text, usage=usage)


def _fmt_name(params):
    return (((params.get("text") or {}).get("format")) or {}).get("name")


def default_structured(params):
    """Canned structured outputs for the non-agent roles."""
    name = _fmt_name(params)
    if name == "asset_observation":
        return json.dumps({"kind": "image", "summary": "MOCK observation (offline test; not a real description)",
                           "on_screen_text": [], "elements": [], "timeline": []})
    if name == "plan_review":
        return json.dumps({"findings": []})
    if name == "semantic_verdict":
        crit = ["creative_claims", "comparison_attribution", "test_design", "objective_fit", "rationale"]
        return json.dumps({"criteria": [{"criterion": c, "verdict": "unknown", "reason": "MOCK judge: offline test, no judgment made",
                                         "quote": None} for c in crit], "summary": "MOCK"})
    return None


class ScriptedPolicy:
    """Naive offline driver of the real agent loop. Deterministic; reads only what the agent loop sends."""

    def __call__(self, params):
        s = default_structured(params)
        if s is not None:
            return s
        items = params["input"]
        packet = json.loads(next(i["content"] for i in items if isinstance(i, dict) and i.get("role") == "user"))
        req = packet["request"]
        results = {}
        calls = {i["call_id"]: i for i in items if isinstance(i, dict) and i.get("type") == "function_call"}
        for i in items:
            if isinstance(i, dict) and i.get("type") == "function_call_output":
                name = calls[i["call_id"]]["name"]
                out = i["output"] if isinstance(i["output"], str) else i["output"][0]["text"]
                val = json.loads(out)
                if isinstance(val, dict) and set(val) == {"error"}:
                    continue  # a tool error (e.g. malformed arguments): the call is retried below
                results.setdefault(name, []).append(val)
        if "submit_plan" in results:  # a rejected plan: resubmit without the cells it complained about
            return [fcall("submit_plan", self._plan(packet, results, drop=results["submit_plan"][-1].get("problems", [])))]
        if "compute_cell_metrics" not in results:
            cells = sorted({(d["ad_id"], d["scope_id"]) for d in packet["deliveries"]})
            calls_out = [fcall("compute_cell_metrics", {"cells": [{"ad_id": a, "scope_id": s, "value_per_outcome_usd": None,
                                                                    "outcome_report_ids": []} for a, s in cells]})]
            calls_out += [fcall("analyze_comparison", {"comparison_id": c}) for c in packet["completed_comparisons"]]
            return calls_out
        return [fcall("submit_plan", self._plan(packet, results))]

    def _plan(self, packet, results, drop=()):
        req = packet["request"]
        metrics = results["compute_cell_metrics"][-1]
        elig = {s["scope_id"] for s in packet["client_scopes"] if s["eligible"]}
        ok = [m for m in metrics if m["scope_id"] in elig and m["primary"]["status"] == "confirmed" and m["secondary"]["meets_limit"]]
        sign = 1 if req["objective"] == "cost_per_outcome" else -1
        ok.sort(key=lambda m: (sign * (m["primary"]["value"] if req["objective"] != "net_value" else m["primary"]["value"] / max(m["spend_usd"], 1)),
                               m["ad_id"], m["scope_id"]))
        ok = [m for m in ok if not any(f"{m['ad_id']}/{m['scope_id']}" in p for p in drop)]
        comps = []
        for c in results.get("analyze_comparison", []):
            if "arms" not in c:
                continue
            comps.append({"status": "analyzed", "comparison_id": c["comparison_id"], "arms": [a["arm_id"] for a in c["arms"]],
                          "varied": [c["changed_element"]], "held_fixed": [c["held_fixed"]], "decision_rule": None, "test_cost": None,
                          "finding": "MOCK: " + "; ".join(f"{a['arm_id']} spent {a['spend_usd']} for {a['qualifying_outcomes']} outcomes"
                                                         for a in c["arms"])})
        return {"allocation": {"order": [{"ad_id": m["ad_id"], "scope_id": m["scope_id"], "max_usd": None, "increment_usd": None,
                                          "reason": "MOCK ordering by objective"} for m in ok],
                               "shared_caps": [], "limit_policy": "in_force_at_deadline"},
                "metric_cells": [{"ad_id": m["ad_id"], "scope_id": m["scope_id"], "value_per_outcome_usd": None, "outcome_report_ids": [],
                                  "primary_status_override": None, "secondary_status_override": None, "status_reason": None} for m in metrics],
                "creative_recommendations": [], "comparisons": comps, "evidence_refs": [],
                "rationale": "MOCK RUN (offline harness test, not a model decision): funds passing confirmed cells in objective order.",
                "requirements": [{"ask": req["question"][:80], "answer": "MOCK: funds passing confirmed cells in objective order.",
                                  "where": "rationale"}],
                "review_responses": []}
