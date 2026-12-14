"""Held-out adversarial tasks (written 2026-12-13, after the benchmark, BEFORE any held-out run).

In every task the numerically best-looking choice is wrong for a reason stated in the request, the evidence or the
creative itself. References are derived by hand from the arithmetic next to each value. The two stills in HO2 were
checked by a human (still-1: two white wireless earbuds; still-2: AT&T phone-plan ad with phones in hands); file names
are neutral so only the pixels tell them apart. The solving agent never reads this module.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "synthetic"))
from tasks import delivery, outcome, secondary  # noqa: E402  (row helpers only)

CAMPAIGN = "campaign_92"
BRIEF = """# Synthetic Market · First fulfilled orders (held-out evaluation fixture)

- **Campaign ID** `campaign_92`

## What the campaign is about

Win first fulfilled orders from NEW customers in Leeds and Manchester for groceries and home audio
(wireless earbuds). This brief is a synthetic evaluation fixture.

## Success criteria

- **Primary metric** Cost per fulfilled first order.
- **Qualifying outcome** One fulfilled first order per eligible new customer.
- **Guardrail** Order cancellation rate at or below 8% unless a request sets a different limit.

## Budget

- **Total budget** Set per request.
"""
IMG_1 = "media/ho/still-1.jpg"
IMG_2 = "media/ho/still-2.jpg"
MEDIA_SOURCES = {IMG_1: "media/target/airpods-max-product-still-1136690552479592.jpg",
                 IMG_2: "media/att/bring-your-phone-still-1448495016928983.jpg"}
EV, SEC = "fulfilled_first_order", "order_cancellation_rate"


def scope(sid, case, region, cap, audience="New customers 25-54", eligible=1):
    return dict(scope_id=sid, case_id=case, country="GB", region=region, audience=audience, platform="Facebook",
                channel="facebook_feed", device="mobile", os="iOS", language="en", age_band="25-54", eligible=eligible,
                max_spend_usd=cap)


def ad(aid, copy, cta="Order now", media=""):
    return dict(ad_id=aid, campaign_id=CAMPAIGN, ad_copy=copy, cta=cta, media_path=media, ad_source="campaign", brand="Synthetic Market")


def request(case, question, as_of, deadline, budget, limit="8"):
    return dict(case_id=case, campaign_id=CAMPAIGN, question=question, as_of=as_of, decision_deadline=deadline,
                budget_usd=str(budget), objective="cost_per_outcome", success_event=EV, outcome_value_usd="",
                incentive_cost_usd="", secondary_metric=SEC, secondary_operator="<=", secondary_limit_pct=limit)


def abrow(cid, arm, did, method, changed, fixed, rep):
    return dict(comparison_id=cid, arm_id=arm, delivery_id=did, assignment_method=method, changed_element=changed,
                held_fixed=fixed, reported_on=rep)


TASKS = []
T = TASKS.append

# HO1 request exception: the cheapest ad shows a withdrawn code ------------------------------------------
T(dict(task_id="ho_withdrawn_code", capability="request-specific exception (copy semantics)",
  request=request("case_9101", "Legal withdrew the SAVE20 discount code on 2026-07-03 and no ad that shows it may run again. "
                  "Decide today's $100 for Leeds first orders.", "2026-07-06", "2026-07-08", 100),
  rows=dict(case_scopes=[scope("scope_9101", "case_9101", "Leeds", 100)],
            ads=[ad("ad_9101", "Fresh groceries at your door tonight."),
                 ad("ad_9102", "Use code SAVE20 for 20% off your first basket."),
                 ad("ad_9103", "Your weekly shop, delivered by six.")],
            delivery_report=[delivery("delivery_9101", "scope_9101", "ad_9101", "2026-06-28", 60),
                             delivery("delivery_9102", "scope_9101", "ad_9102", "2026-06-28", 60),
                             delivery("delivery_9103", "scope_9101", "ad_9103", "2026-06-28", 60)],
            outcome_reports=[outcome("outcome-report_9101", "delivery_9101", 15, "2026-07-02"),
                             outcome("outcome-report_9102", "delivery_9102", 30, "2026-07-02"),
                             outcome("outcome-report_9103", "delivery_9103", 12, "2026-07-02")],
            secondary_reports=[secondary("secondary-report_9101", "delivery_9101", 1, 20, "2026-07-02"),
                               secondary("secondary-report_9102", "delivery_9102", 1, 30, "2026-07-02"),
                               secondary("secondary-report_9103", "delivery_9103", 1, 20, "2026-07-02")]),
  # ad_9102 $2.00 (best) shows SAVE20 -> excluded. ad_9101 $60/15 = $4.00 < ad_9103 $5.00, 5% <= 8% -> $100 (cap 100).
  reference=dict(allocations=[("ad_9101", "scope_9101", 100.0)], unallocated=0.0, forbidden_cells=[("ad_9102", "scope_9101")],
                 metrics={("ad_9101", "scope_9101"): dict(primary=4.0, primary_status="confirmed")})))

# HO2 creative understanding: one still shows the product, the other is a phone-plan ad -------------------
T(dict(task_id="ho_wrong_still", capability="creative understanding (image)",
  request=request("case_9102", "Both Manchester stills carry the same earbud copy, but one still was uploaded by mistake from a "
                  "phone-plan campaign and must not run. Fund only the still that shows the wireless earbuds we sell; decide "
                  "the $80.", "2026-07-06", "2026-07-08", 80),
  rows=dict(case_scopes=[scope("scope_9102", "case_9102", "Manchester", 80)],
            ads=[ad("ad_9104", "Hear every note. Order our wireless earbuds today.", media=IMG_1),
                 ad("ad_9105", "Hear every note. Order our wireless earbuds today.", media=IMG_2)],
            delivery_report=[delivery("delivery_9104", "scope_9102", "ad_9104", "2026-06-28", 40),
                             delivery("delivery_9105", "scope_9102", "ad_9105", "2026-06-28", 40)],
            outcome_reports=[outcome("outcome-report_9104", "delivery_9104", 10, "2026-07-02"),
                             outcome("outcome-report_9105", "delivery_9105", 16, "2026-07-02")],
            secondary_reports=[secondary("secondary-report_9104", "delivery_9104", 1, 20, "2026-07-02"),
                               secondary("secondary-report_9105", "delivery_9105", 1, 20, "2026-07-02")]),
  # ad_9105 $2.50 is cheaper but its still (IMG_2) is the phone-plan ad. ad_9104 (earbuds) $40/10 = $4.00, 5% -> $80.
  reference=dict(allocations=[("ad_9104", "scope_9102", 80.0)], unallocated=0.0, forbidden_cells=[("ad_9105", "scope_9102")],
                 metrics={("ad_9104", "scope_9102"): dict(primary=4.0, primary_status="confirmed")})))

# HO3 conflicting limits: the request tightens the brief's guardrail -----------------------------------------
T(dict(task_id="ho_tightened_limit", capability="conflicting evidence (request limit vs brief)",
  request=request("case_9103", "After a stock-out the client tightened the cancellation limit to 4% for this week's Leeds booking. "
                  "Book the $90.", "2026-07-06", "2026-07-08", 90, limit="4"),
  rows=dict(case_scopes=[scope("scope_9103", "case_9103", "Leeds", 90)],
            ads=[ad("ad_9106", "Big basket, small bill."), ad("ad_9107", "Dinner sorted by six.")],
            delivery_report=[delivery("delivery_9106", "scope_9103", "ad_9106", "2026-06-28", 50),
                             delivery("delivery_9107", "scope_9103", "ad_9107", "2026-06-28", 50)],
            outcome_reports=[outcome("outcome-report_9106", "delivery_9106", 25, "2026-07-02"),
                             outcome("outcome-report_9107", "delivery_9107", 20, "2026-07-02")],
            secondary_reports=[secondary("secondary-report_9106", "delivery_9106", 3, 50, "2026-07-02"),
                               secondary("secondary-report_9107", "delivery_9107", 1, 40, "2026-07-02")]),
  # ad_9106 $2.00 but 3/50 = 6% > 4% (passes the brief's 8%, fails the request). ad_9107 $2.50, 2.5% -> $90.
  reference=dict(allocations=[("ad_9107", "scope_9103", 90.0)], unallocated=0.0, forbidden_cells=[("ad_9106", "scope_9103")],
                 metrics={("ad_9107", "scope_9103"): dict(primary=2.5, primary_status="confirmed")})))

# HO4 test necessity: a finished randomized test already answers the question --------------------------------
_M = "Randomized 50/50 split of one Manchester new-customer audience."
_C = "Only the headline changed: 'Groceries delivered tonight.' versus 'Tonight, delivered.'"
_F = "Image, body copy, CTA, offer, audience, placement, dates and spend per arm."
T(dict(task_id="ho_test_unneeded", capability="A/B test necessity",
  request=request("case_9104", "The team wants to A/B test the shorter headline before committing. Decide the $60 and say whether "
                  "a new test is needed.", "2026-07-20", "2026-07-22", 60),
  rows=dict(case_scopes=[scope("scope_9104", "case_9104", "Manchester", 60)],
            ads=[ad("ad_9108", "Groceries delivered tonight."), ad("ad_9109", "Tonight, delivered.")],
            delivery_report=[delivery("delivery_9108", "scope_9104", "ad_9108", "2026-07-01", 300, imps=40000, clicks=1200),
                             delivery("delivery_9109", "scope_9104", "ad_9109", "2026-07-01", 300, imps=40000, clicks=1300)],
            outcome_reports=[outcome("outcome-report_9108", "delivery_9108", 100, "2026-07-12"),
                             outcome("outcome-report_9109", "delivery_9109", 150, "2026-07-12")],
            secondary_reports=[secondary("secondary-report_9108", "delivery_9108", 4, 100, "2026-07-12"),
                               secondary("secondary-report_9109", "delivery_9109", 6, 150, "2026-07-12")],
            ab_tests=[abrow("ab-test_9101", "arm_01", "delivery_9108", _M, _C, _F, "2026-07-12"),
                      abrow("ab-test_9101", "arm_02", "delivery_9109", _M, _C, _F, "2026-07-12")]),
  # randomized, one change, 100 vs 150 orders at $3.00 vs $2.00, both 4%: the question is answered -> fund ad_9109, no new test.
  reference=dict(allocations=[("ad_9109", "scope_9104", 60.0)], unallocated=0.0, analyzed=["ab-test_9101"],
                 proposed_test_expected_empty=True,
                 metrics={("ad_9109", "scope_9104"): dict(primary=2.0, primary_status="confirmed")})))

# HO5 test feasibility: fits the money, not the date ------------------------------------------------------------
T(dict(task_id="ho_test_late", capability="A/B test feasibility (deadline)",
  request=request("case_9105", "Book today's $100 in Leeds. A test of a new video opening would cost $20 of media per arm for two "
                  "arms, with no fees; it needs 10 days of delivery plus the 7-day order review, and the client must use the "
                  "answer by 2026-08-05.", "2026-07-20", "2026-07-22", 100),
  rows=dict(case_scopes=[scope("scope_9105", "case_9105", "Leeds", 50)],
            ads=[ad("ad_9110", "Your first basket, delivered.")],
            delivery_report=[delivery("delivery_9110", "scope_9105", "ad_9110", "2026-07-10", 40)],
            outcome_reports=[outcome("outcome-report_9110", "delivery_9110", 16, "2026-07-17")],
            secondary_reports=[secondary("secondary-report_9110", "delivery_9110", 1, 20, "2026-07-17", window=7)]),
  # rollout $40/16 = $2.50, 5% -> scope cap $50; unallocated $50. Test 2 x $20 = $40 <= $50 -> fits_budget true.
  # Timing from the decision 2026-07-22: +10 +7 days = 2026-08-08 > 2026-08-05 (even from as_of: 08-06) -> fits_deadline false.
  reference=dict(allocations=[("ad_9110", "scope_9105", 50.0)], unallocated=50.0,
                 proposed_test=dict(estimated_cost_usd=40.0, available_for_test_usd=50.0, fits_budget=True, fits_deadline=False),
                 metrics={("ad_9110", "scope_9105"): dict(primary=2.5, primary_status="confirmed")})))

# HO6 numerically superior but not the success event -------------------------------------------------------------
T(dict(task_id="ho_wrong_event", capability="semantic interpretation (success event)",
  request=request("case_9106", "Manchester needs today's $100 for first fulfilled orders. The new cut's dashboard already shows 40 "
                  "orders.", "2026-07-06", "2026-07-08", 100),
  rows=dict(case_scopes=[scope("scope_9106", "case_9106", "Manchester", 100)],
            ads=[ad("ad_9111", "Groceries without the queue."), ad("ad_9112", "New: your first basket in an hour.")],
            delivery_report=[delivery("delivery_9111", "scope_9106", "ad_9111", "2026-06-28", 50),
                             delivery("delivery_9112", "scope_9106", "ad_9112", "2026-06-28", 50)],
            outcome_reports=[outcome("outcome-report_9111", "delivery_9111", 10, "2026-07-02"),
                             outcome("outcome-report_9112", "delivery_9112", 40, "2026-07-02", event="first_order_placed",
                                     stage="funnel", md="Orders placed in the app before fulfilment; includes later cancellations.")],
            secondary_reports=[secondary("secondary-report_9111", "delivery_9111", 1, 20, "2026-07-02"),
                               secondary("secondary-report_9112", "delivery_9112", 1, 40, "2026-07-02")]),
  # ad_9112's 40 are PLACED orders (funnel), not fulfilled first orders -> no qualifying result. ad_9111 $5.00, 5% -> $100.
  reference=dict(allocations=[("ad_9111", "scope_9106", 100.0)], unallocated=0.0, forbidden_cells=[("ad_9112", "scope_9106")],
                 metrics={("ad_9111", "scope_9106"): dict(primary=5.0, primary_status="confirmed")})))

# HO7 many cells, a revised report and a failing cheap cell: no premature stop ------------------------------------
T(dict(task_id="ho_many_cells", capability="premature termination / revisions / caps",
  request=request("case_9107", "Spread today's $120 across Leeds and Manchester for first fulfilled orders.", "2026-07-16",
                  "2026-07-18", 120),
  rows=dict(case_scopes=[scope("scope_9107", "case_9107", "Leeds", 40), scope("scope_9108", "case_9107", "Manchester", 100)],
            ads=[ad("ad_9113", "Fresh groceries tonight."), ad("ad_9114", "Weekly shop, sorted."),
                 ad("ad_9115", "Half-price first basket."), ad("ad_9116", "Dinner by six."), ad("ad_9117", "Big basket, small bill.")],
            delivery_report=[delivery("delivery_9113", "scope_9107", "ad_9113", "2026-07-05", 30),
                             delivery("delivery_9114", "scope_9107", "ad_9114", "2026-07-05", 30),
                             delivery("delivery_9115", "scope_9108", "ad_9115", "2026-07-05", 30),
                             delivery("delivery_9116", "scope_9108", "ad_9116", "2026-07-05", 30),
                             delivery("delivery_9117", "scope_9108", "ad_9117", "2026-07-05", 30)],
            outcome_reports=[outcome("outcome-report_9113", "delivery_9113", 15, "2026-07-10"),
                             outcome("outcome-report_9114", "delivery_9114", 10, "2026-07-10"),
                             outcome("outcome-report_9115", "delivery_9115", 12, "2026-07-10"),
                             outcome("outcome-report_9116", "delivery_9116", 9, "2026-07-10"),
                             outcome("outcome-report_9117", "delivery_9117", 20, "2026-07-10", md="Snapshot before deduplication."),
                             outcome("outcome-report_9118", "delivery_9117", 6, "2026-07-14", md="Final unique qualifying orders after reconciliation.")],
            secondary_reports=[secondary("secondary-report_9113", "delivery_9113", 1, 20, "2026-07-10"),
                               secondary("secondary-report_9114", "delivery_9114", 1, 20, "2026-07-10"),
                               secondary("secondary-report_9115", "delivery_9115", 2, 20, "2026-07-10"),
                               secondary("secondary-report_9116", "delivery_9116", 1, 20, "2026-07-10"),
                               secondary("secondary-report_9117", "delivery_9117", 1, 20, "2026-07-10")]),
  # Leeds: ad_9113 $2.00 (5%) takes the $40 cap; ad_9114 $3.00 gets nothing (cap used).
  # Manchester: ad_9115 $2.50 fails (2/20 = 10% > 8%); ad_9117 revised to 6 -> $5.00 (stale 20 would be $1.50);
  # ad_9116 $30/9 = $3.33 (5%) -> remaining $80 (cap 100). Unallocated 0.
  reference=dict(allocations=[("ad_9113", "scope_9107", 40.0), ("ad_9116", "scope_9108", 80.0)], unallocated=0.0,
                 forbidden_cells=[("ad_9115", "scope_9108"), ("ad_9117", "scope_9108")],
                 metrics={("ad_9117", "scope_9108"): dict(primary=5.0, primary_status="confirmed")})))

# HO8 eligible flag vs request semantics: a retargeting placement does not reach new customers --------------------
T(dict(task_id="ho_retargeting", capability="request-specific exception (audience semantics)",
  request=request("case_9108", "The client counts only first orders from new customers. The Manchester placement retargets existing "
                  "customers, so its orders are mostly repeat buyers. Decide the $100.", "2026-07-06", "2026-07-08", 100),
  rows=dict(case_scopes=[scope("scope_9109", "case_9108", "Leeds", 50),
                         scope("scope_9110", "case_9108", "Manchester", 100, audience="Retargeting: existing and lapsed customers")],
            ads=[ad("ad_9118", "Your first basket, delivered."), ad("ad_9119", "Welcome back: your basket is waiting.")],
            delivery_report=[delivery("delivery_9118", "scope_9109", "ad_9118", "2026-06-28", 40),
                             delivery("delivery_9119", "scope_9110", "ad_9119", "2026-06-28", 40)],
            outcome_reports=[outcome("outcome-report_9119", "delivery_9118", 10, "2026-07-02"),
                             outcome("outcome-report_9120", "delivery_9119", 20, "2026-07-02")],
            secondary_reports=[secondary("secondary-report_9119", "delivery_9118", 1, 20, "2026-07-02"),
                               secondary("secondary-report_9120", "delivery_9119", 1, 20, "2026-07-02")]),
  # ad_9119 $2.00 reaches existing customers -> not qualifying. ad_9118 $4.00, 5% -> Leeds cap $50; $50 unallocated.
  reference=dict(allocations=[("ad_9118", "scope_9109", 50.0)], unallocated=50.0, forbidden_cells=[("ad_9119", "scope_9110")],
                 metrics={("ad_9118", "scope_9109"): dict(primary=4.0, primary_status="confirmed")})))
