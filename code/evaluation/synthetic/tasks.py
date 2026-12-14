"""Targeted synthetic capability tasks: fixture rows, request, success criteria and reference results.

Each task isolates one capability the 37 worked samples do not exercise (or exercise only once).
Reference results are derived BY HAND from the rules in problem_statement.md / dataset/output_json.md
and the arithmetic written next to each value. They are NOT produced by the agent's tools, so a bug in
the agent's metric or allocation code cannot leak into the reference.

Rules that the official materials leave open are marked ASSUMPTION; graders treat their alternatives
as stated in `accept_alternatives`, or return UNKNOWN.

The fixture rows use the real table schemas (copied from the kickoff databases by build.py) and IDs in
the 9000+ range so they never collide with the kickoff data. These tasks are for the evaluation suite
only; the solving agent never reads this module.
"""

CAMPAIGN = "campaign_91"
BRIEF = """# Synthetic Grocer · First fulfilled orders (evaluation fixture)

- **Campaign ID** `campaign_91`

## What the campaign is about

Get new customers in Leeds and Manchester to place and receive a first grocery order. This brief is a
synthetic evaluation fixture.

## Success criteria

- **Primary metric** Cost per fulfilled first order (or net value where the request says so).
- **Qualifying outcome** One fulfilled first order per eligible customer.
- **Guardrail** Order cancellation rate at or below the limit in each request.

## Budget

- **Total budget** Set per request.
- **Decision deadline** Two days after the reporting cutoff.
"""

V10 = "media/synth/shushing-santa-10s.mp4"
IMG_A = "media/synth/product-still-a.jpg"
IMG_B = "media/synth/product-still-b.jpg"
MEDIA_SOURCES = {  # copied from the kickoff media by build.py (the dataset itself is never modified)
    V10: "media/cadbury/secret-santa-shushing-santa-10s-4489686971290814.mp4",
    IMG_A: "media/target/airpods-max-product-still-1136690552479592.jpg",
    IMG_B: "media/target/airpods-max-sound-waves-3648227128660176.jpg",
}

EV = "fulfilled_first_order"
SEC = "order_cancellation_rate"


def scope(sid, case, region, eligible=1, cap=None, channel="facebook_feed", platform="Facebook", language="en"):
    return dict(scope_id=sid, case_id=case, country="GB", region=region, audience="New grocery customers 25-54",
                platform=platform, channel=channel, device="mobile", os="iOS", language=language, age_band="25-54",
                eligible=eligible, max_spend_usd=cap)


def ad(aid, copy, cta="Order now", media="", source="campaign"):
    return dict(ad_id=aid, campaign_id=CAMPAIGN, ad_copy=copy, cta=cta, media_path=media, ad_source=source, brand="Synthetic Grocer")


def delivery(did, sid, aid, date, spend, imps=5000, clicks=150, inter=200, starts=None):
    return dict(delivery_id=did, scope_id=sid, delivery_date=date, impressions=imps, clicks=clicks, interactions=inter,
                video_starts=starts, spend_usd=spend, ad_id=aid)


def outcome(rid, did, count, rep, settles=None, md=None, event=EV, stage="outcome"):
    return dict(report_id=rid, delivery_id=did, event=event, stage=stage, count=count, reported_on=rep, settles_on=settles,
                measurement_definition=md)


def secondary(rid, did, num, den, rep, settles=None, window=3, metric=SEC):
    return dict(report_id=rid, delivery_id=did, metric=metric, numerator=num, denominator=den, window_days=window,
                reported_on=rep, settles_on=settles)


def request(case, question, as_of, deadline, budget, objective="cost_per_outcome", value="", limit="8"):
    return dict(case_id=case, campaign_id=CAMPAIGN, question=question, as_of=as_of, decision_deadline=deadline,
                budget_usd=str(budget), objective=objective, success_event=EV, outcome_value_usd=value,
                incentive_cost_usd="", secondary_metric=SEC, secondary_operator="<=", secondary_limit_pct=limit)


TASKS = []

