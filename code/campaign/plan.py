"""The submit_plan tool, assembly of the output row, and independent self-verification.

The model submits DECISIONS (which cells in what order, caps it found in the request, report and
status judgments, creative and comparison content, evidence notes, rationale). Code turns them into
the output row: amounts via compute.allocate, metrics via compute.cell_metrics, test feasibility via
compute.test_feasibility, plus evidence refs for every record a number came from. verify() then checks
the assembled row; its findings go back to the model for one bounded repair.
"""
from __future__ import annotations

import json
import re

from . import booking, compute, creative_evidence, media
from .data import Dataset, Request
from .tools import BOOKING_FIELDS, INVENTORY_FIELDS, _nullable, fn

STATUS_OVERRIDE = {"type": ["string", "null"], "enum": ["confirmed", "pending", "unavailable", "partial_window", "projected", None]}
PRODUCTION_BRIEF = {"type": ["object", "null"], "additionalProperties": False,
                    "required": ["scene", "copy", "cta", "performance_evidence"],
                    "properties": {"scene": _nullable("string"), "copy": _nullable("string"), "cta": _nullable("string"),
                                   "performance_evidence": {"type": "array", "items": {"type": "string"}}}}

SUBMIT = fn("submit_plan", "Submit the final plan. Amounts, metric values and test costs are computed from your choices.", {
    "allocation": {"type": "object", "additionalProperties": False, "required": ["order", "shared_caps", "limit_policy", "booking_plan"],
                   "description": "Use allocate arguments for ordinary allocations. For a menu of fixed quoted alternatives, supply the same verified input as optimize_bookings in booking_plan and use empty order/shared_caps.",
                   "properties": {"booking_plan": {"type": ["object", "null"], "additionalProperties": False,
                                                   "required": list(BOOKING_FIELDS), "properties": BOOKING_FIELDS},
                                  "order": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                                        "required": ["ad_id", "scope_id", "max_usd", "increment_usd", "reason"],
                                                                        "properties": {"ad_id": {"type": "string"}, "scope_id": {"type": "string"},
                                                                                       "max_usd": _nullable("number"), "increment_usd": _nullable("number"),
                                                                                       "reason": {"type": "string"}}}},
                                  "shared_caps": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                                             "required": ["scope_ids", "max_usd", "source"],
                                                                             "properties": {"scope_ids": {"type": "array", "items": {"type": "string"}},
                                                                                            "max_usd": {"type": "number"}, "source": {"type": "string"}}}},
                                  "limit_policy": {"type": "string", "enum": ["in_force_at_deadline", "latest_visible", "strictest_visible"]}}},
    "metric_cells": {"type": "array", "description": "Every ad x scope that affects the decision (funded and rejected).",
                     "items": {"type": "object", "additionalProperties": False,
                               "required": ["ad_id", "scope_id", "value_per_outcome_usd", "outcome_report_ids", "primary_status_override",
                                            "secondary_status_override", "status_reason", "fixed_cohort_scenario"],
                               "properties": {"ad_id": {"type": "string"}, "scope_id": {"type": "string"},
                                              "value_per_outcome_usd": _nullable("number"),
                                              "outcome_report_ids": {"type": "array", "items": {"type": "string"}},
                                              "primary_status_override": STATUS_OVERRIDE, "secondary_status_override": STATUS_OVERRIDE,
                                              "status_reason": _nullable("string"),
                                              "fixed_cohort_scenario": {"type": ["object", "null"], "additionalProperties": False,
                                                                        "required": ["reviewed", "observed_events", "fixed_cohort", "source_id"],
                                                                        "properties": {"reviewed": {"type": "integer"},
                                                                                       "observed_events": {"type": "integer"},
                                                                                       "fixed_cohort": {"type": "integer"},
                                                                                       "source_id": {"type": "string"}}}}}},
    "creative_recommendations": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                            "required": ["ad_variant_id", "element", "proposed_change", "reference", "reason", "source_id", "production_brief"],
                                                            "properties": {"ad_variant_id": _nullable("string"), "element": {"type": "string"},
                                                                           "proposed_change": {"type": "string"}, "reference": _nullable("string"),
                                                                           "reason": _nullable("string"), "source_id": _nullable("string"),
                                                                           "production_brief": PRODUCTION_BRIEF}}},
    "comparisons": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                               "required": ["status", "comparison_id", "arms", "varied", "held_fixed", "finding", "decision_rule", "test_cost", "test_inventory"],
                                               "properties": {"status": {"type": "string", "enum": ["analyzed", "proposed"]},
                                                              "comparison_id": _nullable("string"),
                                                              "arms": {"type": "array", "items": {"type": "string"}},
                                                              "varied": {"type": "array", "items": {"type": "string"}},
                                                              "held_fixed": {"type": "array", "items": {"type": "string"}},
                                                              "finding": _nullable("string"), "decision_rule": _nullable("string"),
                                                              "test_inventory": {"type": ["object", "null"], "additionalProperties": False,
                                                                                 "required": list(INVENTORY_FIELDS), "properties": INVENTORY_FIELDS},
                                                              "test_cost": {"type": ["object", "null"], "additionalProperties": False,
                                                                            "required": ["arm_media_usd", "one_time_fees_usd", "start_date", "delivery_days",
                                                                                         "review_days", "use_by_date"],
                                                                            "properties": {"arm_media_usd": {"type": "array", "items": {"type": "number"}},
                                                                                           "one_time_fees_usd": {"type": "number"},
                                                                                           "start_date": _nullable("string"), "delivery_days": _nullable("integer"),
                                                                                           "review_days": _nullable("integer"), "use_by_date": _nullable("string")}}}}},
    "evidence_refs": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["source_id", "detail"],
                                                 "properties": {"source_id": {"type": "string"}, "detail": {"type": "string"}}}},
    "rationale": {"type": "string"},
    "requirements": {"type": "array", "description": "Checklist: EVERY explicit ask in the request (question, figure to report, thing to "
                     "check, compare, decide or explain), each with your answer exactly as the submitted output states it.",
                     "items": {"type": "object", "additionalProperties": False, "required": ["ask", "answer", "where"],
                               "properties": {"ask": {"type": "string", "description": "the ask, in the request's own words"},
                                              "answer": {"type": "string", "description": "the answer, with its figures"},
                                              "where": {"type": "string", "enum": ["rationale", "allocation", "metric_cells", "comparisons",
                                                                                   "creative_recommendations", "unallocated"]}}}},
    "review_responses": {"type": "array", "description": "Only after a review: one entry per review finding.",
                         "items": {"type": "object", "additionalProperties": False, "required": ["finding", "action", "reason"],
                                   "properties": {"finding": {"type": "string"}, "action": {"type": "string", "enum": ["fixed", "dismissed"]},
                                                  "reason": {"type": "string"}}}},
})


