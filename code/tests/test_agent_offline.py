"""Offline acceptance tests for the agent harness. NO network, NO model: every model response comes from a
test policy driving the real loop, tools, assembly, verification, ledger, checkpoints and traces.
Mock outputs are NOT model performance.

Run: .venv/Scripts/python.exe -m unittest discover -s code/tests -p "test_agent_offline.py" -v
"""
from __future__ import annotations

import copy
import datetime as dt
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
REPO = CODE.parent
for p in (CODE, CODE / "evaluation", CODE / "evaluation" / "synthetic"):
    sys.path.insert(0, str(p))

import importlib.util as _ilu  # noqa: E402
_spec = _ilu.spec_from_file_location("campaign_runner", CODE / "main.py")
runner = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(runner)
from campaign import compute, media, settings  # noqa: E402
from campaign.data import Dataset, Request, read_requests  # noqa: E402
from campaign.mock import ScriptedPolicy, fcall, message  # noqa: E402
from campaign.tools import Toolbox  # noqa: E402
from graders import Evidence, grade_row  # noqa: E402
from reference_rows import reference_row  # noqa: E402
from suite import load_samples, load_synthetic  # noqa: E402

_evaluator_spec = _ilu.spec_from_file_location("campaign_evaluator_test", CODE / "evaluation" / "main.py")
evaluator = _ilu.module_from_spec(_evaluator_spec)
_evaluator_spec.loader.exec_module(evaluator)

DATA = REPO / "dataset"
SYN = CODE / "evaluation" / "synthetic" / "data"
HELD = CODE / "evaluation" / "heldout" / "data"


def setUpModule():
    global RUNS, _test_runs
    _test_runs = tempfile.TemporaryDirectory(prefix="december-offline-runs-", ignore_cleanup_errors=True)
    RUNS = Path(_test_runs.name)
    runner.RUNS = evaluator.RUNS = RUNS
    runner.OBS_CACHE = RUNS / "obs_cache"


def tearDownModule():
    runner.RUNS = evaluator.RUNS = CODE / "runs"
    runner.OBS_CACHE = runner.RUNS / "obs_cache"
    _test_runs.cleanup()


def ensure_heldout():
    if not (HELD / "marketing_requests.csv").exists():
        subprocess.run([sys.executable, str(CODE / "evaluation" / "heldout" / "build.py")], check=True)


def ensure_synthetic():
    if not (SYN / "ads.sqlite").is_file():
        import build
        build.build(DATA, SYN)


def run(run_id, requests, dataset=DATA, policy=None, extra=()):
    shutil.rmtree(RUNS / run_id, ignore_errors=True)
    out = RUNS / run_id / "output.csv"
    rc = runner.main(["--mock", "scripted", "--run-id", run_id, "--dataset", str(dataset), "--requests", str(requests),
                      "--out", str(out), "--workers", "4", *extra], mock_policy=policy)
    return rc, out


def rows_of(out):
    import csv
    import io
    return {r["case_id"]: r for r in csv.DictReader(io.StringIO(out.read_text(encoding="utf-8"), newline=""))}


def trace(run_id, cid):
    return [json.loads(l) for l in (RUNS / run_id / "traces" / f"{cid}.jsonl").read_text(encoding="utf-8").splitlines()]


def test_strict_generation_preserves_blocker_without_publishing_fallback():
    rc, out = run("strict-incomplete", DATA / "sample_marketing_requests.csv",
                  policy=lambda _params: [message("Unable to submit a plan.")],
                  extra=("--cases", "case_04", "--require-complete"))
    assert rc == 7
    assert not out.exists()
    assert list((RUNS / "strict-incomplete" / "blocked").glob("case_04-*.json"))
    assert not list((RUNS / "strict-incomplete" / "rows").glob("*.json"))
    assert evaluator.main(["--run-id", "strict-incomplete", "--semantic", "off", "--require-complete"]) == 7


