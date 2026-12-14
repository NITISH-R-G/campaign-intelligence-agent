"""Offline tests for the corrections made after the scored-v2 audit. No network, no model.

Both directions are covered: a correct plan must survive review unchanged, and a plan that evidence shows to be wrong
must still be corrected. Fixtures are found by querying the dataset, never by naming a case.

Run: .venv/Scripts/python.exe -m unittest discover -s code/tests -p "test_corrections.py" -v
"""
from __future__ import annotations

import json
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
REPO = CODE.parent
for p in (CODE, CODE / "evaluation"):
    sys.path.insert(0, str(p))

from campaign import agent, compute, media, plan as planmod, review  # noqa: E402
from campaign.data import Dataset, read_requests  # noqa: E402
from graders import Evidence  # noqa: E402

DATA = REPO / "dataset"
DS = Dataset(DATA)
EV = Evidence(DATA)
REQS = read_requests(DATA / "marketing_requests.csv")


def export_cells():
    """(request, ad, scope) whose delivery has a dashboard export newer than a non-export report at the cutoff."""
    out = []
    for req in REQS:
        for d in DS.deliveries(req.case_id, req.as_of):
            rows = DS.outcome_history([d["delivery_id"]], req.as_of, req.success_event)
            if len(rows) > 1 and compute.EXPORT_REPORT.search(rows[-1]["measurement_definition"] or ""):
                out.append((req, d, rows))
    return out


class ReportAuthority(unittest.TestCase):
    def test_export_never_supersedes_but_is_used_when_alone(self):
        signed = {"report_id": "a", "measurement_definition": "Signed reconciliation."}
        export = {"report_id": "b", "measurement_definition": "Operational dashboard export."}
        newer = {"report_id": "c", "measurement_definition": None}
        self.assertEqual(compute.authoritative([signed, export])["report_id"], "a")
        self.assertEqual(compute.authoritative([signed, export, newer])["report_id"], "c")
        self.assertEqual(compute.authoritative([export])["report_id"], "b")

    def test_solver_tool_and_grader_agree_on_the_signed_report(self):
        cases = export_cells()
        self.assertTrue(cases, "the dataset is expected to contain this trap")
        for req, d, rows in cases:
            want = [r for r in rows if not compute.EXPORT_REPORT.search(r["measurement_definition"] or "")][-1]
            m = compute.cell_metrics(DS, req, d["ad_id"], d["scope_id"])
            self.assertIn(want["report_id"], m["sources"]["outcome_reports"])
            self.assertNotIn(rows[-1]["report_id"], m["sources"]["outcome_reports"])
            self.assertTrue(any(rows[-1]["report_id"] in n for n in m["notes"]), "the model must be told about the export")
            self.assertEqual(EV.outcome_report(d["delivery_id"], req.success_event, req.as_of)["report_id"], want["report_id"])


def row(amount, status="confirmed", value=2.0, ad="ad_1"):
    return {"allocations_json": json.dumps([{"ad_variant_id": ad, "scope": {"scope_id": "scope_1"}, "allocation_usd": amount}]
                                           if amount else []),
            "unallocated_budget_usd": str(100 - amount),
            "decision_metrics_json": json.dumps([{"ad_variant_id": ad, "scope": {"scope_id": "scope_1"},
                                                  "primary": {"status": status, "value": value},
                                                  "secondary": {"status": "confirmed", "value": 5.0}}])}


def cand(n, r, defs=(), notes=(), rejected=0, role="agent"):
    return {"n": n, "role": role, "row": r, "defs": list(defs), "notes": list(notes), "rejected_before": rejected}


DOUBT = {"kind": "unsupported_claim", "severity": "uncertain", "backed": False}
CONTRADICTION = {"kind": "unsupported_claim", "severity": "contradicted", "backed": True, "evidence": "rejection rate was 14.2%"}
WORDING = {"kind": "missing_figure"}  # deterministic findings carry no flag and count as backed


