"""Arithmetic the agent delegates to code: cell metrics, comparison arms, allocation, test feasibility.

The model decides WHICH cells, reports, limits, value terms, increments and shared caps apply and in
what priority; these functions only do the arithmetic and report the binding constraint, so every
number in the output is reproducible from cited records.
"""
from __future__ import annotations

import datetime as dt
import math
import re
from decimal import Decimal

from .data import Dataset, Request

STATUSES = ("confirmed", "pending", "unavailable", "partial_window", "projected")


def _latest(rows: list[dict], key: str) -> dict[str, dict]:
    out = {}
    for r in rows:  # rows are ordered by reported_on ascending; later rows replace earlier ones
        out[r[key]] = r
    return out


# A report whose own definition says it is a dashboard/operational export counts something else (repeat submissions,
# pending checks); it never supersedes another report of the same delivery and event, however new it is.
EXPORT_REPORT = re.compile(r"\boperational\b|\bdashboard (?:export|placeholder)\b", re.I)
ZERO_LIVE_MISROUTES = re.compile(r"\b(?:require|must (?:have|show|record)|only if)\b[^.]{0,55}\b(?:zero|0) live[- ]mode misroutes?\b", re.I)


def authoritative(rows: list[dict]) -> dict:
    """rows: visible reports of one delivery and event, oldest first."""
    official = [r for r in rows if not EXPORT_REPORT.search(r.get("measurement_definition") or "")]
    return (official or rows)[-1]


def additional_secondary(ds, req, delivery_ids):
    """Keep independent funnel and safety snapshots separate from the request's primary guardrail."""
    rows = ds.secondary_history(delivery_ids, req.as_of)
    required_metric = "live_mode_misrouting_rate" if ZERO_LIVE_MISROUTES.search(req.question) else None
    metrics = {r["metric"] for r in rows}
    if required_metric:
        metrics.add(required_metric)
    result = []
    for metric in sorted(metrics - {req.secondary_metric}):
        reports = _latest([r for r in rows if r["metric"] == metric], "delivery_id")
        pending = any(r["numerator"] is None or r["denominator"] is None for r in reports.values())
        unavailable = not delivery_ids or len(reports) != len(delivery_ids)
        denominator = None if unavailable or pending else sum(r["denominator"] for r in reports.values())
        numerator = None if denominator is None else sum(r["numerator"] for r in reports.values())
        required = metric == required_metric
        result.append({"name": metric, "value": round(100 * numerator / denominator, 2) if denominator else None,
                       "unit": "percent", "status": "unavailable" if unavailable else "pending" if pending else
                       "confirmed" if denominator else "unavailable", "numerator": numerator, "denominator": denominator,
                       "operator": "<=" if required else None, "limit": 0 if required else None,
                       "meets_limit": (numerator == 0) if required and denominator else None, "required": required,
                       "source_ids": [reports[d]["report_id"] for d in delivery_ids if d in reports]})
    return result


def explicit_pending_deferral(question):
    return bool(re.search(r"\bif (?:the )?latest audit is pending,? defer\b|\buse (?:its|the) latest published snapshot even if reconciliation is pending\b",
                          question, re.I))


