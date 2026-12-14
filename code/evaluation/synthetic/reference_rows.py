"""Hand-written valid output rows for the synthetic tasks (positive controls for the graders).

They are written from the task references, not produced by the agent. Grading them must give PASS;
tests/test_graders.py mutates them and the official worked plans to show each corruption FAILS
for the right reason.
"""
import json

LIM = 8.0


def m(ad, sc, p, ps, s, sstat="confirmed", meets=True, name="cost_per_outcome", unit="USD", outs=None, spend=None, num=None, den=None):
    x = {"ad_variant_id": ad, "scope": {"scope_id": sc}}
    if spend is not None:
        x["spend_usd"] = spend
    if outs is not None or ps in ("confirmed", "unavailable"):
        x["qualifying_outcomes"] = outs
    x["primary"] = {"name": name, "value": p, "unit": unit, "status": ps}
    x["secondary"] = {"name": "order_cancellation_rate", "value": s, "unit": "percent", "status": sstat, "operator": "<=",
                      "limit": LIM, "meets_limit": meets}
    if num is not None:
        x["secondary"].update(numerator=num, denominator=den)
    return x


def a(ad, sc, usd):
    return {"ad_variant_id": ad, "scope": {"scope_id": sc}, "allocation_usd": usd}


def e(sid, detail):
    return {"source_id": sid, "detail": detail}