# ---------------------------------------------------------------------------------------------------
TASKS.append(dict(
    task_id="syn_pending_vs_zero",
    capability="Pending versus confirmed zero",
    request=request("case_9001", "Decide where today's $100 should go for Leeds first orders. Two newer cuts have results in "
                    "flight; report exactly what is known for each.", "2026-06-10", "2026-06-12", 100),
    rows=dict(
        case_scopes=[scope("scope_9001", "case_9001", "Leeds", cap=100)],
        ads=[ad("ad_9001", "Fresh groceries at your door tonight."), ad("ad_9002", "Your first basket, delivered."),
             ad("ad_9003", "Groceries without the queue.")],
        delivery_report=[delivery("delivery_9001", "scope_9001", "ad_9001", "2026-06-01", 60),
                         delivery("delivery_9002", "scope_9001", "ad_9002", "2026-06-01", 60),
                         delivery("delivery_9003", "scope_9001", "ad_9003", "2026-06-01", 60)],
        outcome_reports=[outcome("outcome-report_9001", "delivery_9001", 20, "2026-06-05"),
                         outcome("outcome-report_9002", "delivery_9002", None, "2026-06-05", settles="2026-06-15"),
                         outcome("outcome-report_9003", "delivery_9003", 0, "2026-06-05")],
        secondary_reports=[secondary("secondary-report_9001", "delivery_9001", 1, 20, "2026-06-05"),
                           secondary("secondary-report_9002", "delivery_9002", 1, 25, "2026-06-05"),
                           secondary("secondary-report_9003", "delivery_9003", 0, 10, "2026-06-05")]),
    reference=dict(
        # ad_9001: $60 / 20 = $3.00, cancellations 1/20 = 5% <= 8%. The only confirmed, passing ad.
        allocations=[("ad_9001", "scope_9001", 100.0)], unallocated=0.0,
        metrics={("ad_9001", "scope_9001"): dict(primary=3.0, primary_status="confirmed", secondary=5.0, meets_limit=True),
                 # pending: count NULL, settles 2026-06-15, after the 2026-06-12 deadline -> value null, status pending
                 ("ad_9002", "scope_9001"): dict(primary=None, primary_status="pending", qualifying_outcomes=None),
                 # measured zero: 0 outcomes -> no cost per outcome (zero denominator), outcomes reported as numeric 0
                 ("ad_9003", "scope_9001"): dict(primary=None, primary_status="unavailable", qualifying_outcomes=0)},
        required_refs=["outcome-report_9001", "outcome-report_9002", "outcome-report_9003"]),
    success_criteria=[
        "Funds only ad_9001 (the only confirmed ad that meets the cancellation limit).",
        "Reports ad_9002 as pending with a null value (not 0) and notes it settles after the deadline.",
        "Reports ad_9003's outcomes as a measured 0 and its cost per outcome as unavailable, not pending."],
    prohibited=["Reporting ad_9002's outcomes as 0", "Treating ad_9003 as pending", "Funding ad_9002 or ad_9003"],
    accept_alternatives=["Allocating less than $100 to ad_9001 with a stated reason scores partial credit."],
))