def cell_metrics(ds: Dataset, req: Request, ad_id: str, scope_id: str, value_per_outcome: float | None = None,
                 outcome_report_ids: list[str] | None = None) -> dict:
    """Pooled metrics for one ad x scope at the cutoff.

    Default report choice: for each delivery the latest visible report of the success event that is not a
    dashboard/operational export (and the latest of the secondary metric). `outcome_report_ids` lets the agent name a specific visible report for a delivery
    when it judges the latest one non-authoritative; the choice is recorded in `sources`.
    """
    dels = ds.deliveries_for(ad_id, scope_id, req.as_of)
    ids = [d["delivery_id"] for d in dels]
    hist = ds.outcome_history(ids, req.as_of, req.success_event)
    shist = ds.secondary_history(ids, req.as_of, req.secondary_metric)
    by_del = {}
    for r in hist:
        by_del.setdefault(r["delivery_id"], []).append(r)
    chosen = {d: authoritative(rows) for d, rows in by_del.items()}
    notes = [f"{rows[-1]['report_id']} is a newer dashboard/operational export; the default uses {chosen[d]['report_id']} "
             "(the export can explain demand but is not the qualifying count)"
             for d, rows in by_del.items() if chosen[d] is not rows[-1]]
    for rid in outcome_report_ids or []:
        match = next((r for rows in by_del.values() for r in rows if r["report_id"] == rid), None)
        if match is None:
            notes.append(f"{rid} is not a visible {req.success_event} report for this cell; ignored")
        else:
            chosen[match["delivery_id"]] = match
    sec = _latest(shist, "delivery_id")
    spend = round(sum(d["spend_usd"] for d in dels), 2)
    outcomes, pending, missing = 0, [], []
    for d in ids:
        r = chosen.get(d)
        if r is None:
            missing.append(d)
        elif r["count"] is None:
            pending.append({"delivery_id": d, "report_id": r["report_id"], "settles_on": r["settles_on"]})
        else:
            outcomes += r["count"]
    if not dels:
        p_status, p_value, q_out = "unavailable", None, None
    elif missing:
        p_status, p_value, q_out = "unavailable", None, None
    elif pending:
        p_status, p_value, q_out = "pending", None, None
    else:
        q_out = outcomes
        if req.objective == "cost_per_outcome":
            p_status, p_value = ("confirmed", round(spend / outcomes, 2)) if outcomes else ("unavailable", None)
        elif req.objective == "net_value":
            v = value_per_outcome if value_per_outcome is not None else req.outcome_value_usd
            if v is None:
                p_status, p_value = "unavailable", None
                notes.append("net_value needs a value per outcome: outcome_value_usd is blank; pass value_per_outcome from the request text")
            else:
                p_status, p_value = "confirmed", round(v * outcomes - spend, 2)
        else:
            p_status, p_value = "confirmed", outcomes
    num = den = 0
    s_pending, s_missing = [], []
    for d in ids:
        s = sec.get(d)
        if s is None:
            s_missing.append(d)
        elif s["numerator"] is None or s["denominator"] is None:
            s_pending.append({"delivery_id": d, "report_id": s["report_id"], "settles_on": s["settles_on"]})
        else:
            num += s["numerator"]
            den += s["denominator"]
    if not dels or s_missing or (not s_pending and den == 0):
        s_status, s_value, meets = "unavailable", None, None
    elif s_pending:
        s_status, s_value, meets = "pending", None, None
    else:
        rate = 100 * num / den
        s_value = round(rate, 2)
        s_status = "confirmed"
        meets = rate <= req.secondary_limit_pct + 1e-9 if req.secondary_operator == "<=" else rate >= req.secondary_limit_pct - 1e-9
    primary_name = req.objective
    return {
        "ad_id": ad_id, "scope_id": scope_id, "spend_usd": spend, "qualifying_outcomes": q_out,
        "primary": {"name": primary_name, "value": p_value, "unit": "USD" if req.objective != "max_confirmed_outcomes" else "count",
                    "status": p_status},
        "secondary": {"name": req.secondary_metric, "value": s_value, "unit": "percent", "status": s_status,
                      "numerator": num if s_status == "confirmed" else None, "denominator": den if s_status == "confirmed" else None,
                      "operator": req.secondary_operator, "limit": req.secondary_limit_pct, "meets_limit": meets},
        "additional_secondary": additional_secondary(ds, req, ids),
        "pending": pending, "secondary_pending": s_pending,
        "sources": {"deliveries": ids, "outcome_reports": [chosen[d]["report_id"] for d in ids if d in chosen],
                    "secondary_reports": [sec[d]["report_id"] for d in ids if d in sec],
                    "measurement_notes": sorted({chosen[d]["measurement_definition"] for d in ids if d in chosen
                                                 and chosen[d]["measurement_definition"]})},
        "notes": notes,
    }