# ------------------------------------------------------------------------------------------ test policies
class OracleReplay:
    """TEST ONLY. Replays a REFERENCE answer through submit_plan, to prove the real tool/assembly layer can
    express every reference plan exactly. It reads references, so it can never be used for scored runs."""

    def __init__(self, gold_rows: dict, value_terms: dict | None = None):
        self.gold, self.value_terms = gold_rows, value_terms or {}

    def __call__(self, params):
        packet = json.loads(next(i["content"] for i in params["input"] if isinstance(i, dict) and i.get("role") == "user"))
        req = packet["request"]
        g = self.gold[req["case_id"]]
        J = lambda c: json.loads(g[c])  # noqa: E731
        vt = self.value_terms.get(req["case_id"], {})
        plan = {
            "allocation": {"order": [{"ad_id": a["ad_variant_id"], "scope_id": a["scope"]["scope_id"], "max_usd": float(a["allocation_usd"]),
                                      "increment_usd": None, "reason": "reference replay"} for a in J("allocations_json")],
                           "shared_caps": [], "limit_policy": "in_force_at_deadline"},
            "metric_cells": [{"ad_id": m["ad_variant_id"], "scope_id": m["scope"]["scope_id"], "value_per_outcome_usd": vt.get(m["ad_variant_id"]),
                              "outcome_report_ids": [], "primary_status_override": m["primary"]["status"],
                              "secondary_status_override": m["secondary"]["status"], "status_reason": "reference replay"}
                             for m in J("decision_metrics_json")],
            "creative_recommendations": [{"ad_variant_id": c.get("ad_variant_id"), "element": c["element"], "proposed_change": c["proposed_change"],
                                          "reference": c.get("reference"), "reason": c.get("reason"), "source_id": c.get("source_id")}
                                         for c in J("creative_recommendations_json")],
            "comparisons": [], "evidence_refs": [{"source_id": e["source_id"], "detail": e.get("detail", "")} for e in J("evidence_refs_json")],
            "rationale": g["rationale"]}
        for c in J("comparisons_json"):
            tc = None
            if "estimated_cost_usd" in c:
                equal_arm_cost = float(c["estimated_cost_usd"]) / 2
                tc = {"arm_media_usd": [equal_arm_cost, equal_arm_cost], "one_time_fees_usd": 0.0, "start_date": None,
                      "delivery_days": None, "review_days": None, "use_by_date": None}
                if "fits_deadline" in c:  # encode the reference timing outcome
                    d = dt.date.fromisoformat(req["decision_deadline"])
                    tc.update(start_date=d.isoformat(), delivery_days=7 if c["fits_deadline"] is False else 0, review_days=0,
                              use_by_date=(d + dt.timedelta(days=1)).isoformat())
            plan["comparisons"].append({"status": c["status"], "comparison_id": c.get("comparison_id"), "arms": c["arms"],
                                        "varied": c.get("varied", []), "held_fixed": c.get("held_fixed", []),
                                        "finding": c.get("finding"), "decision_rule": c.get("decision_rule"), "test_cost": tc})
        return [fcall("submit_plan", plan)]


class Sequence:
    """TEST ONLY. Returns canned outputs in order (one per model call), for fault injection."""

    def __init__(self, outputs):
        self.outputs, self.n = list(outputs), 0

    def __call__(self, params):
        out = self.outputs[min(self.n, len(self.outputs) - 1)]
        self.n += 1
        return out(params) if callable(out) else out


class PreferOrder(ScriptedPolicy):
    """TEST ONLY. Same evidence-gathering as ScriptedPolicy, but ranks cells in a different (deliberately
    reversed) order: shows the allocation follows the model's choice, not a fixed code path."""

    def _plan(self, packet, results, drop=()):
        p = super()._plan(packet, results, drop)
        p["allocation"]["order"] = list(reversed(p["allocation"]["order"]))
        return p