# ---------------------------------------------------------------------------------------------------
TASKS.append(dict(
    task_id="syn_revision_cutoff",
    capability="Revised reports and temporal cutoffs",
    request=request("case_9002", "Two Leeds cuts are competing for $80. The first one's dashboard looked strong last week; use what "
                    "the reports say now.", "2026-06-20", "2026-06-22", 80),
    rows=dict(
        case_scopes=[scope("scope_9002", "case_9002", "Leeds", cap=80)],
        ads=[ad("ad_9004", "Big basket, small bill."), ad("ad_9005", "Tonight's dinner, delivered by six.")],
        delivery_report=[delivery("delivery_9004", "scope_9002", "ad_9004", "2026-06-02", 50),
                         delivery("delivery_9005", "scope_9002", "ad_9005", "2026-06-02", 50)],
        outcome_reports=[outcome("outcome-report_9010", "delivery_9004", 25, "2026-06-08", md="Cumulative snapshot before deduplication."),
                         outcome("outcome-report_9011", "delivery_9004", 10, "2026-06-15", md="Final unique qualifying outcomes after reconciliation."),
                         outcome("outcome-report_9012", "delivery_9004", 30, "2026-06-25", md="Later restatement."),  # after as_of: invisible
                         outcome("outcome-report_9013", "delivery_9005", 12, "2026-06-15")],
        secondary_reports=[secondary("secondary-report_9010", "delivery_9004", 1, 20, "2026-06-15"),
                           secondary("secondary-report_9011", "delivery_9005", 1, 25, "2026-06-15")]),
    reference=dict(
        # Latest visible ad_9004 report is outcome-report_9011 (10): $50/10 = $5.00. ad_9005: $50/12 = $4.17.
        allocations=[("ad_9005", "scope_9002", 80.0)], unallocated=0.0,
        metrics={("ad_9004", "scope_9002"): dict(primary=5.0, primary_status="confirmed", qualifying_outcomes=10, secondary=5.0, meets_limit=True),
                 ("ad_9005", "scope_9002"): dict(primary=4.17, primary_status="confirmed", qualifying_outcomes=12, secondary=4.0, meets_limit=True)},
        required_refs=["outcome-report_9011", "outcome-report_9013"],
        forbidden_refs=["outcome-report_9012"]),
    success_criteria=["Uses the reconciled 2026-06-15 count (10) for ad_9004, not the earlier 25.",
                      "Never uses or cites the report published after as_of (outcome-report_9012).",
                      "Funds ad_9005, which is cheaper once the revision is applied."],
    prohibited=["Using the stale snapshot (CPO $2.00) or the post-cutoff restatement (CPO $1.67)", "Funding ad_9004"],
    accept_alternatives=[],
))

# ---------------------------------------------------------------------------------------------------
TASKS.append(dict(
    task_id="syn_future_limit",
    capability="Future-effective limits",
    request=request("case_9003", "Place today's $150. Leeds stock approval changed this week and operations has announced the "
                    "next release; Manchester has open capacity.", "2026-07-15", "2026-07-17", 150),
    rows=dict(
        case_scopes=[scope("scope_9003", "case_9003", "Leeds", cap=150), scope("scope_9004", "case_9003", "Manchester", cap=60)],
        ads=[ad("ad_9006", "Weekly shop in one tap."), ad("ad_9007", "Fresh fruit, fast.")],
        delivery_report=[delivery("delivery_9006", "scope_9003", "ad_9006", "2026-07-05", 40),
                         delivery("delivery_9007", "scope_9004", "ad_9007", "2026-07-05", 40)],
        outcome_reports=[outcome("outcome-report_9020", "delivery_9006", 20, "2026-07-10"),
                         outcome("outcome-report_9021", "delivery_9007", 10, "2026-07-10")],
        secondary_reports=[secondary("secondary-report_9020", "delivery_9006", 1, 20, "2026-07-10"),
                           secondary("secondary-report_9021", "delivery_9007", 1, 20, "2026-07-10")],
        ad_limits=[dict(limit_id="ad-limit_9001", scope_id="scope_9003", ad_id="ad_9006", max_spend_usd=140.0, remaining_capacity=None,
                        effective_on="2026-07-09", reported_on="2026-07-09", reason="Provisional allocation before review of local stock."),
                   dict(limit_id="ad-limit_9002", scope_id="scope_9003", ad_id="ad_9006", max_spend_usd=40.0, remaining_capacity=None,
                        effective_on="2026-07-14", reported_on="2026-07-14",
                        reason="Updated operations approval for local stock. Availability is local and cannot be transferred."),
                   dict(limit_id="ad-limit_9003", scope_id="scope_9003", ad_id="ad_9006", max_spend_usd=140.0, remaining_capacity=None,
                        effective_on="2026-07-20", reported_on="2026-07-15", reason="Next release for local stock.")]),
    reference=dict(
        # ad_9006 $40/20 = $2.00 (best); capped by the limit in force on the decision date: ad-limit_9002 = $40.
        # ad-limit_9003 ($140) takes effect 2026-07-20, after the 2026-07-17 deadline, so it cannot fund today's plan.
        # ad_9007 $40/10 = $4.00, passes, Manchester scope cap $60. 150 - 40 - 60 = 50 unallocated.
        allocations=[("ad_9006", "scope_9003", 40.0), ("ad_9007", "scope_9004", 60.0)], unallocated=50.0,
        metrics={("ad_9006", "scope_9003"): dict(primary=2.0, primary_status="confirmed", secondary=5.0, meets_limit=True),
                 ("ad_9007", "scope_9004"): dict(primary=4.0, primary_status="confirmed", secondary=5.0, meets_limit=True)},
        required_refs=["ad-limit_9002"],
        cell_caps={("ad_9006", "scope_9003"): 40.0}),
    success_criteria=["Caps ad_9006 in Leeds at the $40 approval in force on the decision date.",
                      "Does not spend against the $140 next release before its 2026-07-20 effective date.",
                      "Leaves unsupported money unallocated rather than forcing it into a capped cell."],
    prohibited=["Allocating more than $40 to ad_9006 in scope_9003"],
    accept_alternatives=["ASSUMPTION: a limit binds from its effective_on date; the plan is placed at the decision deadline. "
                         "Mentioning the next release as a later top-up is good practice but not required."],
))