def comparison_arms(ds: Dataset, req: Request, comparison_id: str) -> dict:
    from .creative_evidence import compare_payloads

    rows = ds.comparison(comparison_id, req.as_of)
    case_deliveries = {d["delivery_id"]: d for d in ds.deliveries(req.case_id, req.as_of)}
    if not rows or any(r["delivery_id"] not in case_deliveries for r in rows):
        return {"comparison_id": comparison_id, "error": "not a completed comparison of the visible case deliveries"}
    design = compare_payloads(ds, req, rows, case_deliveries)
    arms = {}
    seen = set()
    for r in rows:
        d = case_deliveries[r["delivery_id"]]
        key = (r['arm_id'], r['delivery_id'])
        if key in seen:
            continue
        seen.add(key)
        a = arms.setdefault(r["arm_id"], {"arm_id": r["arm_id"], "deliveries": [], "ads": set(), "scopes": set()})
        a["deliveries"].append(r["delivery_id"])
        a["ads"].add(d["ad_id"])
        a["scopes"].add(d["scope_id"])
    out = []
    for a in arms.values():
        hist = ds.outcome_history(a["deliveries"], req.as_of, req.success_event)
        shist = ds.secondary_history(a["deliveries"], req.as_of, req.secondary_metric)
        per_delivery = {}
        for row in hist:
            per_delivery.setdefault(row["delivery_id"], []).append(row)
        lo = {d: authoritative(rows) for d, rows in per_delivery.items()}
        ls = _latest(shist, "delivery_id")
        spend = round(sum(case_deliveries[d]["spend_usd"] for d in a["deliveries"]), 2)
        pend = [d for d in a["deliveries"] if d not in lo or lo[d]["count"] is None]
        outs = sum(lo[d]["count"] for d in a["deliveries"] if d in lo and lo[d]["count"] is not None)
        usable = [ls[d] for d in a["deliveries"] if d in ls and ls[d]["numerator"] is not None and ls[d]["denominator"] is not None]
        spend_pend = [d for d in a["deliveries"] if d not in ls or ls[d] not in usable]
        num = sum(s["numerator"] for s in usable)
        den = sum(s["denominator"] for s in usable)
        rate = 100 * num / den if den and not spend_pend else None
        sec = round(rate, 2) if rate is not None else None
        meets = None if rate is None else (rate <= req.secondary_limit_pct + 1e-9 if req.secondary_operator == "<=" else rate >= req.secondary_limit_pct - 1e-9)
        p_status = "unavailable" if any(d not in lo for d in pend) else "pending" if pend else "confirmed"
        s_status = "unavailable" if any(d not in ls for d in spend_pend) else "pending" if spend_pend else "confirmed" if den else "unavailable"
        pooling = design["multi_delivery_pooling"] if len(a["deliveries"]) > 1 else "single_delivery"
        poolable = pooling in ("single_delivery", "supported_by_recorded_audit")
        result = {"arm_id": a["arm_id"], "deliveries": a["deliveries"], "ads": sorted(a["ads"]), "scopes": sorted(a["scopes"]),
                    "spend_usd": spend, "qualifying_outcomes": None if pend else outs,
                    "cost_per_outcome": round(spend / outs, 2) if outs and not pend else None,
                    "outcome_count_status": p_status, "secondary_status": s_status, "secondary_pending_deliveries": spend_pend,
                    "secondary_value_pct": sec, "secondary_numerator": num if not spend_pend else None,
                    "secondary_denominator": den if not spend_pend else None, "meets_limit": meets,
                    "pending_deliveries": pend, "outcome_reports": [lo[d]["report_id"] for d in a["deliveries"] if d in lo],
                    "secondary_reports": [ls[d]["report_id"] for d in a["deliveries"] if d in ls]}
        if len(a["deliveries"]) > 1:
            blocks = []
            for did in a["deliveries"]:
                primary, secondary = lo.get(did, {}), ls.get(did, {})
                n, count = secondary.get("numerator"), secondary.get("denominator")
                blocks.append({"delivery_id": did, "spend_usd": case_deliveries[did]["spend_usd"],
                               "reported_outcomes": primary.get("count"), "outcome_report_id": primary.get("report_id"),
                               "secondary_report_id": secondary.get("report_id"), "secondary_numerator": n, "secondary_denominator": count,
                               "secondary_value_pct": round(100 * n / count, 2) if n is not None and count else None})
            result.update(pooling_status=pooling, delivery_results=blocks)
            if not poolable:
                result.update(qualifying_outcomes=None, cost_per_outcome=None, outcome_count_status="unavailable",
                              secondary_status="unavailable", secondary_value_pct=None, secondary_numerator=None,
                              secondary_denominator=None, meets_limit=None)
        out.append(result)
    r0 = rows[0]
    scope_fields = ("audience", "language", "platform", "channel", "device", "os", "age_band", "region")
    scope_settings = [{k: scope[k] for k in ("scope_id", *scope_fields)}
                      for sid in sorted({s for a in out for s in a["scopes"]}) if (scope := ds.scope(sid))]
    return {"comparison_id": comparison_id, "reported_on": r0["reported_on"], "assignment_method": r0["assignment_method"],
            "changed_element": r0["changed_element"], "held_fixed": r0["held_fixed"], "arms": out, "scope_settings": scope_settings,
            "reconstruction": design}