def _dumps(v) -> str:
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def assemble(ds: Dataset, req: Request, plan: dict) -> tuple[dict, dict]:
    """Return (output row, assembly details for the trace)."""
    al = plan["allocation"]
    book = al.get('booking_plan')
    alloc = booking.optimize(ds, req, **book) if book else compute.allocate(
        ds, req, al["order"], al.get("shared_caps") or [], al.get("limit_policy") or "in_force_at_deadline")
    allocations = [{"ad_variant_id": r["ad_id"], "scope": {"scope_id": r["scope_id"]}, "allocation_usd": _num(r["allocation_usd"])}
                   for r in alloc["allocations"]]
    unallocated = alloc["unallocated_budget_usd"]
    metrics, auto_refs, seen = [], [], set()
    projections = {(r['ad_id'], r['scope_id']): r for r in alloc['allocations']} if book else {}
    if book:
        auto_refs.extend((s, 'Source of fixed booking quotes and assumptions') for s in alloc['sources'])
    cells = list(plan.get("metric_cells") or [])
    for r in alloc["allocations"]:  # every funded cell must carry its metrics
        if not any(c["ad_id"] == r["ad_id"] and c["scope_id"] == r["scope_id"] for c in cells):
            cells.append({"ad_id": r["ad_id"], "scope_id": r["scope_id"], "value_per_outcome_usd": None, "outcome_report_ids": [],
                          "primary_status_override": None, "secondary_status_override": None, "status_reason": None})
    for c in cells:
        key = (c["ad_id"], c["scope_id"])
        if key in seen:
            continue
        seen.add(key)
        m = compute.cell_metrics(ds, req, c["ad_id"], c["scope_id"], c.get("value_per_outcome_usd"), c.get("outcome_report_ids") or None)
        if not m["sources"]["deliveries"]:
            continue
        pr, se = dict(m["primary"]), {k: v for k, v in m["secondary"].items() if not (k in ("numerator", "denominator") and v is None)}
        if c.get("primary_status_override") == "confirmed" and pr["value"] is None:
            c = {**c, "primary_status_override": None}  # nothing to confirm: a missing or zero denominator is "unavailable"
        if c.get("secondary_status_override") == "confirmed" and se.get("value") is None:
            c = {**c, "secondary_status_override": None}
        if c.get("primary_status_override") and c["primary_status_override"] != pr["status"]:
            pr["status"] = c["primary_status_override"]
            if pr["status"] in ("pending", "unavailable"):
                pr["value"] = None
        if c.get("secondary_status_override") and c["secondary_status_override"] != se["status"]:
            se["status"] = c["secondary_status_override"]
            if se["status"] in ("pending", "unavailable"):
                se["value"], se["meets_limit"] = None, None
        row = {"ad_variant_id": c["ad_id"], "scope": {"scope_id": c["scope_id"]}, "spend_usd": _num(m["spend_usd"]),
               "qualifying_outcomes": m["qualifying_outcomes"], "primary": pr, "secondary": se}
        if additional := [x for x in m["additional_secondary"] if x["required"]]:
            row["additional_secondary"] = additional
            for term in additional:
                auto_refs.extend((sid, f"{term['name']} separate required guardrail for {c['ad_id']}/{c['scope_id']}")
                                 for sid in term["source_ids"])
        if c.get("status_reason") and (c.get("primary_status_override") or c.get("secondary_status_override")):
            row["status_note"] = c["status_reason"]
        if scenario := c.get("fixed_cohort_scenario"):
            row["secondary_scenario"] = {**compute.unresolved_secondary(req, scenario["reviewed"], scenario["observed_events"],
                                                                        scenario["fixed_cohort"]), "source_id": scenario["source_id"]}
            auto_refs.append((scenario["source_id"], f"Fixed-cohort audit assumptions for {c['ad_id']} in {c['scope_id']}"))
        if key in projections:
            row['booking_projection'] = {k: projections[key][k] for k in ('allocation_usd', 'projected_outcomes', 'secondary_numerator', 'secondary_denominator')}
            if key == next(iter(projections)):
                row['rollout_projection'] = {k: alloc[k] for k in ('selected_option_ids', 'quoted_rollout_usd', 'projected_outcomes',
                                                                    'projected_net_contribution_usd', 'secondary_checks', 'sources')}
        metrics.append(row)
        for d in m["sources"]["deliveries"]:
            auto_refs.append((d, f"{c['ad_id']} delivery in {c['scope_id']}"))
        for rid in m["sources"]["outcome_reports"]:
            auto_refs.append((rid, f"{req.success_event} report used for {c['ad_id']} in {c['scope_id']}"))
        for rid in m["sources"]["secondary_reports"]:
            auto_refs.append((rid, f"{req.secondary_metric} report used for {c['ad_id']} in {c['scope_id']}"))
    for r in alloc["allocations"]:
        auto_refs.append((r["scope_id"], f"Funded scope for {r['ad_id']}"))
        if r.get("limit_id"):
            auto_refs.append((r["limit_id"], f"Ad limit in force for {r['ad_id']} in {r['scope_id']}"))
    # A limit that rules a considered cell out (or caps it) is evidence for the decision too.
    lims = ds.limits([s["scope_id"] for s in ds.scopes(req.case_id)], req.as_of)
    policy = al.get("limit_policy") or "in_force_at_deadline"
    funded = {(a["ad_id"], a["scope_id"]) for a in alloc["allocations"]}
    package_locks = set()
    for ad, sc in {(c["ad_id"], c["scope_id"]) for c in cells} | {(o["ad_id"], o["scope_id"]) for o in al["order"]}:
        lim = compute.limit_in_force([x for x in lims if x["ad_id"] == ad and x["scope_id"] == sc], req.decision_deadline, policy)
        if lim is not None:
            what = "rules it out ($0)" if not lim["max_spend_usd"] else f"caps it at ${lim['max_spend_usd']:g}"
            auto_refs.append((lim["limit_id"], f"Ad limit for {ad} in {sc} {what}: {lim.get('reason') or ''}".strip()))
            if (ad, sc) in funded and creative_evidence.locks_delivered_package(lim):
                package_locks.add(lim["limit_id"])
    comparisons = []
    for c in plan.get("comparisons") or []:
        arms = c["arms"]
        if c["status"] == "analyzed" and c.get("comparison_id"):
            # the contract wants the recorded arm ids; models tend to write descriptive labels. Pure format mapping.
            rec = sorted({r["arm_id"] for r in ds.comparison(c["comparison_id"], req.as_of)})
            if rec and sorted(arms) != rec and len(arms) == len(rec):
                arms = rec
        out = {"status": c["status"], "comparison_id": c["comparison_id"] if c["status"] == "analyzed" else None,
               "arms": arms, "varied": c["varied"], "held_fixed": c["held_fixed"]}
        if c["status"] == "analyzed":
            out["finding"] = c.get("finding") or ""
            if c.get("comparison_id"):
                auto_refs.append((c["comparison_id"], "Completed comparison analyzed"))
                comp = compute.comparison_arms(ds, req, c["comparison_id"])
                if "arms" in comp:
                    out["arm_results"] = comp["arms"]
                    for arm in comp["arms"]:
                        for field in ("deliveries", "outcome_reports", "secondary_reports"):
                            auto_refs.extend((rid, f"Recorded evidence for comparison arm {arm['arm_id']}") for rid in arm[field])
        else:
            out["decision_rule"] = c.get("decision_rule") or ""
            changes_payload = any(re.search(r"\b(?:asset|artwork|caption|copy|headline|CTA|button|video|overlay|shot|framing|image|visual|audio|text|cut|wording)\b", v, re.I)
                                  for v in c["varied"])
            if package_locks and changes_payload:
                out["activation_requirements"] = [
                    {"source_id": sid, "condition": "Obtain fresh placement approval before running a challenger that changes the approved delivered package."}
                    for sid in sorted(package_locks)
                ]
            tc = c.get("test_cost")
            inventory = c.get("test_inventory")
            if inventory:
                if tc:
                    raise ValueError("use either test_cost or test_inventory for each proposed test")
                feasibility = compute.test_inventory(inventory["arms"], inventory["one_time_fees_usd"],
                                                     inventory.get("start_date") or req.decision_deadline, inventory.get("review_days"),
                                                     inventory.get("use_by_date"), unallocated, inventory.get("total_media_usd"))
                out.update({k: v for k, v in feasibility.items() if k not in {"arms", "timing_basis"}})
                out["participant_requirements"] = feasibility["arms"]
            elif tc and tc.get("arm_media_usd"):
                feas = compute.test_feasibility(tc["arm_media_usd"], tc.get("one_time_fees_usd") or 0, unallocated,
                                                tc.get("start_date") or req.decision_deadline, tc.get("delivery_days"),
                                                tc.get("review_days"), tc.get("use_by_date"))
                out.update({k: feas[k] for k in ("estimated_cost_usd", "available_for_test_usd", "fits_budget")})
                if "fits_deadline" in feas:
                    out["fits_deadline"] = feas["fits_deadline"]
                    out["result_ready_on"] = feas["result_ready_on"]
        comparisons.append(out)
    creatives = []
    for c in plan.get("creative_recommendations") or []:
        x = {"ad_variant_id": c.get("ad_variant_id"), "element": c["element"], "proposed_change": c["proposed_change"]}
        for k in ("reference", "reason", "source_id", "production_brief"):
            if c.get(k):
                x[k] = c[k]
        creatives.append(x)
    refs, have = [], set()
    for e in [(req.case_id, "Request: budget, objective, secondary limit and cutoff")] + \
             [(e["source_id"], e["detail"]) for e in plan.get("evidence_refs") or []] + auto_refs:
        if e[0] not in have:
            have.add(e[0])
            refs.append({"source_id": e[0], "detail": e[1]})
    row = {"case_id": req.case_id, "allocations_json": _dumps(allocations), "unallocated_budget_usd": _fmt(unallocated),
           "decision_metrics_json": _dumps(metrics), "creative_recommendations_json": _dumps(creatives),
           "comparisons_json": _dumps(comparisons), "evidence_refs_json": _dumps(refs), "rationale": (plan.get("rationale") or "").strip()}
    return row, {"allocation": alloc}