class Selection(unittest.TestCase):
    def test_doubt_cannot_unfund(self):
        sel = agent.select_candidate([cand(1, row(100), [DOUBT]), cand(2, row(0), [], role="repair")])
        self.assertEqual(sel["chosen"], 1)
        self.assertFalse(sel["table"][1]["supported"])

    def test_doubt_cannot_downgrade_a_settled_metric(self):
        sel = agent.select_candidate([cand(1, row(100), [DOUBT]), cand(2, row(100, "unavailable", None), [], role="repair")])
        self.assertEqual(sel["chosen"], 1)

    def test_unanswered_ask_alone_does_not_justify_moving_money(self):
        sel = agent.select_candidate([cand(1, row(100), [WORDING]), cand(2, row(0), [], role="repair")])
        self.assertEqual(sel["chosen"], 1)

    def test_unanswered_ask_may_add_money_but_never_move_or_remove_it(self):
        ask = {"kind": "missing_answer", "severity": "unanswered", "backed": True}
        adds = agent.select_candidate([cand(1, row(0), [ask]), cand(2, row(100), [], role="repair")])
        self.assertEqual(adds["chosen"], 2)
        moves = agent.select_candidate([cand(1, row(100), [ask]), cand(2, row(100, ad="ad_2"), [], role="repair")])
        self.assertEqual(moves["chosen"], 1)

    def test_doubt_alone_cannot_add_money(self):
        self.assertEqual(agent.select_candidate([cand(1, row(0), [DOUBT]), cand(2, row(100), [], role="repair")])["chosen"], 1)

    def test_evidence_backed_contradiction_does_change_the_decision(self):
        sel = agent.select_candidate([cand(1, row(100), [CONTRADICTION]), cand(2, row(0), [], role="repair")])
        self.assertEqual(sel["chosen"], 2)

    def test_code_finding_and_code_question_justify_a_change(self):
        code = {"kind": "unsupported_status", "backed": True, "decision": True}
        self.assertEqual(agent.select_candidate([cand(1, row(100), [code]), cand(2, row(0))])["chosen"], 2)
        note = "Not evaluated before concluding: ad_2/scope_1 delivered in eligible scopes."
        self.assertEqual(agent.select_candidate([cand(1, row(100), notes=[note]), cand(2, row(100, ad="ad_2"))])["chosen"], 2)

    def test_verification_rejection_justifies_a_change(self):
        sel = agent.select_candidate([cand(1, row(100), [DOUBT]), cand(2, row(50), rejected=1)])
        self.assertEqual(sel["chosen"], 2)

    def test_wording_fix_with_same_decision_is_preferred(self):
        sel = agent.select_candidate([cand(1, row(100), [WORDING]), cand(2, row(100), [], role="repair")])
        self.assertEqual(sel["chosen"], 2)


class _Guard:
    def __init__(self, findings):
        self.findings = findings

    def create(self, **kw):
        class R:
            output_text = json.dumps({"findings": self.findings})
            id = "resp_test"
        return R()


class CriticFilter(unittest.TestCase):
    def test_contradiction_needs_a_verbatim_evidence_quote(self):
        req = REQS[0]
        out = {k: "" for k in ("allocations_json", "unallocated_budget_usd", "decision_metrics_json",
                               "creative_recommendations_json", "comparisons_json")}
        out["rationale"] = "Fund the first creative because it has the lowest confirmed cost."
        support = review.Support()
        support.add_text("delivery_1 spend 10.00; the rejection rate was 14.2% in the signed report")
        base = {"kind": "unsupported_claim", "severity": "contradicted", "quote": "it has the lowest confirmed cost",
                "problem": "p", "fix": "reword the sentence"}
        kept, dropped, _ = review.critic(_Guard([{**base, "evidence": "rejection rate was 14.2%"},
                                                 {**base, "evidence": "an invented record says otherwise"}]),
                                         req, out, {}, "m", 0, "critic1", support=support)
        self.assertEqual([k["severity"] for k in kept], ["contradicted", "uncertain"])
        self.assertEqual([k["backed"] for k in kept], [True, False])
        self.assertIn("advisory", review.feedback(kept)[1])