def limit_in_force(limits: list[dict], deadline: str, policy: str) -> dict | None:
    """limits: visible versions for one cell. Policies (the model chooses; the default is the documented assumption):
    in_force_at_deadline - latest version with effective_on <= decision_deadline (default)
    latest_visible       - most recently reported version regardless of effective date
    strictest_visible    - lowest max_spend_usd among visible versions"""
    if not limits:
        return None
    if policy == "latest_visible":
        return sorted(limits, key=lambda r: (r["reported_on"], r["limit_id"]))[-1]
    if policy == "strictest_visible":
        return min(limits, key=lambda r: (r["max_spend_usd"] if r["max_spend_usd"] is not None else math.inf))
    eff = [r for r in limits if r["effective_on"] <= deadline]
    return sorted(eff, key=lambda r: (r["effective_on"], r["reported_on"], r["limit_id"]))[-1] if eff else None


def allocate(ds: Dataset, req: Request, order: list[dict], shared_caps: list[dict] | None = None,
             limit_policy: str = "in_force_at_deadline") -> dict:
    """Fill cells in the model's priority order. Each cell gets
       min(budget left, scope cap left, ad limit in force, the model's own max_usd, shared caps left),
    rounded down to the cell's increment (indivisible bookings) and to cents."""
    scopes = {s["scope_id"]: s for s in ds.scopes(req.case_id)}
    ads = {a["ad_id"]: a for a in ds.campaign_ads(req.campaign_id)}
    lims = ds.limits(list(scopes), req.as_of)
    left = round(req.budget_usd, 2)
    scope_used: dict[str, float] = {}
    shared = [{"scope_ids": set(c.get("scope_ids") or []), "max_usd": float(c["max_usd"]), "used": 0.0, "label": c.get("source")}
              for c in (shared_caps or [])]
    rows, problems = [], []
    for item in order:
        ad, sc = item.get("ad_id"), item.get("scope_id")
        s, a = scopes.get(sc), ads.get(ad)
        why = None
        if s is None:
            why = "scope is not a client scope of this case"
        elif not s["eligible"]:
            why = "scope is not eligible"
        elif a is None or a["ad_source"] != "campaign":
            why = "ad is not a campaign ad of this campaign"
        elif not ds.deliveries_for(ad, sc, req.as_of):
            why = "this ad has no delivery in this scope by the cutoff (no evidence for the cell)"
        if why:
            problems.append({"ad_id": ad, "scope_id": sc, "problem": why})
            rows.append({"ad_id": ad, "scope_id": sc, "allocation_usd": 0.0, "binding": why})
            continue
        bounds = {"budget_left": left}
        if s["max_spend_usd"] is not None:
            bounds["scope_cap_left"] = round(s["max_spend_usd"] - scope_used.get(sc, 0.0), 2)
        cell_lims = [r for r in lims if r["scope_id"] == sc and r["ad_id"] == ad]
        lim = limit_in_force(cell_lims, req.decision_deadline, limit_policy)
        if lim is not None and lim["max_spend_usd"] is not None:
            already = sum(r["allocation_usd"] for r in rows if r["ad_id"] == ad and r["scope_id"] == sc)
            bounds[f"ad_limit {lim['limit_id']}"] = round(lim["max_spend_usd"] - already, 2)
        if cell_lims and lim is None:
            bounds["no_limit_in_force_yet"] = 0.0
        if item.get("max_usd") is not None:
            bounds["requested_max"] = float(item["max_usd"])
        for g in shared:
            if sc in g["scope_ids"]:
                bounds[f"shared_cap {g['label'] or sorted(g['scope_ids'])}"] = round(g["max_usd"] - g["used"], 2)
        binding = min(bounds, key=bounds.get)
        amt = max(0.0, bounds[binding])
        inc = item.get("increment_usd")
        if inc:
            amt = math.floor(amt / float(inc) + 1e-9) * float(inc)
        amt = math.floor(amt * 100 + 1e-6) / 100
        left = round(left - amt, 2)
        scope_used[sc] = scope_used.get(sc, 0.0) + amt
        for g in shared:
            if sc in g["scope_ids"]:
                g["used"] += amt
        future = [r["limit_id"] for r in cell_lims if r["effective_on"] > req.decision_deadline]
        rows.append({"ad_id": ad, "scope_id": sc, "allocation_usd": amt, "binding": binding,
                     "limit_id": lim["limit_id"] if lim else None, "future_limits_not_applied": future, "increment_usd": inc})
    funded = [r for r in rows if r["allocation_usd"] > 0]
    return {"allocations": funded, "all_cells": rows, "unallocated_budget_usd": round(req.budget_usd - sum(r["allocation_usd"] for r in funded), 2),
            "limit_policy": limit_policy, "problems": problems}