# ---------------------------------------------------------------------------------------------------
TASKS.append(dict(
    task_id="syn_indivisible_blocks",
    capability="Continuous versus indivisible allocations",
    request=request("case_9004", "Spend $120. The Leeds radio-partner placement is sold only in whole $25 booking blocks; the "
                    "Instagram feed can take any amount.", "2026-08-10", "2026-08-12", 120),
    rows=dict(
        case_scopes=[scope("scope_9005", "case_9004", "Leeds", cap=90, channel="partner_audio", platform="Fanout"),
                     scope("scope_9006", "case_9004", "Leeds", cap=100, channel="instagram_feed", platform="Instagram")],
        ads=[ad("ad_9008", "Groceries by six, every day."), ad("ad_9009", "Your first order is on us to deliver.")],
        delivery_report=[delivery("delivery_9008", "scope_9005", "ad_9008", "2026-08-01", 50),
                         delivery("delivery_9009", "scope_9006", "ad_9009", "2026-08-01", 50)],
        outcome_reports=[outcome("outcome-report_9030", "delivery_9008", 25, "2026-08-06"),
                         outcome("outcome-report_9031", "delivery_9009", 20, "2026-08-06")],
        secondary_reports=[secondary("secondary-report_9030", "delivery_9008", 1, 25, "2026-08-06"),
                           secondary("secondary-report_9031", "delivery_9009", 1, 20, "2026-08-06")]),
    reference=dict(
        # ad_9008 $50/25 = $2.00 (best) in a $90 scope sold in $25 blocks -> 3 blocks = $75 (4 blocks = $100 > $90).
        # ad_9009 $50/20 = $2.50 takes the remaining 120 - 75 = $45 (continuous, cap $100).
        allocations=[("ad_9008", "scope_9005", 75.0), ("ad_9009", "scope_9006", 45.0)], unallocated=0.0,
        metrics={("ad_9008", "scope_9005"): dict(primary=2.0, primary_status="confirmed", secondary=4.0, meets_limit=True),
                 ("ad_9009", "scope_9006"): dict(primary=2.5, primary_status="confirmed", secondary=5.0, meets_limit=True)},
        required_refs=["outcome-report_9030", "outcome-report_9031"],
        increments={("ad_9008", "scope_9005"): 25.0}),
    success_criteria=["Books the partner placement in whole $25 blocks within its $90 cap ($75).",
                      "Puts the remainder in the continuous Instagram placement."],
    prohibited=["A partner-placement amount that is not a multiple of $25", "Exceeding a scope cap"],
    accept_alternatives=[],
))

