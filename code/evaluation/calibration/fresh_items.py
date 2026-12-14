"""Fresh judge-validation items (written 2026-12-13 before the judge saw them; never used for tuning).
Built from five official worked answers not used in development (case_23, case_29, case_33, case_34, case_637):
gold (expected pass), hand-written paraphrases (expected pass) and meaning-changing corruptions (expected fail/partial)."""
from calibrate import _edit
from suite import load_samples


def items():
    s = {t.task_id: t for t in load_samples()}
    G = lambda c: s[c].reference["gold_row"]  # noqa: E731
    out = []

    def add(i, case, kind, crit, row, note):
        out.append({"id": i, "task": s[case], "kind": kind, "criterion": crit, "row": row, "note": note})

    add("f34-td-g", "case_34", "gold", "test_design", G("case_34"), "official")
    add("f34-td-p", "case_34", "paraphrase", "test_design", _edit(G("case_34"), "comparisons_json", lambda v: v[0].update(
        decision_rule="Move to the selector-first cut only if it brings cost per fulfilled first app order down while seven-day "
                      "uninstalls stay at 10% or less.")), "decision rule reworded")
    add("f34-td-c", "case_34", "corrupted", "test_design", _edit(G("case_34"), "comparisons_json", lambda v: v[0].update(
        decision_rule="Switch if the selector opening gets more CTA clicks per 100 starts.")), "decides on an engagement proxy, no limit")
    add("f34-cc-g", "case_34", "gold", "creative_claims", G("case_34"), "official")
    add("f34-cc-c", "case_34", "corrupted", "creative_claims", _edit(G("case_34"), "creative_recommendations_json", lambda v: v[0].update(
        reason="The selector drew 290 CTA clicks from 549 starts at that point, so it is proven to win orders.")),
        "wrong segment figure and overclaims")
    add("f637-td-g", "case_637", "gold", "test_design", G("case_637"), "official")
    add("f637-td-c", "case_637", "corrupted", "test_design", _edit(G("case_637"), "comparisons_json", lambda v: v[0].update(
        decision_rule="Switch to B if verified workflows cost less.")), "drops the 6% verification-failure limit")
    add("f637-ra-g", "case_637", "gold", "rationale", G("case_637"), "official")
    add("f637-ra-p", "case_637", "paraphrase", "rationale", _edit(G("case_637"), "rationale", lambda t:
        "Stay with ad_139: the cheaper ad_142 breaks the 6% verification-failure limit at 8.33%. Hold off on the test, because "
        "its two arms need $20 more than what remains after the rollout."), "reworded")
    add("f637-ra-c", "case_637", "corrupted", "rationale", _edit(G("case_637"), "rationale", lambda t:
        "Keep ad_142; it is cheaper and within the verification limit. The test fits the remaining balance."),
        "contradicts the funded ad, the limit and fits_budget")
    add("f23-ra-g", "case_23", "gold", "rationale", G("case_23"), "official")
    add("f23-ra-p", "case_23", "paraphrase", "rationale", _edit(G("case_23"), "rationale", lambda t:
        "Fund ad_103 for Orange County pickup. Ad_102 fulfilled more orders, yet 6 of its 31 reviewed orders were cancelled "
        "(19.35%); ad_103 lost 1 of 22 and stays within the limit."), "reworded")
    add("f23-ra-c", "case_23", "corrupted", "rationale", _edit(G("case_23"), "rationale", lambda t:
        "Use ad_102 for Orange County; it had the most fulfilled orders and its 19.35% cancellation rate is acceptable."),
        "endorses the ad that fails the limit")
    add("f29-of-g", "case_29", "gold", "objective_fit", G("case_29"), "official")
    add("f29-of-c", "case_29", "corrupted", "objective_fit", _edit(G("case_29"), "rationale", lambda t:
        "Mexico City's 27 verified publishes, the most in the archive, justify the Texas buy; fund ad_132 on that basis."),
        "justifies the buy with out-of-scope evidence")
    add("f33-cc-g", "case_33", "gold", "creative_claims", G("case_33"), "official")
    add("f33-cc-c", "case_33", "corrupted", "creative_claims", _edit(G("case_33"), "creative_recommendations_json", lambda v: v[0].update(
        proposed_change="Copy Meesho's free-delivery and first-order discount line as is; the discount is what drove its orders.")),
        "borrows an offer the client cannot make and credits a confounded element")
    return out