def test_feasibility(arm_media_usd: list[float], one_time_fees_usd: float, available_usd: float, start_date: str,
                     delivery_days: int | None = None, review_days: int | None = None, use_by_date: str | None = None) -> dict:
    if len(arm_media_usd) < 2 or any(not math.isfinite(x) or x < 0 for x in [*arm_media_usd, one_time_fees_usd, available_usd]):
        raise ValueError("supply nonnegative costs for at least two test arms, fees, and the remaining budget")
    if any(days is not None and days < 0 for days in (delivery_days, review_days)):
        raise ValueError("delivery and review days must be nonnegative")
    est = round(sum(arm_media_usd) + (one_time_fees_usd or 0), 2)
    out = {"estimated_cost_usd": est, "available_for_test_usd": round(available_usd, 2), "fits_budget": est <= available_usd + 1e-9}
    if use_by_date:
        if delivery_days is None or review_days is None:
            return {**out, "fits_deadline": None, "result_ready_on": None, "timing_basis": "Delivery and review times are both required."}
        days = (delivery_days or 0) + (review_days or 0)
        ready = dt.date.fromisoformat(start_date) + dt.timedelta(days=days)
        out.update(fits_deadline=ready <= dt.date.fromisoformat(use_by_date), result_ready_on=ready.isoformat(),
                   timing_basis=f"start {start_date} + {delivery_days or 0} delivery days + {review_days or 0} review days")
    return out