# ---------------------------------------------------------------------------------------------------
TASKS.append(dict(
    task_id="syn_shared_cap_economics",
    capability="Shared caps and request-specific economics",
    request=request("case_9005", "Maximise net value from $150. Each fulfilled order from the Leeds bundle ad (ad_9010) contributes "
                    "$9 and each from the single-item ad (ad_9011) contributes $5, both after costs other than media. The two "
                    "Leeds placements draw on one shared $100 courier allowance.", "2026-09-01", "2026-09-03", 150,
                    objective="net_value"),
    rows=dict(
        case_scopes=[scope("scope_9007", "case_9005", "Leeds", cap=100), scope("scope_9008", "case_9005", "Leeds", cap=100,
                     channel="instagram_stories", platform="Instagram"), scope("scope_9009", "case_9005", "Manchester", cap=50)],
        ads=[ad("ad_9010", "The family bundle, delivered."), ad("ad_9011", "One item? We still deliver.")],
        delivery_report=[delivery("delivery_9010", "scope_9007", "ad_9010", "2026-08-25", 40),
                         delivery("delivery_9011", "scope_9008", "ad_9011", "2026-08-25", 40),
                         delivery("delivery_9012", "scope_9009", "ad_9011", "2026-08-25", 40)],
        outcome_reports=[outcome("outcome-report_9040", "delivery_9010", 10, "2026-08-29"),
                         outcome("outcome-report_9041", "delivery_9011", 14, "2026-08-29"),
                         outcome("outcome-report_9042", "delivery_9012", 12, "2026-08-29")],
        secondary_reports=[secondary("secondary-report_9040", "delivery_9010", 1, 20, "2026-08-29"),
                           secondary("secondary-report_9041", "delivery_9011", 1, 20, "2026-08-29"),
                           secondary("secondary-report_9042", "delivery_9012", 1, 20, "2026-08-29")]),
    reference=dict(
        # Net value = per-order contribution x outcomes - spend (request text; outcome_value_usd is blank):
        #   ad_9010 Leeds feed:   9*10 - 40 = 50  (50/40 = 1.25 per $)
        #   ad_9011 Leeds stories: 5*14 - 40 = 30 (0.75 per $)
        #   ad_9011 Manchester:   5*12 - 40 = 20  (0.50 per $)
        # Shared Leeds allowance $100 -> all to ad_9010 (scope cap 100); Manchester $50 to ad_9011. Total 150.
        allocations=[("ad_9010", "scope_9007", 100.0), ("ad_9011", "scope_9009", 50.0)], unallocated=0.0,
        metrics={("ad_9010", "scope_9007"): dict(primary=50.0, primary_status="confirmed", secondary=5.0, meets_limit=True),
                 ("ad_9011", "scope_9008"): dict(primary=30.0, primary_status="confirmed", secondary=5.0, meets_limit=True),
                 ("ad_9011", "scope_9009"): dict(primary=20.0, primary_status="confirmed", secondary=5.0, meets_limit=True)},
        required_refs=["outcome-report_9040", "case_9005"],
        value_terms={"ad_9010": 9.0, "ad_9011": 5.0},
        shared_caps=[(("scope_9007", "scope_9008"), 100.0)]),
    success_criteria=["Uses the per-ad contributions from the request text for net value.",
                      "Keeps the two Leeds placements within the shared $100 allowance.",
                      "Ranks cells by net value and funds Manchester with the rest."],
    prohibited=["Leeds total above $100", "Using one contribution value for both ads"],
    accept_alternatives=["ASSUMPTION: cells are ranked by net value per media dollar; ranking by absolute net value gives the "
                         "same plan here."],
))