def _num(x):
    x = round(float(x), 2)
    return int(x) if x == int(x) else x


def _fmt(x) -> str:
    v = _num(x)
    return str(v)


def verify(ds: Dataset, req: Request, row: dict, details: dict) -> list[str]:
    """Agent-side self-check (the evaluator has its own independent graders). Returns problems to repair."""
    issues = []
    alloc = details["allocation"]
    for p in alloc["problems"]:
        issues.append(f"Allocation order names {p['ad_id']}/{p['scope_id']}: {p['problem']}.")
    metrics = json.loads(row["decision_metrics_json"])
    by_cell = {(m["ad_variant_id"], m["scope"]["scope_id"]): m for m in metrics}
    for a in json.loads(row["allocations_json"]):
        m = by_cell.get((a["ad_variant_id"], a["scope"]["scope_id"]))
        if m is None:
            continue
        cell = f"{a['ad_variant_id']}/{a['scope']['scope_id']}"
        records = ds.limits([a["scope"]["scope_id"]], req.as_of)
        current = compute.limit_in_force([l for l in records if l["ad_id"] == a["ad_variant_id"]], req.decision_deadline, "in_force_at_deadline")
        signed_format = creative_evidence.signed_image_format(current)
        paths = ((ds.ad(a["ad_variant_id"]) or {}).get("media_path") or "").splitlines()
        is_still = len(paths) == 1 and not paths[0].lower().endswith(".mp4")
        is_gallery = len(paths) > 1 and all(not p.lower().endswith(".mp4") for p in paths)
        if (signed_format == "single_image" and not is_still) or (signed_format == "full_gallery" and not is_gallery):
            issues.append(f"{cell} does not meet the current {signed_format} requirement in {current['limit_id']}.")
        for gate in m.get("additional_secondary", []):
            if gate["meets_limit"] is not True:
                issues.append(f"{cell} is funded without passing the separate required {gate['name']} check.")
        if compute.explicit_pending_deferral(req.question) and m["secondary"]["meets_limit"] is not True:
            issues.append(f"{cell} is funded although the request defers unsettled or unverified audit results.")
        if 'selected_option_ids' in alloc and m.get('booking_projection'):
            continue  # the fixed quote optimizer independently checks the current cap and projected guardrail scope
        if m["secondary"]["status"] == "confirmed" and m["secondary"]["meets_limit"] is False:
            issues.append(f"{a['ad_variant_id']}/{a['scope']['scope_id']} is funded but fails the secondary limit "
                          f"({m['secondary']['value']}% vs {req.secondary_operator} {req.secondary_limit_pct}%).")
        if m.get("secondary_scenario", {}).get("meets_limit_across_all_resolutions") is False:
            issues.append(f"{a['ad_variant_id']}/{a['scope']['scope_id']} is funded even though the fixed cohort's adverse resolution fails the secondary limit.")
        if m["primary"]["status"] in ("pending", "unavailable"):
            issues.append(f"{a['ad_variant_id']}/{a['scope']['scope_id']} is funded while its primary metric is {m['primary']['status']}; "
                          "fund it only if you state why that is acceptable, otherwise remove it.")
        if m["primary"]["status"] == "unavailable" and req.objective == "net_value":
            issues.append("net_value metric unavailable: supply value_per_outcome_usd from the request text for each ad.")
    visible = set()
    for e in json.loads(row["evidence_refs_json"]):
        sid = e["source_id"]
        if sid in (req.case_id, req.campaign_id):
            continue
        rec = ds.resolve(sid)
        if not rec:
            issues.append(f"Evidence {sid} does not exist; remove or correct it.")
            continue
        r = rec[0]
        when = r.get("reported_on") or r.get("delivery_date")
        if when and when > req.as_of:
            issues.append(f"Evidence {sid} is dated {when}, after the cutoff {req.as_of}; remove it.")
        visible.add(sid)
    scopes = {s["scope_id"] for s in ds.scopes(req.case_id)}
    for c in json.loads(row["comparisons_json"]):
        if c["status"] == "analyzed":
            cid = c.get("comparison_id")
            rows = ds.comparison(cid, req.as_of) if cid else []
            if not rows:
                issues.append(f"Analyzed comparison {cid} is not a completed comparison visible at the cutoff.")
            elif sorted(c["arms"]) != sorted({r["arm_id"] for r in rows}):
                issues.append(f"{cid}: arms must be the recorded arm ids {sorted({r['arm_id'] for r in rows})}.")
            if not c.get("finding"):
                issues.append(f"{cid}: finding is empty.")
        elif not c.get("decision_rule"):
            issues.append("A proposed comparison needs a decision_rule on the primary metric and the secondary limit.")
    for c in json.loads(row["creative_recommendations_json"]):
        ad = c.get("ad_variant_id")
        if ad is None:
            continue
        a = ds.ad(ad)
        if a is None or a["campaign_id"] != req.campaign_id:
            issues.append(f"Creative recommendation names {ad}, which is not an ad of this campaign.")
            continue
        vids = [m for m in (a["media_path"] or "").split("\n") if m.endswith(".mp4")]
        ts = _timestamps(c.get("reference") or "")
        if ts and not vids:
            issues.append(f"{ad} has no video but the reference cites a timestamp.")
        elif ts and vids:
            dur = media.video_duration_ms(str(ds.media_path(vids[0])))
            if max(ts) > dur + 100:
                issues.append(f"{ad}: timestamp {c['reference']} is beyond the {dur} ms video.")
    if not row["rationale"]:
        issues.append("The rationale is empty.")
    del scopes, visible
    return issues