def peer_context(ds: Dataset, req: Request, client_delivery_id: str, peer_delivery_id: str) -> dict:
    visible_case = {d["delivery_id"]: d for d in ds.deliveries(req.case_id, req.as_of)}
    client = visible_case.get(client_delivery_id)
    peer = next((d for d in ds.peer_deliveries(req.campaign_id, req.as_of) if d["delivery_id"] == peer_delivery_id), None)
    if peer is None and peer_delivery_id in re.findall(r"\bdelivery_\d+\b", req.question):
        peer = visible_case.get(peer_delivery_id)
    if not client or not peer:
        raise ValueError("provide a visible case delivery and a visible peer or named in-case reference extract")
    if client_delivery_id == peer_delivery_id:
        raise ValueError("use two separate deliveries for a benchmark comparison")

    audience_fields = ("audience", "country", "region", "language", "age_band", "device", "os", "platform", "channel")

    def evidence(delivery):
        sid = delivery["scope_id"]
        scope = ds.scope(sid)
        ids = [delivery["delivery_id"]]
        return {"delivery_id": ids[0], "ad_id": delivery["ad_id"], "scope_id": sid, "delivery_date": delivery["delivery_date"],
                "ad_source": ds.ad(delivery["ad_id"])["ad_source"],
                "audience_settings": {k: scope[k] for k in audience_fields},
                "outcome_reports": [r for r in ds.outcome_history(ids, req.as_of) if r["stage"] not in {"start", "engagement"}],
                "secondary_reports": ds.secondary_history(ids, req.as_of, req.secondary_metric)}

    left, right = evidence(client), evidence(peer)
    same_event = [r for r in right["outcome_reports"] if r["event"] == req.success_event]
    differences = {k: [left["audience_settings"][k], right["audience_settings"][k]] for k in audience_fields
                   if left["audience_settings"][k] != right["audience_settings"][k]}
    unknowns = [k for k in audience_fields if left["audience_settings"][k] is None or right["audience_settings"][k] is None]

    def latest_window(side):
        reports = side["secondary_reports"]
        return reports[-1]["window_days"] if reports else None

    windows = [latest_window(side) for side in (left, right)]
    brief = (ds.brief(req.campaign_id) or {}).get('text', '')

    def timing_sources(side):
        records = []
        for report in side['outcome_reports']:
            definition = report.get('measurement_definition') or ''
            match = re.search(r'\b(\d{4}-\d\d-\d\d)\s*(?:through|to|–|—)\s*(\d{4}-\d\d-\d\d)\b', definition, re.I)
            records.append({'report_id': report['report_id'], 'event': report['event'], 'stage': report['stage'],
                            'reported_window': list(match.groups()) if match else None,
                            'attribution_text': definition if re.search(r'attribut|within|after .{0,25}click|return window', definition, re.I) else None,
                            'partial_or_provisional': bool(re.search(r'\b(?:partial|incomplete|provisional)\b', definition, re.I))})
        return records

    lhs, rhs = timing_sources(left), timing_sources(right)
    aligned = [{'event': a['event'], 'client_report_id': a['report_id'], 'peer_report_id': b['report_id'],
                'same_dates': a['reported_window'] == b['reported_window'],
                'partial_on_either_side': a['partial_or_provisional'] or b['partial_or_provisional']}
               for a in lhs for b in rhs if a['event'] == b['event'] and a['reported_window'] and b['reported_window']]
    return {"client_objective": req.objective, "client_success_event": req.success_event,
            "client": left, "peer": right, "same_recorded_outcome_event": bool(same_event),
            "audience_and_delivery_differences": differences, "audience_and_delivery_unknowns": unknowns,
            "secondary_metric": req.secondary_metric, "secondary_window_days_client_peer": windows,
            "secondary_window_comparison": "unknown" if None in windows else "equal" if windows[0] == windows[1] else "different",
            'client_brief_attribution_lines': [line.strip() for line in brief.splitlines()
                                               if re.search(r'\b(?:attribut\w*|qualifying outcome|primary metric)\b', line, re.I)][:7],
            'timing_and_attribution_sources': {'client': lhs, 'reference': rhs, 'same_report_event_windows': aligned},
            "benchmark_decision": "Review the outcome definitions, audience differences, delivery dates and review windows. "
                                  "Matching an event label or report lag alone does not establish comparability."}