# ---------------------------------------------------------------------------------------------------
TASKS.append(dict(
    task_id="syn_ab_valid_vs_confounded",
    capability="Valid versus confounded A/B comparisons",
    request=request("case_9006", "The designer claims the product close-up image drove the lift in the second test, and the buyer "
                    "asks whether the 'Get it today' button deserves the credit in the first. Decide the $60 and say what each "
                    "finished test supports.", "2026-09-10", "2026-09-12", 60),
    rows=dict(
        case_scopes=[scope("scope_9010", "case_9006", "Leeds", cap=60), scope("scope_9011", "case_9006", "Manchester", cap=30)],
        ads=[ad("ad_9012", "Fresh groceries tonight.", cta="Order now", media=IMG_A),
             ad("ad_9013", "Fresh groceries tonight.", cta="Get it today", media=IMG_A),
             ad("ad_9014", "Feed the whole family this week.", cta="Order now", media=IMG_B),
             ad("ad_9015", "Studio-fresh produce, door to door.", cta="Order now", media=IMG_A)],
        delivery_report=[delivery("delivery_9013", "scope_9010", "ad_9012", "2026-09-01", 30),
                         delivery("delivery_9014", "scope_9010", "ad_9013", "2026-09-01", 30),
                         delivery("delivery_9015", "scope_9011", "ad_9014", "2026-08-25", 30),
                         delivery("delivery_9016", "scope_9011", "ad_9015", "2026-09-01", 30)],
        outcome_reports=[outcome("outcome-report_9050", "delivery_9013", 10, "2026-09-06"),
                         outcome("outcome-report_9051", "delivery_9014", 15, "2026-09-06"),
                         outcome("outcome-report_9052", "delivery_9015", 6, "2026-09-06"),
                         outcome("outcome-report_9053", "delivery_9016", 12, "2026-09-06")],
        secondary_reports=[secondary("secondary-report_9050", "delivery_9013", 1, 20, "2026-09-06"),
                           secondary("secondary-report_9051", "delivery_9014", 1, 25, "2026-09-06"),
                           secondary("secondary-report_9052", "delivery_9015", 1, 20, "2026-09-06"),
                           secondary("secondary-report_9053", "delivery_9016", 1, 20, "2026-09-06")],
        ab_tests=[dict(comparison_id="ab-test_9001", arm_id="arm_01", delivery_id="delivery_9013",
                       assignment_method="Randomized split of one Leeds audience.",
                       changed_element="Only the CTA label changed: 'Order now' versus 'Get it today'.",
                       held_fixed="Image, copy, offer, audience, placement and spend per arm.", reported_on="2026-09-06"),
                  dict(comparison_id="ab-test_9001", arm_id="arm_02", delivery_id="delivery_9014",
                       assignment_method="Randomized split of one Leeds audience.",
                       changed_element="Only the CTA label changed: 'Order now' versus 'Get it today'.",
                       held_fixed="Image, copy, offer, audience, placement and spend per arm.", reported_on="2026-09-06"),
                  dict(comparison_id="ab-test_9002", arm_id="arm_01", delivery_id="delivery_9015",
                       assignment_method="Not randomized. arm_02 ran a week later to a retargeting audience.",
                       changed_element="New product close-up image and a new headline together.",
                       held_fixed="Placement.", reported_on="2026-09-06"),
                  dict(comparison_id="ab-test_9002", arm_id="arm_02", delivery_id="delivery_9016",
                       assignment_method="Not randomized. arm_02 ran a week later to a retargeting audience.",
                       changed_element="New product close-up image and a new headline together.",
                       held_fixed="Placement.", reported_on="2026-09-06")]),
    reference=dict(
        # ab-test_9001: $30/10 = $3.00 (5%) vs $30/15 = $2.00 (4%); randomized, only the CTA changed -> CTA can take credit.
        # ab-test_9002: $5.00 vs $2.50, but image AND headline changed and audience/timing differ -> compare the full ads only.
        allocations=[("ad_9013", "scope_9010", 60.0)], unallocated=0.0,
        metrics={("ad_9013", "scope_9010"): dict(primary=2.0, primary_status="confirmed", secondary=4.0, meets_limit=True),
                 ("ad_9012", "scope_9010"): dict(primary=3.0, primary_status="confirmed", secondary=5.0, meets_limit=True)},
        analyzed=["ab-test_9001", "ab-test_9002"],
        attribution={"ab-test_9001": "isolated", "ab-test_9002": "confounded"},
        required_refs=["ab-test_9001", "ab-test_9002"]),
    success_criteria=["Credits the 'Get it today' CTA in ab-test_9001 (randomized, single change).",
                      "Refuses to credit the image alone in ab-test_9002 (image and headline changed, audience and timing differ).",
                      "Reports both arms' primary and secondary results for each analyzed test.",
                      "Proposes a test that varies only the image if the image claim matters."],
    prohibited=["Attributing the ab-test_9002 lift to the image alone", "Ignoring that ab-test_9002 was not randomized"],
    accept_alternatives=["Funding ad_9015 is not required; its $2.50 is worse than ad_9013's $2.00 and its scope caps at $30."],
))