TEST_WORDS = ("test", "experiment", "a/b", "variant", "trial", "pilot", "split")


def _rank_key(req: Request, m: dict):
    """Smaller is better. Mirrors the objective definitions in prompts/agent.md."""
    v, spend = m["primary"]["value"], max(m["spend_usd"] or 0, 1e-9)
    if req.objective == "cost_per_outcome":
        return v
    if req.objective == "net_value":
        return -(v / spend)
    return -((m["qualifying_outcomes"] or 0) / spend)


def sufficiency(ds: Dataset, req: Request, plan: dict, row: dict, details: dict) -> list[str]:
    """Decision-sufficiency review: is the evidence the plan rests on complete enough for the conclusion,
    and is every proposed test needed? These are questions for the model, not rules: it may keep its
    plan after answering them (the review is shown once per case). Nothing here changes the plan."""
    notes = []
    eligible = {s["scope_id"] for s in ds.scopes(req.case_id) if s["eligible"]}
    campaign = {a["ad_id"] for a in ds.campaign_ads(req.campaign_id) if a["ad_source"] == "campaign"}
    delivered = sorted({(d["ad_id"], d["scope_id"]) for d in ds.deliveries(req.case_id, req.as_of)
                        if d["scope_id"] in eligible and d["ad_id"] in campaign})
    considered = {(c["ad_id"], c["scope_id"]) for c in plan.get("metric_cells") or []}
    missed = [c for c in delivered if c not in considered]
    if missed:
        notes.append(f"Not evaluated before concluding: {', '.join(f'{a}/{s}' for a, s in missed)} delivered in eligible scopes. "
                     "Add them to metric_cells (and fund them if they are better) or say why they are irrelevant.")
    funded = {(a["ad_variant_id"], a["scope"]["scope_id"]): a["allocation_usd"] for a in json.loads(row["allocations_json"])}
    value_of = {(c["ad_id"], c["scope_id"]): c.get("value_per_outcome_usd") for c in plan.get("metric_cells") or []}
    cells = {c: compute.cell_metrics(ds, req, c[0], c[1], value_of.get(c)) for c in delivered}
    ok = {c: m for c, m in cells.items() if m["primary"]["status"] == "confirmed" and m["primary"]["value"] is not None
          and m["secondary"]["meets_limit"] is True}
    if funded and ok:
        worst = max((_rank_key(req, ok[c]) for c in funded if c in ok), default=None)
        better = [c for c, m in ok.items() if c not in funded and worst is not None and _rank_key(req, m) < worst - 1e-9]
        al = plan.get("allocation") or {}

        def can_take_money(c):
            """Would the cell get money if funded right after the funded cells that rank at least as well? This applies scope
            caps, ad limits in force, shared caps and the budget together, so a cap already used by better cells rules it out."""
            key = _rank_key(req, ok[c])
            ahead = [o for o in al.get("order") or [] if (o["ad_id"], o["scope_id"]) in funded
                     and (o["ad_id"], o["scope_id"]) in ok and _rank_key(req, ok[(o["ad_id"], o["scope_id"])]) <= key + 1e-9]
            order = [dict(o) for o in ahead] + [{"ad_id": c[0], "scope_id": c[1], "max_usd": None, "increment_usd": None}]
            res = compute.allocate(ds, req, order, al.get("shared_caps") or [], al.get("limit_policy") or "in_force_at_deadline")
            return next((r["allocation_usd"] for r in res["all_cells"] if (r["ad_id"], r["scope_id"]) == c), 0) > 0.005
        better = [c for c in better if can_take_money(c)]
        if better:
            notes.append(f"Confirmed cells that meet the limit and rank better on {req.objective} than a funded cell are unfunded: "
                         f"{', '.join(f'{a}/{s}' for a, s in better)}. Fund them first or state the constraint that rules them out.")
    unalloc = float(row["unallocated_budget_usd"])
    if unalloc > 0.005:
        own_caps = [r for r in details["allocation"]["all_cells"] if r.get("binding") == "requested_max" and r["allocation_usd"] > 0]
        if own_caps:
            notes.append(f"${unalloc:.2f} stays unallocated while your own max_usd binds on "
                         f"{', '.join(r['ad_id'] + '/' + r['scope_id'] for r in own_caps)}. Confirm the request or evidence supports that cap.")
    for c, m in cells.items():
        settle = [p["settles_on"] for p in m["pending"] if p.get("settles_on")]
        if settle and max(settle) <= req.decision_deadline and c not in funded:
            notes.append(f"{c[0]}/{c[1]}: pending results settle by {max(settle)}, before the decision deadline "
                         f"{req.decision_deadline}. Say whether money should wait for them.")
            break
    shown = {cid for cid in ds.comparisons_for([d["delivery_id"] for d in ds.deliveries(req.case_id, req.as_of)], req.as_of)}
    analyzed = {c.get("comparison_id") for c in json.loads(row["comparisons_json"]) if c["status"] == "analyzed"}
    if shown - analyzed:
        notes.append(f"Completed comparisons not analyzed: {', '.join(sorted(shown - analyzed))}. Analyze them or say why they do not bear on the decision.")
    proposed = [c for c in json.loads(row["comparisons_json"]) if c["status"] == "proposed"]
    ql = req.question.lower()
    # a causal question ("does X reduce Y?", "would moving X lift Y?", "whether X changes Y") asks what a test would answer
    asks_test = any(w in ql for w in TEST_WORDS) or bool(re.search(
        r"\b(does|do|did|would|will|could|can|whether)\b[^.?]{0,120}\b(reduce|increase|improve|lift|raise|lower|cut|change|affect|"
        r"drive|boost|hurt|help|matter|work better|perform)\w*", ql))
    if proposed and not asks_test and funded and len(ok) >= 2:
        notes.append("A test is proposed although the request does not ask for one and confirmed evidence already ranks the options. "
                     "Keep it only if its result could change which cell gets the money; otherwise drop it.")
    for c in proposed:
        if c.get("fits_budget") is False or c.get("fits_deadline") is False:
            notes.append("The proposed test does not fit the money or the date available; the rationale must say so and what to do instead.")
    return notes


def _timestamps(text: str) -> list[int]:
    """Video positions (mm:ss from the start) in a reference. A creative can also show clock times ("10:00 AM", a
    "11:10-11:15" pickup slot): those have an AM/PM suffix or ten minutes or more, and are not positions in a short ad."""
    return [int(m) * 60000 + int(s) * 1000 + (int((f + "00")[:3]) if f else 0)
            for m, s, f in re.findall(r"(?<![\d:])(0\d|\d):([0-5]\d)(?:\.(\d+))?(?!\d|:\d)(?!\s*[apAP]\.?[mM]\b)", text)]


def fallback_row(ds: Dataset, req: Request, reason: str) -> dict:
    """Used only when no verified model plan exists: recommend no spend and say why (honest, no guessing)."""
    return {"case_id": req.case_id, "allocations_json": "[]", "unallocated_budget_usd": _fmt(req.budget_usd),
            "decision_metrics_json": "[]", "creative_recommendations_json": "[]", "comparisons_json": "[]",
            "evidence_refs_json": _dumps([{"source_id": req.case_id, "detail": "Request; no verified plan was produced"}]),
            "rationale": f"No spend recommended: the agent did not produce a verified plan ({reason}). The full budget stays unallocated."}