# ------------------------------------------------------------------------------------------ tests
class Media(unittest.TestCase):
    def test_real_image_and_video_frames(self):
        ds = Dataset(DATA)
        vid = ds.q("SELECT ad_id, campaign_id, media_path FROM ads.ads WHERE media_path LIKE '%.mp4%' LIMIT 1")[0]
        img = ds.q("SELECT ad_id, media_path FROM ads.ads WHERE media_path LIKE '%.jpg%' LIMIT 1")[0]
        vpath = ds.media_path([m for m in vid["media_path"].split("\n") if m.endswith(".mp4")][0])
        dur = media.video_duration_ms(str(vpath))
        self.assertGreater(dur, 500)
        f0, f1 = media.video_frame_jpeg(vpath, 0), media.video_frame_jpeg(vpath, dur // 2)
        for b in (f0, f1):
            self.assertTrue(b.startswith(b"\xff\xd8"), "JPEG bytes from a real decoded frame")
        self.assertNotEqual(f0, f1, "different timestamps give different frames")
        ib = media.image_jpeg(ds.media_path(img["media_path"].split("\n")[0]))
        from PIL import Image
        import io
        w, h = Image.open(io.BytesIO(ib)).size
        self.assertLessEqual(max(w, h), media.MAX_SIDE)
        req = next(r for r in read_requests(DATA / "sample_marketing_requests.csv") if r.campaign_id == vid["campaign_id"]) \
            if any(r.campaign_id == vid["campaign_id"] for r in read_requests(DATA / "sample_marketing_requests.csv")) else None
        if req is None:
            r0 = read_requests(DATA / "sample_marketing_requests.csv")[0]
            req = Request(**{**r0.as_dict(), "campaign_id": vid["campaign_id"]})
        tb = Toolbox(ds, req)
        text, parts = tb.dispatch("inspect_creative", {"ad_id": vid["ad_id"], "include_images": True, "frames_ms": [0, 1000]})
        imgs = [p for p in parts if p["type"] == "input_image"]
        self.assertEqual(len(imgs), 2)
        self.assertTrue(imgs[0]["image_url"].startswith("data:image/jpeg;base64,"))
        self.assertEqual(json.loads(text)["images_attached"], 2)


class Traps(unittest.TestCase):
    """The three major traps, on the agent's own tools (synthetic tasks with hand-derived answers)."""

    @classmethod
    def setUpClass(cls):
        ensure_synthetic()
        cls.ds = Dataset(SYN)
        cls.reqs = {r.case_id: r for r in read_requests(SYN / "marketing_requests.csv")}

    def test_pending_is_not_zero_and_zero_is_confirmed(self):
        r = self.reqs["case_9001"]
        cells = {(d["ad_id"], d["scope_id"]) for d in self.ds.deliveries(r.case_id, r.as_of)}
        stat = {c: compute.cell_metrics(self.ds, r, *c)["primary"] for c in cells}
        pend = [v for v in stat.values() if v["status"] == "pending"]
        self.assertTrue(pend and all(v["value"] is None for v in pend), "pending -> null, never 0")

    def test_revision_and_cutoff(self):
        r = self.reqs["case_9002"]
        cells = {(d["ad_id"], d["scope_id"]) for d in self.ds.deliveries(r.case_id, r.as_of)}
        used = {rid for c in cells for rid in compute.cell_metrics(self.ds, r, *c)["sources"]["outcome_reports"]}
        self.assertNotIn("outcome-report_9012", used, "a report filed after as_of is never used")
        for rid in used:
            self.assertLessEqual(self.ds.resolve(rid)[0]["reported_on"], r.as_of)

    def test_future_limit_not_applied_and_zero_limit_binds(self):
        r = self.reqs["case_9003"]
        lims = self.ds.limits([s["scope_id"] for s in self.ds.scopes(r.case_id)], r.as_of)
        cell = ("ad_9006", next(l["scope_id"] for l in lims if l["ad_id"] == "ad_9006"))
        res = compute.allocate(self.ds, r, [{"ad_id": cell[0], "scope_id": cell[1]}])
        self.assertEqual(res["all_cells"][0]["allocation_usd"], 40.0, "the $40 version in force at the deadline binds, not the $140 release")
        zero = [{**l, "max_spend_usd": 0.0, "effective_on": "2000-01-01"} for l in lims if l["ad_id"] == cell[0]][:1]
        future = [{**l, "max_spend_usd": 120.0, "effective_on": "2999-01-01", "limit_id": "x"} for l in zero]
        self.assertEqual(compute.limit_in_force(zero + future, r.decision_deadline, "in_force_at_deadline")["max_spend_usd"], 0.0,
                         "a $0 limit in force binds even when a later release is visible")


class ReferenceReplay(unittest.TestCase):
    """All 46 reference tasks through the real loop: the tool/assembly layer can express each reference exactly."""

    def test_samples_replay_pass(self):
        gold = {t.request["case_id"]: t.reference["gold_row"] for t in load_samples()}
        rc, out = run("test-oracle-samples", DATA / "sample_marketing_requests.csv", policy=OracleReplay(gold))
        self.assertEqual(rc, 0)
        ev, refs = Evidence(DATA), {t.request["case_id"]: t.reference for t in load_samples()}
        bad = {}
        for cid, row in rows_of(out).items():
            g = grade_row(ev, next(t.request for t in load_samples() if t.request["case_id"] == cid), row, refs[cid])
            if g["verdict"] != "PASS":
                bad[cid] = [f["code"] for f in g["findings"] if f["severity"] != "info"][:4]
        self.assertEqual(bad, {}, "reference plans replayed through the agent's tools must grade PASS")

    def test_synthetic_replay_pass(self):
        ensure_synthetic()
        tasks = load_synthetic()
        gold = {t.request["case_id"]: reference_row(t.task_id, t.request["case_id"]) for t in tasks}
        vt = {t.request["case_id"]: t.reference.get("value_terms", {}) for t in tasks}
        rc, out = run("test-oracle-synth", SYN / "marketing_requests.csv", SYN, policy=OracleReplay(gold, vt))
        self.assertEqual(rc, 0)
        ev, bad = Evidence(SYN), {}
        for t in tasks:
            g = grade_row(ev, t.request, rows_of(out)[t.request["case_id"]], t.reference)
            if g["verdict"] == "FAIL":
                bad[t.task_id] = [f["code"] for f in g["findings"] if f["severity"] == "fail"][:4]
        self.assertEqual(bad, {})


class ModelControl(unittest.TestCase):
    """The plan follows the model's decisions; code only computes and verifies."""

    def test_different_choices_give_different_plans(self):
        req = DATA / "sample_marketing_requests.csv"
        _, a = run("test-ctl-a", req, extra=["--cases", "case_02,case_03,case_05,case_08"])
        _, b = run("test-ctl-b", req, policy=PreferOrder(), extra=["--cases", "case_02,case_03,case_05,case_08"])
        ra, rb = rows_of(a), rows_of(b)
        self.assertTrue(any(ra[c]["allocations_json"] != rb[c]["allocations_json"] for c in ra),
                        "changing only the model's ranking changes the allocation")

    def test_naive_policy_fails_judgment_tasks(self):
        """A scripted policy that never reads the request text fails the tasks that need interpretation:
        evidence that the remaining judgment must come from the model, not from code."""
        ensure_synthetic()
        _, out = run("test-ctl-naive", SYN / "marketing_requests.csv", SYN)
        ev, rows = Evidence(SYN), rows_of(out)
        fails = {t.task_id for t in load_synthetic() if grade_row(ev, t.request, rows[t.request["case_id"]], t.reference)["verdict"] == "FAIL"}
        self.assertTrue({"syn_indivisible_blocks", "syn_shared_cap_economics", "syn_creative_needed", "syn_test_infeasible"} <= fails, fails)

    def test_no_case_logic_or_references_in_agent_source(self):
        src = "\n".join(p.read_text(encoding="utf-8") for p in (CODE / "campaign").rglob("*.py")) + \
              (CODE / "campaign" / "prompts" / "agent.md").read_text(encoding="utf-8")
        for bad in ("sample_output", "reference_row", "suite", "graders", "evaluation"):
            self.assertNotRegex(src, rf"(import|from)\s+[\w.]*{bad}", f"agent imports {bad}")
        self.assertNotIn("sample_output", src)
        self.assertIsNone(re.search(r"\b(case|ad|scope|campaign)_\d{2,}\b", src), "no hardcoded case/ad/scope ids in the agent")


class CriticSays(ScriptedPolicy):
    """TEST ONLY. The scripted agent, plus a critic that always returns one valid finding (quoting the request), one that asks to
    move money and one whose quote is invented. The agent never fixes anything, so deficiencies persist."""

    def __call__(self, params):
        from campaign.mock import _fmt_name
        if _fmt_name(params) == "plan_review":
            q = json.loads(params["input"][1]["content"])["request"]["question"]
            return json.dumps({"findings": [
                {"kind": "missing_answer", "severity": "unanswered", "quote": q[:60], "evidence": "", "problem": "not answered", "fix": "state the figure"},
                {"kind": "unsupported_claim", "severity": "uncertain", "quote": "MOCK RUN (offline harness test", "evidence": "", "problem": "x",
                 "fix": "fund the cheaper ad instead"},
                {"kind": "grounding_gap", "severity": "uncertain", "quote": "a sentence that is not in the output at all", "evidence": "",
                 "problem": "x", "fix": "y"}]})
        return super().__call__(params)


class Review(unittest.TestCase):
    """Deficiency review: checklist, grounding, unsupported figures, filtered critic, repair -> escalation -> best plan."""

    def test_persistent_deficiency_repairs_then_escalates_and_keeps_a_verified_plan(self):
        rc, out = run("test-review-escalate", DATA / "sample_marketing_requests.csv", policy=CriticSays(), extra=["--cases", "case_01"])
        tr = trace("test-review-escalate", "case_01")
        roles = [e["role"] for e in tr if e["event"] == "model_response"]
        self.assertEqual([r for r in roles if r != "agent"], ["repair", "repair", "escalation"], roles)
        reviews = [e for e in tr if e["event"] == "plan_review"]
        self.assertEqual(len(reviews), 4)  # agent, 2 repairs, escalation: each verified plan reviewed
        for r in reviews:
            self.assertEqual([x["kind"] for x in r["critic"]], ["missing_answer"])
            self.assertEqual(sorted(x["dropped"][:10] for x in r["critic_dropped"]), ["asks to ch", "quote not "])
        done = [e for e in tr if e["event"] == "case_done"][-1]
        self.assertEqual(done["outcome"], "verified")
        self.assertEqual(done["remaining_deficiencies"], 1)
        self.assertTrue(any(e["event"] == "escalation_started" for e in tr))
        self.assertEqual(json.loads(rows_of(out)["case_01"]["allocations_json"]) != [], True)

    def test_clean_plan_is_accepted_after_one_review(self):
        rc, out = run("test-review-clean", DATA / "sample_marketing_requests.csv", extra=["--cases", "case_01"])
        tr = trace("test-review-clean", "case_01")
        self.assertEqual([e["role"] for e in tr if e["event"] == "model_response"].count("repair"), 0)
        self.assertEqual(len([e for e in tr if e["event"] == "plan_review"]), 1)

    def test_deterministic_checks(self):
        from campaign import review
        ensure_heldout()
        ds = Dataset(HELD)
        req = next(r for r in read_requests(HELD / "marketing_requests.csv") if r.case_id == "case_9102")
        sup = review.Support()
        sup.add_text("spend 40 outcomes 10 cost 4.0 rate 5.0")
        row = {"allocations_json": "[]", "unallocated_budget_usd": "0", "decision_metrics_json": "[]",
               "creative_recommendations_json": json.dumps([{"ad_variant_id": "ad_9104", "element": "opening shot", "proposed_change": "x",
                                                             "reference": None, "reason": "x", "source_id": "ad_9105"}]),
               "comparisons_json": "[]", "rationale": "Cost is $4.00 per order (40 spend / 10 orders = 4); 25% better and 777 more."}
        plan = {"requirements": [{"ask": "the share", "answer": "The share is 62.5%", "where": "rationale"}]}
        f = review.deterministic(ds, req, plan, row, {"ad_9104": 0}, sup)
        kinds = [x["kind"] for x in f]
        self.assertIn("missing_figure", kinds)                       # 62.5 is not in the output
        gaps = [x["problem"] for x in f if x["kind"] == "grounding_gap"]
        self.assertTrue(any("ad_9105" in g and "not inspected" in g for g in gaps))
        self.assertTrue(any("ad_9104" in g and "without viewing" in g for g in gaps))
        uns = next(x for x in f if x["kind"] == "unsupported_claim")
        self.assertIn("777", uns["quote"])
        self.assertNotIn("40", uns["quote"])                          # seen in evidence
        self.assertNotIn("25", uns["quote"])                          # 10/40 x 100 follows from output figures
        self.assertEqual(review.deterministic(ds, req, {"requirements": []}, {**row, "creative_recommendations_json": "[]",
                                                                               "rationale": "ok"}, {}, sup)[0]["kind"], "checklist")

    def test_used_scope_cap_is_not_reported_as_better_unfunded(self):
        from campaign import plan as planmod
        ensure_heldout()
        ds = Dataset(HELD)
        req = next(r for r in read_requests(HELD / "marketing_requests.csv") if r.case_id == "case_9107")
        args = {"allocation": {"order": [{"ad_id": "ad_9113", "scope_id": "scope_9107", "max_usd": None, "increment_usd": None, "reason": "x"},
                                         {"ad_id": "ad_9116", "scope_id": "scope_9108", "max_usd": None, "increment_usd": None, "reason": "x"}],
                               "shared_caps": [], "limit_policy": "in_force_at_deadline"},
                "metric_cells": [{"ad_id": a, "scope_id": s, "value_per_outcome_usd": None, "outcome_report_ids": [], "primary_status_override": None,
                                  "secondary_status_override": None, "status_reason": None}
                                 for a, s in [("ad_9113", "scope_9107"), ("ad_9114", "scope_9107"), ("ad_9115", "scope_9108"),
                                              ("ad_9116", "scope_9108"), ("ad_9117", "scope_9108")]],
                "creative_recommendations": [], "comparisons": [], "evidence_refs": [], "rationale": "x", "requirements": [], "review_responses": []}
        row, details = planmod.assemble(ds, req, args)
        notes = planmod.sufficiency(ds, req, args, row, details)
        self.assertFalse([n for n in notes if "rank better" in n], notes)
        args2 = copy.deepcopy(args)
        args2["allocation"]["order"] = args2["allocation"]["order"][1:]  # Leeds left unfunded: ad_9113 is a real miss
        row2, details2 = planmod.assemble(ds, req, args2)
        self.assertTrue([n for n in planmod.sufficiency(ds, req, args2, row2, details2) if "ad_9113/scope_9107" in n])


class Faults(unittest.TestCase):
    req = DATA / "sample_marketing_requests.csv"

    def test_repair_escalation_then_safe_outcome(self):
        def bad_plan(params):
            packet = json.loads(next(i["content"] for i in params["input"] if isinstance(i, dict) and i.get("role") == "user"))
            sc = next(s["scope_id"] for s in packet["client_scopes"])
            return [fcall("submit_plan", {"allocation": {"order": [{"ad_id": "ad_999999", "scope_id": sc, "max_usd": None,
                                                                    "increment_usd": None, "reason": "x"}], "shared_caps": [],
                                                         "limit_policy": "in_force_at_deadline"},
                                          "metric_cells": [], "creative_recommendations": [], "comparisons": [],
                                          "evidence_refs": [{"source_id": "outcome-report_999999", "detail": "x"}], "rationale": "x"})]
        rc, out = run("test-fault-repair", self.req, policy=Sequence([bad_plan]), extra=["--cases", "case_01"])
        ev = [e["event"] for e in trace("test-fault-repair", "case_01")]
        roles = [e["role"] for e in trace("test-fault-repair", "case_01") if e["event"] == "model_response"]
        self.assertEqual(roles, ["agent", "repair", "repair", "escalation"])  # two repair rounds, then one escalation
        done = [e for e in trace("test-fault-repair", "case_01") if e["event"] == "case_done"][-1]
        self.assertIn(done["outcome"], ("sanitized", "fallback"))
        row = rows_of(out)["case_01"]
        self.assertNotIn("ad_999999", row["allocations_json"])
        self.assertNotIn("outcome-report_999999", row["evidence_refs_json"])

    def test_no_submission_and_bad_json(self):
        rc, out = run("test-fault-text", self.req, policy=Sequence([[message("I think we should wait.")]]), extra=["--cases", "case_01"])
        self.assertEqual([e for e in trace("test-fault-text", "case_01") if e["event"] == "case_done"][-1]["outcome"], "fallback")
        self.assertEqual(json.loads(rows_of(out)["case_01"]["allocations_json"]), [])
        broken = {"type": "function_call", "name": "compute_cell_metrics", "arguments": "{not json", "call_id": "c1", "id": "f1", "status": "completed"}
        rc, out = run("test-fault-json", self.req, policy=Sequence([[broken], ScriptedPolicy()]), extra=["--cases", "case_01"])
        ev = trace("test-fault-json", "case_01")
        self.assertTrue(any(e["event"] == "tool" and "bad JSON" in e.get("result", "") for e in ev) or
                        any("bad JSON" in json.dumps(e) for e in ev), "the model is told its arguments were malformed")
        self.assertEqual([e for e in ev if e["event"] == "case_done"][-1]["outcome"], "verified", "the case recovers after malformed arguments")

    def test_budget_refusal_gives_honest_fallback(self):
        rid = "test-fault-budget"
        shutil.rmtree(RUNS / rid, ignore_errors=True)
        (RUNS / rid).mkdir(parents=True)
        orig = runner.mock_ledger

        def tiny(run_dir):
            led = orig(run_dir)
            with sqlite3.connect(run_dir / "mock_ledger.sqlite") as c:
                c.execute("UPDATE envelopes SET limit_usd=0.0001 WHERE name='mock'")
            return led
        runner.mock_ledger = tiny
        try:
            runner.main(["--mock", "scripted", "--run-id", rid, "--requests", str(self.req), "--out", str(RUNS / rid / "o.csv"),
                         "--cases", "case_01"])
        finally:
            runner.mock_ledger = orig
        ev = trace(rid, "case_01")
        self.assertTrue(any(e["event"] == "budget_refused" for e in ev))
        self.assertIn("No spend recommended", rows_of(RUNS / rid / "o.csv")["case_01"]["rationale"])

    def test_account_error_stops_run_without_csv(self):
        class RateLimitError(Exception):
            pass

        def no_credit(params):
            raise RateLimitError("Error code: 429 - You have no credits remaining. (insufficient_quota)")
        rid = "test-fault-account"
        rc, out = run(rid, self.req, policy=no_credit, extra=["--cases", "case_01,case_02"])
        self.assertEqual(rc, 5, "the run stops on an account-level refusal")
        self.assertFalse(out.exists(), "no CSV of fallback rows is written")
        self.assertEqual(list((RUNS / rid / "rows").glob("*.json")), [], "nothing is checkpointed, so a rerun retries every case")

    def test_resume_makes_no_new_calls(self):
        rid = "test-resume"
        run(rid, self.req, extra=["--cases", "case_01,case_02"])
        db = RUNS / rid / "mock_ledger.sqlite"
        n1 = sqlite3.connect(db).execute("SELECT COUNT(*) FROM calls").fetchone()[0]
        runner.main(["--mock", "scripted", "--run-id", rid, "--requests", str(self.req), "--out", str(RUNS / rid / "output.csv"),
                     "--cases", "case_01,case_02"])
        self.assertEqual(sqlite3.connect(db).execute("SELECT COUNT(*) FROM calls").fetchone()[0], n1)


class Contract(unittest.TestCase):
    def test_csv_and_traces(self):
        rid = "test-contract"
        rc, out = run(rid, DATA / "sample_marketing_requests.csv")
        raw = out.read_bytes()
        self.assertNotIn(b"\r", raw)
        self.assertTrue(raw.startswith(b"case_id,allocations_json,unallocated_budget_usd,decision_metrics_json,"
                                       b"creative_recommendations_json,comparisons_json,evidence_refs_json,rationale\n"))
        ids = [r.case_id for r in read_requests(DATA / "sample_marketing_requests.csv")]
        self.assertEqual(list(rows_of(out)), ids, "one record per request, in request order")
        for cid in ids:
            ev = trace(rid, cid)
            self.assertEqual(ev[0]["event"], "case_start")
            self.assertTrue(any(e["event"] == "case_done" for e in ev)); self.assertEqual(ev[-1]["event"], "case_ledger")
            self.assertTrue(any(e["event"] == "model_response" for e in ev))
        self.assertEqual(evaluator.main(["--run-id", rid, "--references", "samples"]), 0)
        md = (RUNS / rid / "evaluation.md").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"^## case_\d+: (PASS|PARTIAL|FAIL|UNKNOWN)$", md, re.M)), len(ids), "one verdict per case")
        self.assertIn("Output file checks: PASS", md)
        self.assertIn("MOCK RUN", (RUNS / rid / "usage_report.md").read_text(encoding="utf-8"))


class Secrets(unittest.TestCase):
    def test_key_never_leaves_memory(self):
        fake = "sk-test-" + "Z" * 40
        old = os.environ.get(settings.KEY)
        os.environ[settings.KEY] = fake
        try:
            self.assertEqual(settings.key_status(), {"configured": True, "source": "environment"})
            rc, out = run("test-secret", DATA / "sample_marketing_requests.csv", extra=["--cases", "case_01"])
            for p in (RUNS / "test-secret").rglob("*"):
                if p.is_file() and p.suffix in (".csv", ".json", ".jsonl", ".md", ".toml"):
                    self.assertNotIn(fake, p.read_text(encoding="utf-8", errors="ignore"), p.name)
        finally:
            if old is None:
                os.environ.pop(settings.KEY, None)
            else:
                os.environ[settings.KEY] = old
        r = subprocess.run(["git", "-C", str(REPO), "check-ignore", "code/.env"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, "code/.env must be git-ignored")
        sys.path.insert(0, str(REPO / "tools" / "orchestrate"))
        import package
        self.assertIsNotNone(package.excluded(Path("code/.env")))
        self.assertIsNone(package.excluded(Path("code/.env.example")))


if __name__ == "__main__":
    unittest.main()