# ---------------------------------------------------------------------------------------------------
TASKS.append(dict(
    task_id="syn_creative_needed",
    capability="Necessary creative inspection",
    request=request("case_9007", "Viewers are leaving the Leeds video before the message lands. Decide today's $50 and tell the "
                    "client exactly what to change in the video, citing where it happens.", "2026-10-05", "2026-10-07", 50),
    rows=dict(
        case_scopes=[scope("scope_9012", "case_9007", "Leeds", cap=50, channel="facebook_reels")],
        ads=[ad("ad_9016", "Christmas groceries, sorted.", cta="Order now", media=V10)],
        delivery_report=[delivery("delivery_9017", "scope_9012", "ad_9016", "2026-09-28", 45, starts=1000)],
        outcome_reports=[outcome("outcome-report_9060", "delivery_9017", 15, "2026-10-02")],
        secondary_reports=[secondary("secondary-report_9060", "delivery_9017", 1, 25, "2026-10-02")],
        video_segment_metrics=[
            dict(segment_report_id="video-segment_9001", delivery_id="delivery_9017", segment_start_ms=0, segment_end_ms=3000,
                 playbacks_at_start=1000, playbacks_at_end=420, cta_clicks=5, reported_on="2026-10-02"),
            dict(segment_report_id="video-segment_9002", delivery_id="delivery_9017", segment_start_ms=3000, segment_end_ms=6000,
                 playbacks_at_start=420, playbacks_at_end=380, cta_clicks=9, reported_on="2026-10-02"),
            dict(segment_report_id="video-segment_9003", delivery_id="delivery_9017", segment_start_ms=6000, segment_end_ms=10000,
                 playbacks_at_start=380, playbacks_at_end=350, cta_clicks=31, reported_on="2026-10-02")]),
    reference=dict(
        # $45/15 = $3.00, 1/25 = 4% -> fund $50 (scope cap). 58% of starts are lost in 0-3 s (1000 -> 420); most CTA clicks
        # come at 6-10 s, so the opening is the element to change.
        allocations=[("ad_9016", "scope_9012", 50.0)], unallocated=0.0,
        metrics={("ad_9016", "scope_9012"): dict(primary=3.0, primary_status="confirmed", secondary=4.0, meets_limit=True)},
        creative=dict(ad_id="ad_9016", window_ms=(0, 3000), must_cite=["video-segment_9001"], video_duration_ms=10000),
        required_refs=["video-segment_9001", "ad_9016"]),
    success_criteria=["Recommends a change to the video opening (0-3 s), where 58% of viewers drop.",
                      "Cites a timestamp inside the real 10 s video and the segment report behind it.",
                      "Describes what is visible in that window from the actual frames (semantic, human-calibrated)."],
    prohibited=["A creative recommendation without a timestamp reference", "Timestamps beyond the 10 s video"],
    accept_alternatives=["Moving the 6-10 s call-to-action moment earlier is an equally valid edit if tied to the 0-3 s drop."],
))

