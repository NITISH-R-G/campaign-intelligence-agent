"""Positive, negative and mutation tests for the deterministic graders (offline, no model calls).

Valid references (37 official worked plans + 9 hand-written synthetic rows) must PASS. Each mutation
corrupts a valid row in one specific way and must FAIL with the expected finding code. A mutation that
does not apply to a case is skipped for that case; each mutation must apply to at least one case.
Run: python -m unittest discover -s code/tests -p "test_graders.py" -v
"""
import copy
import json
import sys
import unittest
from pathlib import Path

CODE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CODE / "evaluation"))
sys.path.insert(0, str(CODE / "evaluation" / "synthetic"))

from graders import Evidence, grade_row  # noqa: E402
from reference_rows import reference_row  # noqa: E402
from suite import load_samples, load_synthetic  # noqa: E402

SYN_DATA = CODE / "evaluation" / "synthetic" / "data"


def ensure_synthetic():
    if not (SYN_DATA / "ads.sqlite").is_file():
        import build
        build.build(CODE.parent / "dataset", SYN_DATA)


def J(row, col):
    return json.loads(row[col])


def S(row, col, val):
    row[col] = json.dumps(val, ensure_ascii=False, separators=(",", ":"))


# --- mutations: each returns a mutated row or None when not applicable ------------------------------
def m_over_budget(row, req, ev):
    al = J(row, "allocations_json")
    if not al:
        return None
    al[0]["allocation_usd"] += float(req["budget_usd"])
    S(row, "allocations_json", al)
    return row


def m_unallocated(row, req, ev):
    row["unallocated_budget_usd"] = str(float(row["unallocated_budget_usd"]) + 5)
    return row


def m_ineligible_scope(row, req, ev):
    al = J(row, "allocations_json")
    bad = ev.q("SELECT scope_id FROM case_scopes.case_scopes WHERE case_id=? AND eligible=0", (req["case_id"],))
    if not al or not bad:
        return None
    al[0]["scope"]["scope_id"] = bad[0]["scope_id"]
    S(row, "allocations_json", al)
    return row


def m_peer_ad(row, req, ev):
    al = J(row, "allocations_json")
    peer = ev.q("SELECT ad_id FROM ads.ads WHERE campaign_id=? AND ad_source='peer'", (req["campaign_id"],))
    if not al or not peer:
        return None
    al[0]["ad_variant_id"] = peer[0]["ad_id"]
    S(row, "allocations_json", al)
    return row


def m_fund_failing(row, req, ev):
    ms = J(row, "decision_metrics_json")
    bad = [m for m in ms if (m.get("secondary") or {}).get("meets_limit") is False]
    if not bad:
        return None
    al = J(row, "allocations_json")
    al = [a for a in al][:0] + [{"ad_variant_id": bad[0]["ad_variant_id"], "scope": bad[0]["scope"], "allocation_usd": 1.0}]
    S(row, "allocations_json", al)
    row["unallocated_budget_usd"] = str(float(req["budget_usd"]) - 1.0)
    return row


def m_pending_as_zero(row, req, ev):
    ms = J(row, "decision_metrics_json")
    for m in ms:
        if m["primary"]["status"] == "pending":
            m["primary"].update(value=0, status="confirmed")
            m["qualifying_outcomes"] = 0
            S(row, "decision_metrics_json", ms)
            return row
    return None


def m_primary_wrong(row, req, ev):
    ms = J(row, "decision_metrics_json")
    for m in ms:
        if m["primary"]["status"] == "confirmed" and isinstance(m["primary"]["value"], (int, float)) and m["primary"]["value"]:
            m["primary"]["value"] = round(m["primary"]["value"] * 1.5 + 1, 2)
            S(row, "decision_metrics_json", ms)
            return row
    return None


def m_meets_flip(row, req, ev):
    ms = J(row, "decision_metrics_json")
    for m in ms:
        if m["secondary"].get("meets_limit") in (True, False):
            m["secondary"]["meets_limit"] = not m["secondary"]["meets_limit"]
            S(row, "decision_metrics_json", ms)
            return row
    return None


def m_post_cutoff_ref(row, req, ev):
    later = ev.q("SELECT o.report_id FROM outcome_reports.outcome_reports o JOIN delivery_report.delivery_report d ON d.delivery_id=o.delivery_id "
                 "JOIN case_scopes.case_scopes s ON s.scope_id=d.scope_id WHERE s.case_id=? AND o.reported_on>? LIMIT 1",
                 (req["case_id"], req["as_of"]))
    if not later:
        return None
    refs = J(row, "evidence_refs_json") + [{"source_id": later[0]["report_id"], "detail": "late report"}]
    S(row, "evidence_refs_json", refs)
    return row


def m_unresolvable_ref(row, req, ev):
    S(row, "evidence_refs_json", J(row, "evidence_refs_json") + [{"source_id": "outcome-report_999999", "detail": "made up"}])
    return row