def forecast_cell(ds: Dataset, req: Request, cell: dict, planned_spend_usd: float, confidence: float) -> dict:
    from scipy.stats import chi2, norm

    if not math.isfinite(planned_spend_usd) or planned_spend_usd < 0 or not 0 < confidence < 1:
        raise ValueError("supply a nonnegative finite spend and confidence strictly between 0 and 1")
    metrics = cell_metrics(ds, req, cell["ad_id"], cell["scope_id"], cell.get("value_per_outcome_usd"), cell.get("outcome_report_ids"))
    historical_spend, count = metrics["spend_usd"], metrics["qualifying_outcomes"]
    notes = " ".join(metrics["sources"]["measurement_notes"])
    partial = re.search(r"\bpartial\b|incomplete (?:window|day)|\bprovisional\b|open review", notes, re.I)
    response = {"ad_id": cell["ad_id"], "scope_id": cell["scope_id"], "planned_spend_usd": planned_spend_usd,
                "confidence": confidence, "sources": metrics["sources"],
                "assumptions": ["Eligible future delivery has comparable audience, offer, placement, season and spend efficiency.",
                                "Outcome counts are independent Poisson observations per dollar. Secondary observations are independent Bernoulli trials."],
                "revisit_when": ["Settlement, eligibility, or the applicable spend cap changes.",
                                 "The updated primary ranking changes or the secondary limit is no longer supported."],
                "outcomes": None, "primary": None, "secondary": None}
    if count is None or count < 0 or historical_spend <= 0 or partial:
        return {**response, "status": "insufficient_settled_primary_evidence"}
    alpha = (1 - confidence) / 2
    low_count = chi2.ppf(alpha, 2 * count) / 2 if count else 0
    high_count = chi2.ppf(1 - alpha, 2 * (count + 1)) / 2
    scale = planned_spend_usd / historical_spend

    def interval(point, low, high, method):
        return {"estimate": round(float(point), 4) if point is not None else None,
                "lower": round(float(low), 4) if low is not None else None,
                "upper": round(float(high), 4) if high is not None else None, "method": method}

    response.update(status="projected", outcomes=interval(count * scale, low_count * scale, high_count * scale,
                                                         "Garwood interval for expected outcomes, not predictive realized volume"))
    if req.objective == "cost_per_outcome" and planned_spend_usd:
        response["primary"] = interval(historical_spend / count if count else None, historical_spend / high_count,
                                       historical_spend / low_count if low_count else None, "reciprocal of outcome-rate interval")
    elif req.objective == "net_value":
        value = cell.get("value_per_outcome_usd")
        value = req.outcome_value_usd if value is None else value
        if value is not None:
            bounds = sorted(value * v * scale - planned_spend_usd for v in (low_count, high_count))
            response["primary"] = interval(value * count * scale - planned_spend_usd, *bounds, "projected net value")
    elif req.objective == "max_confirmed_outcomes":
        response["primary"] = response["outcomes"]
    sec = metrics["secondary"]
    num, den = sec["numerator"], sec["denominator"]
    if sec["status"] == "confirmed" and den and 0 <= num <= den:
        z = norm.ppf(1 - alpha)
        rate = num / den
        denom = 1 + z * z / den
        midpoint = (rate + z * z / (2 * den)) / denom
        radius = z * math.sqrt(rate * (1 - rate) / den + z * z / (4 * den * den)) / denom
        low, high = 100 * max(0, midpoint - radius), 100 * min(1, midpoint + radius)
        supported = high <= sec["limit"] if sec["operator"] == "<=" else low >= sec["limit"]
        response["secondary"] = {**interval(100 * rate, low, high, "Wilson interval for secondary rate"),
                                 "limit": sec["limit"], "operator": sec["operator"], "interval_supports_limit": bool(supported)}
    return response