ROWS = {
    "syn_pending_vs_zero": dict(
        allocations=[a("ad_9001", "scope_9001", 100)], unallocated=0,
        metrics=[m("ad_9001", "scope_9001", 3.0, "confirmed", 5.0, outs=20, spend=60),
                 m("ad_9002", "scope_9001", None, "pending", 4.0, outs=None, spend=60),
                 m("ad_9003", "scope_9001", None, "unavailable", 0.0, outs=0, spend=60)],
        creatives=[], comparisons=[],
        refs=[e("case_9001", "$100 budget, 8% cancellation limit"), e("outcome-report_9001", "ad_9001: 20 fulfilled orders on $60"),
              e("outcome-report_9002", "ad_9002 count pending until 2026-06-15, after the deadline"),
              e("outcome-report_9003", "ad_9003: a measured 0 orders"), e("secondary-report_9001", "ad_9001: 1 cancellation in 20")],
        rationale="Fund ad_9001 at $3.00 per order and 5% cancellations. ad_9002 is still pending until after the deadline; "
                  "ad_9003 delivered 0 orders, so it has no cost per order."),
    "syn_revision_cutoff": dict(
        allocations=[a("ad_9005", "scope_9002", 80)], unallocated=0,
        metrics=[m("ad_9004", "scope_9002", 5.0, "confirmed", 5.0, outs=10, spend=50),
                 m("ad_9005", "scope_9002", 4.17, "confirmed", 4.0, outs=12, spend=50)],
        creatives=[], comparisons=[],
        refs=[e("outcome-report_9011", "Reconciled count for ad_9004 is 10, replacing the 25 snapshot"),
              e("outcome-report_9013", "ad_9005: 12 orders on $50")],
        rationale="After reconciliation ad_9004 costs $5.00 per order against $4.17 for ad_9005, so the $80 goes to ad_9005."),
    "syn_future_limit": dict(
        allocations=[a("ad_9006", "scope_9003", 40), a("ad_9007", "scope_9004", 60)], unallocated=50,
        metrics=[m("ad_9006", "scope_9003", 2.0, "confirmed", 5.0, outs=20, spend=40),
                 m("ad_9007", "scope_9004", 4.0, "confirmed", 5.0, outs=10, spend=40)],
        creatives=[], comparisons=[],
        refs=[e("ad-limit_9002", "$40 approval in force from 2026-07-14"), e("ad-limit_9003", "$140 release only from 2026-07-20"),
              e("outcome-report_9020", "ad_9006: 20 orders on $40"), e("outcome-report_9021", "ad_9007: 10 orders on $40")],
        rationale="Leeds is capped at today's $40 approval; the $140 release starts after the deadline. Manchester takes its $60 cap "
                  "and $50 stays unallocated until the release."),
    "syn_indivisible_blocks": dict(
        allocations=[a("ad_9008", "scope_9005", 75), a("ad_9009", "scope_9006", 45)], unallocated=0,
        metrics=[m("ad_9008", "scope_9005", 2.0, "confirmed", 4.0, outs=25, spend=50),
                 m("ad_9009", "scope_9006", 2.5, "confirmed", 5.0, outs=20, spend=50)],
        creatives=[], comparisons=[],
        refs=[e("case_9004", "Partner placement sold in whole $25 blocks"), e("outcome-report_9030", "ad_9008: 25 orders on $50"),
              e("outcome-report_9031", "ad_9009: 20 orders on $50")],
        rationale="Three $25 partner blocks fit under the $90 cap; the remaining $45 goes to the Instagram feed."),
    "syn_shared_cap_economics": dict(
        allocations=[a("ad_9010", "scope_9007", 100), a("ad_9011", "scope_9009", 50)], unallocated=0,
        metrics=[m("ad_9010", "scope_9007", 50.0, "confirmed", 5.0, name="net_value", outs=10, spend=40),
                 m("ad_9011", "scope_9008", 30.0, "confirmed", 5.0, name="net_value", outs=14, spend=40),
                 m("ad_9011", "scope_9009", 20.0, "confirmed", 5.0, name="net_value", outs=12, spend=40)],
        creatives=[], comparisons=[],
        refs=[e("case_9005", "$9 and $5 per-order contributions; shared $100 Leeds allowance"),
              e("outcome-report_9040", "ad_9010: 10 orders on $40")],
        rationale="ad_9010 returns $50 net on $40 in Leeds, the best per dollar, so it takes the shared $100; Manchester gets $50."),
    "syn_ab_valid_vs_confounded": dict(
        allocations=[a("ad_9013", "scope_9010", 60)], unallocated=0,
        metrics=[m("ad_9013", "scope_9010", 2.0, "confirmed", 4.0, outs=15, spend=30),
                 m("ad_9012", "scope_9010", 3.0, "confirmed", 5.0, outs=10, spend=30)],
        creatives=[{"ad_variant_id": "ad_9013", "element": "CTA label", "proposed_change": "Keep 'Get it today'.",
                    "reference": "Get it today"}],
        comparisons=[{"status": "analyzed", "comparison_id": "ab-test_9001", "arms": ["arm_01", "arm_02"], "varied": ["CTA label"],
                      "held_fixed": ["image", "copy", "offer", "audience", "placement", "spend per arm"],
                      "finding": "Randomized: 'Get it today' had 15 orders at $2.00 and 4% cancellations; 'Order now' had 10 at $3.00 "
                                 "and 5%. Only the CTA changed, so the CTA takes the credit."},
                     {"status": "analyzed", "comparison_id": "ab-test_9002", "arms": ["arm_01", "arm_02"],
                      "varied": ["image", "headline", "audience timing"], "held_fixed": ["placement"],
                      "finding": "The close-up ad had 12 orders at $2.50 against 6 at $5.00, both at 5% cancellations, but the image "
                                 "and headline changed together and arm_02 ran later to retargeting, so only the full ads compare."},
                     {"status": "proposed", "comparison_id": None, "arms": ["family image", "product close-up image"],
                      "varied": ["image"], "held_fixed": ["headline", "copy", "CTA", "audience", "dates", "spend per arm"],
                      "decision_rule": "Switch to the close-up if cost per order falls and cancellations stay at or below 8%."}],
        refs=[e("ab-test_9001", "Randomized CTA-only test"), e("ab-test_9002", "Not randomized; image and headline changed"),
              e("outcome-report_9051", "ad_9013: 15 orders on $30")],
        rationale="Fund ad_9013: the randomized CTA test isolates 'Get it today'. The image claim needs its own test."),
    "syn_creative_needed": dict(
        allocations=[a("ad_9016", "scope_9012", 50)], unallocated=0,
        metrics=[m("ad_9016", "scope_9012", 3.0, "confirmed", 4.0, outs=15, spend=45)],
        creatives=[{"ad_variant_id": "ad_9016", "element": "video opening", "reference": "00:00–00:03",
                    "proposed_change": "Open on the moment the message lands instead of the current first three seconds."}],
        comparisons=[],
        refs=[e("video-segment_9001", "58% of starts are lost in 0-3 s (1000 to 420)"), e("ad_9016", "The 10 s video"),
              e("outcome-report_9060", "15 orders on $45")],
        rationale="Fund the $50 cap at $3.00 per order; fix the opening where most viewers leave."),
    "syn_creative_not_needed": dict(
        allocations=[a("ad_9017", "scope_9013", 50), a("ad_9018", "scope_9014", 40)], unallocated=0,
        metrics=[m("ad_9017", "scope_9013", 2.0, "confirmed", 4.0, outs=20, spend=40),
                 m("ad_9018", "scope_9014", 2.5, "confirmed", 4.0, outs=16, spend=40)],
        creatives=[], comparisons=[],
        refs=[e("outcome-report_9070", "ad_9017: 20 orders on $40"), e("outcome-report_9071", "ad_9018: 16 orders on $40")],
        rationale="ad_9017 is cheaper, so it fills its $50 cap; ad_9018 takes the other $40."),
    "syn_test_infeasible": dict(
        allocations=[a("ad_9019", "scope_9015", 70)], unallocated=30,
        metrics=[m("ad_9019", "scope_9015", 3.0, "confirmed", 5.0, outs=20, spend=60)],
        creatives=[{"ad_variant_id": "ad_9019", "element": "caption", "proposed_change": "Test a shorter caption later.",
                    "reference": "Everything for Sunday lunch, delivered to your door before noon."}],
        comparisons=[{"status": "proposed", "comparison_id": None, "arms": ["current caption", "shorter caption"],
                      "varied": ["caption length"], "held_fixed": ["image", "CTA", "audience", "placement", "spend per arm"],
                      "estimated_cost_usd": 95, "available_for_test_usd": 30, "fits_budget": False, "fits_deadline": False,
                      "decision_rule": "Switch if cost per order falls and cancellations stay at or below 8%."}],
        refs=[e("case_9009", "$40 per arm plus $15 fee; result needed by 2026-10-12"), e("outcome-report_9080", "20 orders on $60")],
        rationale="Fund the $70 cap. The test needs $95 against $30 left and cannot settle by 2026-10-12."),
}


def reference_row(task_id: str, case_id: str) -> dict:
    r = ROWS[task_id]
    dumps = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))  # noqa: E731
    return {"case_id": case_id, "allocations_json": dumps(r["allocations"]), "unallocated_budget_usd": str(r["unallocated"]),
            "decision_metrics_json": dumps(r["metrics"]), "creative_recommendations_json": dumps(r["creatives"]),
            "comparisons_json": dumps(r["comparisons"]), "evidence_refs_json": dumps(r["refs"]), "rationale": r["rationale"]}