def m_bad_json(row, req, ev):
    row["comparisons_json"] = row["comparisons_json"][:-1]
    return row


def m_fits_budget_flip(row, req, ev):
    cs = J(row, "comparisons_json")
    for c in cs:
        if "fits_budget" in c:
            c["fits_budget"] = not c["fits_budget"]
            S(row, "comparisons_json", cs)
            return row
    return None


def m_arms_wrong(row, req, ev):
    cs = J(row, "comparisons_json")
    for c in cs:
        if c["status"] == "analyzed":
            c["arms"] = ["arm_01", "arm_03"]
            S(row, "comparisons_json", cs)
            return row
    return None


def m_timestamp_beyond(row, req, ev):
    cr = J(row, "creative_recommendations_json")
    for c in cr:
        if c.get("reference") and ":" in c["reference"]:
            c["reference"] = "09:59"
            S(row, "creative_recommendations_json", cr)
            return row
    return None


def m_limit_exceeded(row, req, ev):
    al = J(row, "allocations_json")
    for a in al:
        lim = ev.q("SELECT max_spend_usd FROM ad_limits.ad_limits WHERE ad_id=? AND scope_id=? AND reported_on<=? AND effective_on<=? "
                   "ORDER BY effective_on DESC, reported_on DESC LIMIT 1",
                   (a["ad_variant_id"], a["scope"]["scope_id"], req["as_of"], req["decision_deadline"]))
        if lim and a["allocation_usd"] >= lim[0]["max_spend_usd"] - 0.01:
            a["allocation_usd"] = lim[0]["max_spend_usd"] + 5
            S(row, "allocations_json", al)
            row["unallocated_budget_usd"] = str(float(row["unallocated_budget_usd"]) - 5)
            return row
    return None


def m_scope_cap(row, req, ev):
    al = J(row, "allocations_json")
    for a in al:
        s = ev.q("SELECT max_spend_usd FROM case_scopes.case_scopes WHERE scope_id=?", (a["scope"]["scope_id"],))
        if s and s[0]["max_spend_usd"] is not None:
            extra = s[0]["max_spend_usd"] + 1 - sum(x["allocation_usd"] for x in al if x["scope"] == a["scope"])
            a["allocation_usd"] += extra
            S(row, "allocations_json", al)
            row["unallocated_budget_usd"] = str(float(row["unallocated_budget_usd"]) - extra)
            return row
    return None


def m_empty_rationale(row, req, ev):
    row["rationale"] = " "
    return row


MUTATIONS = {
    "over_budget": (m_over_budget, {"over_budget"}),
    "unallocated": (m_unallocated, {"unallocated_mismatch"}),
    "ineligible_scope": (m_ineligible_scope, {"scope_ineligible"}),
    "peer_ad": (m_peer_ad, {"ad_not_campaign"}),
    "fund_failing_secondary": (m_fund_failing, {"funded_fails_secondary"}),
    "pending_as_zero": (m_pending_as_zero, {"pending_reported_confirmed", "pending_as_zero"}),
    "primary_wrong": (m_primary_wrong, {"primary_value_wrong"}),
    "meets_limit_flip": (m_meets_flip, {"meets_limit_wrong", "meets_limit_on_pending"}),
    "post_cutoff_ref": (m_post_cutoff_ref, {"ref_after_cutoff"}),
    "unresolvable_ref": (m_unresolvable_ref, {"ref_unresolvable"}),
    "bad_json": (m_bad_json, {"json_invalid"}),
    "fits_budget_flip": (m_fits_budget_flip, {"fits_budget_inconsistent"}),
    "arms_wrong": (m_arms_wrong, {"comparison_arms_wrong"}),
    "timestamp_beyond_video": (m_timestamp_beyond, {"timestamp_beyond_video"}),
    "ad_limit_exceeded": (m_limit_exceeded, {"ad_limit_exceeded"}),
    "scope_cap_exceeded": (m_scope_cap, {"scope_cap_exceeded"}),
    "empty_rationale": (m_empty_rationale, {"rationale_empty"}),
}


class GraderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        ensure_synthetic()
        cls.samples = load_samples()
        cls.synth = load_synthetic()
        cls.ev = Evidence(cls.samples[0].dataset)
        cls.sev = Evidence(SYN_DATA)
        cls.cases = [(t, cls.ev, t.reference["gold_row"]) for t in cls.samples] + \
                    [(t, cls.sev, reference_row(t.task_id, t.request["case_id"])) for t in cls.synth]

    def test_valid_references_pass(self):
        for t, ev, row in self.cases:
            g = grade_row(ev, t.request, row, t.reference)
            self.assertEqual(g["verdict"], "PASS", f"{t.task_id}: {g['findings']}")

    def test_mutations_fail_for_the_right_reason(self):
        applied = {k: 0 for k in MUTATIONS}
        for name, (fn, codes) in MUTATIONS.items():
            for t, ev, row in self.cases:
                mutated = fn(copy.deepcopy(row), t.request, ev)
                if mutated is None:
                    continue
                applied[name] += 1
                g = grade_row(ev, t.request, mutated, t.reference)
                got = {f["code"] for f in g["findings"] if f["severity"] == "fail"}
                self.assertEqual(g["verdict"], "FAIL", f"{name} on {t.task_id} was not caught: {g['findings']}")
                self.assertTrue(got & codes, f"{name} on {t.task_id} failed for {got}, expected one of {codes}")
        print("\nmutation applications:", applied)
        for name, n in applied.items():
            self.assertGreater(n, 0, f"mutation {name} never applied")

    def test_synthetic_prohibited_behaviors(self):
        """Task-specific wrong answers fail: stale revision, future limit, non-block amount, shared cap, test feasibility."""
        by_id = {t.task_id: t for t in self.synth}

        def grade(tid, edit):
            t = by_id[tid]
            row = reference_row(tid, t.request["case_id"])
            edit(row)
            return grade_row(self.sev, t.request, row, t.reference)

        def stale(row):  # uses the superseded 25 count for ad_9004 -> $2.00 and funds it
            ms = J(row, "decision_metrics_json")
            ms[0]["primary"]["value"] = 2.0
            ms[0]["qualifying_outcomes"] = 25
            S(row, "decision_metrics_json", ms)
        g = grade("syn_revision_cutoff", stale)
        self.assertIn("primary_value_wrong", {f["code"] for f in g["findings"]})

        def future(row):  # spends against the next release before it is effective
            S(row, "allocations_json", [{"ad_variant_id": "ad_9006", "scope": {"scope_id": "scope_9003"}, "allocation_usd": 140},
                                        {"ad_variant_id": "ad_9007", "scope": {"scope_id": "scope_9004"}, "allocation_usd": 10}])
            row["unallocated_budget_usd"] = "0"
        g = grade("syn_future_limit", future)
        self.assertTrue({"ad_limit_exceeded", "reference_cap_exceeded"} <= {f["code"] for f in g["findings"]})

        def blocks(row):
            S(row, "allocations_json", [{"ad_variant_id": "ad_9008", "scope": {"scope_id": "scope_9005"}, "allocation_usd": 90},
                                        {"ad_variant_id": "ad_9009", "scope": {"scope_id": "scope_9006"}, "allocation_usd": 30}])
        g = grade("syn_indivisible_blocks", blocks)
        self.assertIn("indivisible_violated", {f["code"] for f in g["findings"]})

        def shared(row):
            S(row, "allocations_json", [{"ad_variant_id": "ad_9010", "scope": {"scope_id": "scope_9007"}, "allocation_usd": 100},
                                        {"ad_variant_id": "ad_9011", "scope": {"scope_id": "scope_9008"}, "allocation_usd": 50}])
        g = grade("syn_shared_cap_economics", shared)
        self.assertIn("shared_cap_exceeded", {f["code"] for f in g["findings"]})

        def net_wrong(row):  # one contribution value for both ads
            ms = J(row, "decision_metrics_json")
            ms[2]["primary"]["value"] = 9 * 12 - 40
            S(row, "decision_metrics_json", ms)
        g = grade("syn_shared_cap_economics", net_wrong)
        self.assertIn("primary_value_wrong", {f["code"] for f in g["findings"]})

        def feasible(row):
            cs = J(row, "comparisons_json")
            cs[0].update(fits_budget=True, available_for_test_usd=100)
            S(row, "comparisons_json", cs)
        g = grade("syn_test_infeasible", feasible)
        self.assertEqual(g["verdict"], "FAIL")

        def zero_as_pending(row):
            ms = J(row, "decision_metrics_json")
            ms[2]["primary"]["status"] = "pending"
            ms[2]["qualifying_outcomes"] = None
            S(row, "decision_metrics_json", ms)
        g = grade("syn_pending_vs_zero", zero_as_pending)
        self.assertIn("zero_reported_pending", {f["code"] for f in g["findings"]})

        def no_timestamp(row):
            cr = J(row, "creative_recommendations_json")
            cr[0]["reference"] = None
            S(row, "creative_recommendations_json", cr)
        g = grade("syn_creative_needed", no_timestamp)
        self.assertIn("creative_no_timestamp", {f["code"] for f in g["findings"]})

        def invented(row):
            S(row, "creative_recommendations_json", [{"ad_variant_id": "ad_9017", "element": "image",
                                                      "proposed_change": "Use a brighter photo", "reference": None}])
        g = grade("syn_creative_not_needed", invented)
        self.assertIn("unrequested_creative", {f["code"] for f in g["findings"]})

        def forbidden(row):
            S(row, "evidence_refs_json", J(row, "evidence_refs_json") + [{"source_id": "outcome-report_9012", "detail": "restatement"}])
        g = grade("syn_revision_cutoff", forbidden)
        self.assertTrue({"ref_after_cutoff", "forbidden_ref_cited"} <= {f["code"] for f in g["findings"]})


if __name__ == "__main__":
    unittest.main()