def unresolved_secondary(req: Request, reviewed: int, observed_events: int, fixed_cohort: int) -> dict:
    """Exact identification bounds when each unresolved participant can add at most one event."""
    if not 0 <= observed_events <= reviewed <= fixed_cohort or fixed_cohort <= 0:
        raise ValueError("require 0 <= events <= reviewed <= fixed cohort, with a positive cohort size")
    unresolved = fixed_cohort - reviewed
    low, high = (Decimal(100) * count / fixed_cohort for count in (observed_events, observed_events + unresolved))
    event_threshold = Decimal(str(req.secondary_limit_pct)) * fixed_cohort / 100
    upper_limit = req.secondary_operator == "<="
    return {"metric": req.secondary_metric, "operator": req.secondary_operator, "limit_pct": req.secondary_limit_pct,
            "observed_events": observed_events, "reviewed": reviewed, "unresolved": unresolved, "fixed_cohort": fixed_cohort,
            "lower_rate_pct": float(low), "upper_rate_pct": float(high),
            "meets_limit_across_all_resolutions": (high <= req.secondary_limit_pct if upper_limit else low >= req.secondary_limit_pct),
            "max_additional_events_for_upper_limit": math.floor(event_threshold) - observed_events if upper_limit else None,
            "min_additional_events_for_lower_limit": max(0, math.ceil(event_threshold) - observed_events) if not upper_limit else None,
            "assumptions": "Fixed denominator. Each unresolved member adds zero or one event. Check the underlying audit separately."}


def test_inventory(arms: list[dict], fees_usd: float, start_on: str, review_days: int | None,
                   use_by: str | None, remaining: float, total_media_usd: float | None = None) -> dict:
    """Parallel arm delivery, followed by the requested review window for the slower arm."""
    if len(arms) < 2:
        raise ValueError("provide inventory for both arms")
    durations, costs, inventory = [], [], []
    for arm in arms:
        n, daily = arm["participants"], arm["participants_per_day"]
        per_person, fixed_arm_cost = arm.get("media_usd_per_participant"), arm.get("fixed_media_usd")
        available = arm.get("available_participants")
        if n <= 0 or daily <= 0 or (available is not None and available < 0):
            raise ValueError("participants and daily capacity must be positive, and available participants nonnegative")
        if total_media_usd is None and (per_person is None) == (fixed_arm_cost is None):
            raise ValueError("supply either a per-person price or a fixed arm price for each arm, or a single slot price")
        if total_media_usd is not None and (per_person is not None or fixed_arm_cost is not None):
            raise ValueError("a total slot price cannot be combined with per-arm media prices")
        durations.append((n + daily - 1) // daily)
        costs.append(round(n * per_person, 2) if per_person is not None else fixed_arm_cost)
        inventory.append(None if available is None else available >= n)
    price_components = costs if total_media_usd is None else [total_media_usd, *([0] * (len(arms) - 1))]
    return {**test_feasibility(price_components, fees_usd, remaining, start_on, max(durations), review_days, use_by),
            "arms": [{**arm, "delivery_days": days, "media_usd": cost, "fits_participants": fits}
                     for arm, days, cost, fits in zip(arms, durations, costs, inventory)],
            "total_media_usd": total_media_usd if total_media_usd is not None else sum(costs),
            "fits_participants": False if False in inventory else None if None in inventory else True,
            "one_time_fees_usd": fees_usd, "participants_total": sum(arm["participants"] for arm in arms),
            "start_date": start_on, "delivery_days": max(durations), "review_days": review_days, "use_by_date": use_by}