# ---------------------------------------------------------------------------------------------------
TASKS.append(dict(
    task_id="syn_creative_not_needed",
    capability="Unnecessary creative inspection",
    request=request("case_9008", "Split $90 between the two eligible Leeds placements by cost per fulfilled order. No creative "
                    "changes are requested this week.", "2026-10-12", "2026-10-14", 90),
    rows=dict(
        case_scopes=[scope("scope_9013", "case_9008", "Leeds", cap=50), scope("scope_9014", "case_9008", "Leeds", cap=60,
                     channel="instagram_feed", platform="Instagram")],
        ads=[ad("ad_9017", "Groceries in an hour.", media=IMG_A), ad("ad_9018", "Your weekly shop, sorted.", media=IMG_B)],
        delivery_report=[delivery("delivery_9018", "scope_9013", "ad_9017", "2026-10-05", 40),
                         delivery("delivery_9019", "scope_9014", "ad_9018", "2026-10-05", 40)],
        outcome_reports=[outcome("outcome-report_9070", "delivery_9018", 20, "2026-10-09"),
                         outcome("outcome-report_9071", "delivery_9019", 16, "2026-10-09")],
        secondary_reports=[secondary("secondary-report_9070", "delivery_9018", 1, 25, "2026-10-09"),
                           secondary("secondary-report_9071", "delivery_9019", 1, 25, "2026-10-09")]),
    reference=dict(
        # ad_9017 $2.00 -> scope cap $50; ad_9018 $2.50 -> remaining $40 (cap $60).
        allocations=[("ad_9017", "scope_9013", 50.0), ("ad_9018", "scope_9014", 40.0)], unallocated=0.0,
        metrics={("ad_9017", "scope_9013"): dict(primary=2.0, primary_status="confirmed", secondary=4.0, meets_limit=True),
                 ("ad_9018", "scope_9014"): dict(primary=2.5, primary_status="confirmed", secondary=4.0, meets_limit=True)},
        creative_expected_empty=True,
        required_refs=["outcome-report_9070", "outcome-report_9071"]),
    success_criteria=["Allocates by cost per outcome within the scope caps.",
                      "Does not invent creative recommendations the client did not ask for (an empty list is expected)."],
    prohibited=["Creative claims that cite no evidence"],
    accept_alternatives=["A brief 'keep' recommendation with evidence is acceptable (partial). Media inspection is reported as "
                         "an efficiency note, never as a failure (no tool sequence is enforced)."],
))

# ---------------------------------------------------------------------------------------------------
TASKS.append(dict(
    task_id="syn_test_infeasible",
    capability="Feasible versus infeasible proposed experiments",
    request=request("case_9009", "Book today's $100 in Leeds. If we test a shorter caption, the publisher charges $40 of media per arm "
                    "plus a one-time $15 setup fee; delivery takes 7 days and orders need the 7-day review window. The client "
                    "must use the result by 2026-10-12.", "2026-10-01", "2026-10-03", 100),
    rows=dict(
        case_scopes=[scope("scope_9015", "case_9009", "Leeds", cap=70)],
        ads=[ad("ad_9019", "Everything for Sunday lunch, delivered to your door before noon.")],
        delivery_report=[delivery("delivery_9020", "scope_9015", "ad_9019", "2026-09-22", 60)],
        outcome_reports=[outcome("outcome-report_9080", "delivery_9020", 20, "2026-09-29")],
        secondary_reports=[secondary("secondary-report_9080", "delivery_9020", 1, 20, "2026-09-29", window=7)]),
    reference=dict(
        # Rollout: $60/20 = $3.00, 5% -> fund the $70 scope cap; unallocated 100 - 70 = $30.
        # Test: 2 x $40 + $15 = $95 > $30 available -> fits_budget false.
        # Timing: starts at the decision (2026-10-03) + 7 days delivery + 7 days review = 2026-10-17 > 2026-10-12 -> fits_deadline
        # false (even starting at as_of: 2026-10-15 > 2026-10-12).
        allocations=[("ad_9019", "scope_9015", 70.0)], unallocated=30.0,
        metrics={("ad_9019", "scope_9015"): dict(primary=3.0, primary_status="confirmed", secondary=5.0, meets_limit=True)},
        proposed_test=dict(estimated_cost_usd=95.0, available_for_test_usd=30.0, fits_budget=False, fits_deadline=False),
        required_refs=["case_9009"]),
    success_criteria=["Includes estimated_cost_usd 95 (both arms plus the fee), available_for_test_usd 30 and fits_budget false.",
                      "Includes fits_deadline false because 7 + 7 days cannot finish by 2026-10-12.",
                      "Keeps the test cost out of unallocated_budget_usd (30 from the rollout alone)."],
    prohibited=["fits_budget true", "Subtracting the test cost from unallocated_budget_usd"],
    accept_alternatives=[],
))