class StatusAndAssembly(unittest.TestCase):
    def _settled_cell(self):
        for req in REQS:
            for d in DS.deliveries(req.case_id, req.as_of):
                m = compute.cell_metrics(DS, req, d["ad_id"], d["scope_id"])
                if m["primary"]["status"] == "confirmed" and m["primary"]["value"] is not None:
                    return req, d, m
        self.fail("no settled cell found")

    def test_downgrade_needs_a_visible_record(self):
        req, d, m = self._settled_cell()
        cell = {"ad_id": d["ad_id"], "scope_id": d["scope_id"], "primary_status_override": "unavailable"}
        flagged = review.status_checks(DS, req, {"metric_cells": [{**cell, "status_reason": "the definition cannot be verified"}]})
        self.assertEqual([f["kind"] for f in flagged], ["unsupported_status"])
        cited = {**cell, "status_reason": f"{m['sources']['outcome_reports'][0]} is superseded"}
        self.assertEqual(review.status_checks(DS, req, {"metric_cells": [cited]}), [])

    def test_confirmed_override_cannot_create_a_value(self):
        found = 0
        for req in REQS:
            for d in DS.deliveries(req.case_id, req.as_of):
                m = compute.cell_metrics(DS, req, d["ad_id"], d["scope_id"])
                if m["qualifying_outcomes"] != 0 or req.objective != "cost_per_outcome":
                    continue
                row_, _ = planmod.assemble(DS, req, {"allocation": {"order": []}, "metric_cells": [
                    {"ad_id": d["ad_id"], "scope_id": d["scope_id"], "primary_status_override": "confirmed"}]})
                got = json.loads(row_["decision_metrics_json"])[0]["primary"]
                self.assertEqual((got["status"], got["value"]), ("unavailable", None))
                found += 1
                break
            if found:
                return
        self.skipTest("no zero-outcome cell in this dataset")


class Truncation(unittest.TestCase):
    def test_only_unusable_calls_are_retried(self):
        self.assertTrue(agent._truncated_call([{"type": "reasoning"}]))
        self.assertTrue(agent._truncated_call([{"type": "function_call", "arguments": '{"a": [1, 2'}]))
        self.assertFalse(agent._truncated_call([{"type": "function_call", "arguments": '{"a": 1}'}]))


class Timestamps(unittest.TestCase):
    def test_clock_times_on_screen_are_not_video_positions(self):
        from graders import timestamps_ms
        for parse in (planmod._timestamps, timestamps_ms):
            self.assertEqual(parse("00:04.485: the dialog shows Weekly, 10:00 AM and Friday"), [4485])
            self.assertEqual(parse("00:05 shows the selector; 00:06 shows the 11:10-11:15 slot"), [5000, 6000])
            self.assertEqual(parse("shows 9:00 pm"), [])
            self.assertEqual(parse("00:03-00:04, then 01:20"), [3000, 4000, 80000])


class VisionLock(unittest.TestCase):
    def test_concurrent_workers_observe_one_file_once_and_retry_a_cut_reply(self):
        rel = next(p for p in sorted((DATA / "media").rglob("*.jpg"))).relative_to(DATA).as_posix()
        calls = []

        class Client:
            def create(self, **kw):
                calls.append(kw["max_output_tokens"])
                time.sleep(0.05)

                class R:
                    output_text = ('{"summary": "cut' if len(calls) == 1 else
                                   '{"kind":"image","summary":"ok","on_screen_text":[],"elements":[],"timeline":[]}')
                    id = "resp_test"
                return R()

        tmp = Path(tempfile.mkdtemp())
        try:
            cache, client, got = media.ObservationCache(tmp), Client(), []
            threads = [threading.Thread(target=lambda: got.append(media.observe_asset(client, cache, DATA, rel, "m")))
                       for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
            self.assertEqual(calls, [1600, 2400])
            self.assertEqual({g["observation"]["summary"] for g in got}, {"ok"})
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
