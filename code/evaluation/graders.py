"""Deterministic graders: contract, evidence, reasoning (numbers) and decision (constraints).

Independent of the agent: this module has its own SQL and arithmetic and imports nothing from
code/campaign/, so a defect in the agent's metric or allocation code cannot hide itself here.

Every check yields a Finding with a stable `code`, a dimension (contract | evidence | reasoning |
decision), a severity (fail | warn | info) and the records involved. Checks that depend on a rule the
official materials leave open carry `assumption=` so a human can see why they fired.
Numerical tolerance: |a-b| <= 0.011 or <= 0.5% of |b| (the worked samples round to 2 dp).
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
import threading
from dataclasses import asdict, dataclass, field
from functools import lru_cache
from pathlib import Path

HEADER = ["case_id", "allocations_json", "unallocated_budget_usd", "decision_metrics_json", "creative_recommendations_json",
          "comparisons_json", "evidence_refs_json", "rationale"]
JSON_COLS = [c for c in HEADER if c.endswith("_json")]
STATUSES = {"confirmed", "pending", "unavailable", "partial_window", "projected"}
DBS = ("ab_tests", "ad_limits", "ads", "case_scopes", "delivery_report", "outcome_reports", "secondary_reports",
       "video_segment_metrics")


@dataclass
class Finding:
    code: str
    dimension: str
    severity: str
    message: str
    refs: list = field(default_factory=list)
    assumption: str | None = None

    def as_dict(self):
        return {k: v for k, v in asdict(self).items() if v not in (None, [])}


def close(a, b) -> bool:
    if a is None or b is None:
        return a is None and b is None
    try:
        a, b = float(a), float(b)
    except (TypeError, ValueError):
        return False
    return abs(a - b) <= 0.011 or abs(a - b) <= 0.005 * abs(b)


class Evidence:
    """Read-only, independent view of the dataset for grading."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self._local = threading.local()

    def _c(self):
        c = getattr(self._local, "c", None)
        if c is None:
            c = sqlite3.connect("file::memory:?mode=memory", uri=True, check_same_thread=False)
            for n in DBS:
                c.execute(f"ATTACH DATABASE ? AS {n}", ("file:" + (self.root / f"{n}.sqlite").as_posix() + "?mode=ro&immutable=1",))
            c.execute("PRAGMA query_only=ON")
            c.row_factory = sqlite3.Row
            self._local.c = c
        return c

    def q(self, sql, args=()):
        return [dict(r) for r in self._c().execute(sql, args)]

    def one(self, sql, args=()):
        r = self.q(sql, args)
        return r[0] if r else None

    def outcome_report(self, delivery_id: str, event: str, as_of: str) -> dict | None:
        """The report that governs a delivery's qualifying count at the cutoff: the latest visible one, except that a
        report defined as a dashboard or operational export never supersedes a report that is not one."""
        rows = self.q("SELECT * FROM outcome_reports.outcome_reports WHERE delivery_id=? AND event=? AND reported_on<=? "
                      "ORDER BY reported_on, report_id", (delivery_id, event, as_of))
        if not rows:
            return None
        official = [r for r in rows if not any(w in (r["measurement_definition"] or "").lower()
                                               for w in ("operational dashboard", "dashboard export", "dashboard placeholder"))]
        return (official or rows)[-1]

    # cell-level recomputation (rules E1-E6, research/december26/SCHEMA.md §3)
    def cell(self, req: dict, ad_id: str, scope_id: str, value_per_outcome: float | None = None) -> dict:
        asof = req["as_of"]
        dels = self.q("SELECT * FROM delivery_report.delivery_report WHERE ad_id=? AND scope_id=? AND delivery_date<=?",
                      (ad_id, scope_id, asof))
        spend = round(sum(d["spend_usd"] for d in dels), 2)
        outs, pending, missing, reports = 0, False, False, []
        num = den = 0
        sec_pending = sec_missing = False
        sec_reports = []
        for d in dels:
            o = self.outcome_report(d["delivery_id"], req["success_event"], asof)
            if o is None:
                missing = True
            elif o["count"] is None:
                pending = True
                reports.append(o)
            else:
                outs += o["count"]
                reports.append(o)
            s = self.one("SELECT * FROM secondary_reports.secondary_reports WHERE delivery_id=? AND metric=? AND reported_on<=? "
                         "ORDER BY reported_on DESC LIMIT 1", (d["delivery_id"], req["secondary_metric"], asof))
            if s is None:
                sec_missing = True
            elif s["numerator"] is None or s["denominator"] is None:
                sec_pending = True
                sec_reports.append(s)
            else:
                num += s["numerator"]
                den += s["denominator"]
                sec_reports.append(s)
        out = {"deliveries": [d["delivery_id"] for d in dels], "spend": spend, "reports": reports, "sec_reports": sec_reports}
        if not dels or missing:
            out.update(p_status="unavailable", p_value=None, outcomes=None)
        elif pending:
            out.update(p_status="pending", p_value=None, outcomes=None)
        else:
            out["outcomes"] = outs
            obj = req["objective"]
            if obj == "cost_per_outcome":
                out.update(p_status="confirmed" if outs else "unavailable", p_value=round(spend / outs, 2) if outs else None)
            elif obj == "net_value":
                v = value_per_outcome if value_per_outcome is not None else _num(req.get("outcome_value_usd"))
                out.update(p_status="confirmed" if v is not None else "unknown",
                           p_value=round(v * outs - spend, 2) if v is not None else None)
            else:
                out.update(p_status="confirmed", p_value=outs)
        if not dels or sec_missing:
            out.update(s_status="unavailable", s_value=None, meets=None)
        elif sec_pending:
            out.update(s_status="pending", s_value=None, meets=None)
        elif den == 0:
            out.update(s_status="unavailable", s_value=None, meets=None)
        else:
            rate = 100 * num / den
            v = round(rate, 2)
            lim = float(req["secondary_limit_pct"])
            meets = rate <= lim + 1e-9 if req["secondary_operator"] == "<=" else rate >= lim - 1e-9
            out.update(s_status="confirmed", s_value=v, meets=meets, num=num, den=den)
        return out

    def video_duration_ms(self, rel: str) -> int | None:
        return _duration(str(self.root / rel))


@lru_cache(maxsize=256)
def _duration(path: str) -> int | None:
    try:
        import av

        with av.open(path) as original:
            if original.duration is not None:
                return round(original.duration / 1000)
    except Exception:
        pass
    return None


def _num(v):
    try:
        return float(v) if v not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _finite_number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def _cell_key(row):
    scope = row.get("scope")
    return row.get("ad_variant_id"), scope.get("scope_id") if isinstance(scope, dict) else None


# a position in a short ad: under ten minutes and not a clock time shown on screen ("10:00 AM", an "11:10" pickup slot)
TS = re.compile(r"(?<![\d:])(0\d|\d):([0-5]\d)(?:\.(\d+))?(?!\d|:\d)(?!\s*[apAP]\.?[mM]\b)")


def timestamps_ms(text: str) -> list[int]:
    out = []
    for m, s, frac in TS.findall(text or ""):
        out.append(int(m) * 60000 + int(s) * 1000 + (int((frac + "00")[:3]) if frac else 0))
    return out


# ---------------------------------------------------------------------------------------------------
def parse_row(row: dict) -> tuple[dict, list[Finding]]:
    """Parse the JSON cells of one output row. Returns parsed values and contract findings."""
    f, parsed = [], {"case_id": row.get("case_id"), "rationale": row.get("rationale", "")}
    for col in JSON_COLS:
        raw = row.get(col)
        try:
            v = json.loads(raw) if raw not in (None, "") else None
        except json.JSONDecodeError as e:
            f.append(Finding("json_invalid", "contract", "fail", f"{col}: {e}"))
            v = None
        if v is None or not isinstance(v, list) or not all(isinstance(x, dict) for x in v):
            if not any(x.code == "json_invalid" and col in x.message for x in f):
                f.append(Finding("json_not_array_of_objects", "contract", "fail", f"{col} must be an array of objects"))
            v = []
        parsed[col] = v
    try:
        parsed["unallocated"] = float(row.get("unallocated_budget_usd"))
        if not math.isfinite(parsed["unallocated"]):
            raise ValueError
    except (TypeError, ValueError):
        f.append(Finding("unallocated_not_number", "contract", "fail", "unallocated_budget_usd is not a number"))
        parsed["unallocated"] = None
    if not (row.get("rationale") or "").strip():
        f.append(Finding("rationale_empty", "contract", "fail", "rationale is empty"))
    if not isinstance(parsed["case_id"], str) or not parsed["case_id"].strip():
        f.append(Finding("case_id_missing", "contract", "fail", "case_id is required"))
    return parsed, f


def check_contract(p: dict) -> list[Finding]:
    f = []
    funded, measured = set(), set()
    for a in p["allocations_json"]:
        key = _cell_key(a)
        if not all(isinstance(part, str) and part for part in key) or not _finite_number(a.get("allocation_usd")):
            f.append(Finding("allocation_shape", "contract", "fail", f"allocation needs ad_variant_id, scope.scope_id, numeric allocation_usd: {a}"))
        elif a["allocation_usd"] <= 0:
            f.append(Finding("allocation_nonpositive", "contract", "fail", f"allocation_usd must be > 0: {a}"))
        else:
            funded.add(key)
    for m in p["decision_metrics_json"]:
        key = _cell_key(m)
        if not all(isinstance(part, str) and part for part in key):
            f.append(Finding("metric_shape", "contract", "fail", "decision metric needs ad_variant_id and scope.scope_id"))
            continue
        if key in measured:
            f.append(Finding("metric_cell_duplicate", "contract", "fail", f"decision metrics repeat {key}", list(key)))
        measured.add(key)
        for part in ("primary", "secondary"):
            x = m.get(part)
            if not isinstance(x, dict) or not all(k in x for k in ("name", "value", "unit", "status")):
                f.append(Finding("metric_shape", "contract", "fail", f"{m['ad_variant_id']}/{m['scope']['scope_id']} {part} needs name, value, unit, status"))
                continue
            if not isinstance(x["status"], str) or x["status"] not in STATUSES:
                f.append(Finding("metric_status_enum", "contract", "fail", f"{part} status {x['status']!r} not in {sorted(STATUSES)}"))
            if x["value"] is not None and not _finite_number(x["value"]):
                f.append(Finding("metric_not_number", "contract", "fail", f"{part} metric values must be finite numbers or null"))
            if x["status"] == "confirmed" and x["value"] is None:
                f.append(Finding("confirmed_without_value", "contract", "fail", f"{m['ad_variant_id']} {part} confirmed but value is null"))
        sec = m.get("secondary") or {}
        if isinstance(sec, dict) and not all(k in sec for k in ("operator", "limit", "meets_limit")):
            f.append(Finding("secondary_limit_keys", "contract", "fail", f"{m['ad_variant_id']} secondary needs operator, limit, meets_limit"))
        elif isinstance(sec, dict) and sec.get("meets_limit") is not None and type(sec["meets_limit"]) is not bool:
            f.append(Finding("meets_limit_type", "contract", "fail", "meets_limit must be true, false or null"))
    for ad, scope in sorted(funded - measured):
        f.append(Finding("funded_cell_metrics_missing", "contract", "fail", f"{ad}/{scope} has funding without decision metrics", [ad, scope]))
    for c in p["creative_recommendations_json"]:
        if "ad_variant_id" not in c or not isinstance(c.get("element"), str) or not isinstance(c.get("proposed_change"), str):
            f.append(Finding("creative_shape", "contract", "fail", f"creative recommendation needs ad_variant_id, element, proposed_change: {str(c)[:120]}"))
    for c in p["comparisons_json"]:
        st = c.get("status")
        if st not in ("analyzed", "proposed"):
            f.append(Finding("comparison_status", "contract", "fail", f"comparison status {st!r}"))
            continue
        for k in ("arms", "varied", "held_fixed"):
            if not isinstance(c.get(k), list) or not all(isinstance(s, str) for s in c[k]):
                f.append(Finding("comparison_lists", "contract", "fail", f"{k} must be a list of strings"))
        if st == "analyzed" and (not isinstance(c.get("comparison_id"), str) or not c.get("finding")):
            f.append(Finding("analyzed_shape", "contract", "fail", "analyzed comparison needs comparison_id and finding"))
        if st == "proposed" and (c.get("comparison_id") is not None or not c.get("decision_rule")):
            f.append(Finding("proposed_shape", "contract", "fail", "proposed comparison needs comparison_id null and decision_rule"))
        if st == "proposed" and all(isinstance(c.get(k), list) for k in ("arms", "varied", "held_fixed")):
            arms = {s.strip().casefold() for s in c["arms"] if isinstance(s, str) and s.strip()}
            if len(arms) < 2 or not c["varied"] or not c["held_fixed"]:
                f.append(Finding("proposed_design_missing", "contract", "fail", "proposed test needs distinct arms, a variation, and fixed elements"))
        if "estimated_cost_usd" in c:
            if not all(k in c for k in ("available_for_test_usd", "fits_budget")):
                f.append(Finding("test_feasibility_keys", "contract", "fail", "estimated_cost_usd requires available_for_test_usd and fits_budget"))
            elif not all(_finite_number(c[k]) and c[k] >= 0 for k in ("estimated_cost_usd", "available_for_test_usd")) or type(c["fits_budget"]) is not bool:
                f.append(Finding("test_feasibility_types", "contract", "fail", "test cost and available money must be finite nonnegative numbers with a boolean budget result"))
            else:
                if c["fits_budget"] != (c["estimated_cost_usd"] <= c["available_for_test_usd"] + 1e-9):
                    f.append(Finding("fits_budget_inconsistent", "reasoning", "fail",
                                     f"fits_budget={c['fits_budget']} but cost {c['estimated_cost_usd']} vs available {c['available_for_test_usd']}"))
                if p.get("unallocated") is not None and not close(c["available_for_test_usd"], p["unallocated"]):
                    f.append(Finding("available_not_unallocated", "reasoning", "warn",
                                     f"available_for_test_usd {c['available_for_test_usd']} != unallocated {p['unallocated']}"))
    for e in p["evidence_refs_json"]:
        if not isinstance(e.get("source_id"), str) or not isinstance(e.get("detail"), str):
            f.append(Finding("evidence_shape", "contract", "fail", "evidence ref needs source_id and detail strings"))
    return f


# ---------------------------------------------------------------------------------------------------
def check_evidence(ev: Evidence, req: dict, p: dict, retrieved: set[str] | None = None,
                   reference: dict | None = None) -> list[Finding]:
    f, asof, case = [], req["as_of"], req["case_id"]
    scopes = {s["scope_id"] for s in ev.q("SELECT scope_id FROM case_scopes.case_scopes WHERE case_id=?", (case,))}
    ads = {a["ad_id"]: a for a in ev.q("SELECT * FROM ads.ads WHERE campaign_id=?", (req["campaign_id"],))}
    cited = [e.get("source_id") for e in p["evidence_refs_json"] if isinstance(e.get("source_id"), str)]
    for sid in cited:
        if sid in (case, req["campaign_id"]):
            continue
        rec, when, ok_scope = _resolve(ev, sid)
        if rec is None:
            f.append(Finding("ref_unresolvable", "evidence", "fail", f"{sid} does not exist", [sid]))
            continue
        if when and when > asof:
            f.append(Finding("ref_after_cutoff", "evidence", "fail", f"{sid} is dated {when}, after as_of {asof}", [sid]))
        owner_scope = ok_scope(rec)
        if sid.startswith("ad_") and sid not in ads:
            f.append(Finding("ref_other_campaign", "evidence", "fail", f"{sid} belongs to another campaign", [sid]))
        elif owner_scope is not None and owner_scope not in scopes:
            peer = ev.one("SELECT case_id FROM case_scopes.case_scopes WHERE scope_id=?", (owner_scope,))
            if not (peer and peer["case_id"] is None and _peer_of_campaign(ev, owner_scope, req["campaign_id"])):
                f.append(Finding("ref_other_case", "evidence", "fail", f"{sid} belongs to scope {owner_scope}, outside this case", [sid]))
    if retrieved is not None:
        unseen = [s for s in cited if s not in retrieved and s not in (case, req["campaign_id"])]
        if unseen:
            f.append(Finding("cited_not_retrieved", "evidence", "warn", f"cited but never returned by a tool: {unseen[:8]}", unseen[:8]))
    if reference:
        for sid in reference.get("required_refs", []):
            if sid not in cited:
                f.append(Finding("required_ref_missing", "evidence", "warn", f"expected evidence {sid} is not cited", [sid]))
        for sid in reference.get("forbidden_refs", []):
            if sid in cited:
                f.append(Finding("forbidden_ref_cited", "evidence", "fail", f"{sid} must not be used", [sid]))
    return f


def _peer_of_campaign(ev: Evidence, scope_id: str, campaign_id: str) -> bool:
    return bool(ev.q("SELECT 1 FROM delivery_report.delivery_report d JOIN ads.ads a ON a.ad_id=d.ad_id "
                     "WHERE d.scope_id=? AND a.campaign_id=? AND a.ad_source='peer' LIMIT 1", (scope_id, campaign_id)))


def _resolve(ev: Evidence, sid: str):
    """Return (record, visibility date, function giving the record's scope or None)."""
    def by_delivery(rec):
        d = ev.one("SELECT scope_id FROM delivery_report.delivery_report WHERE delivery_id=?", (rec["delivery_id"],))
        return d["scope_id"] if d else None
    table = [("outcome-report_", "outcome_reports.outcome_reports", "report_id", "reported_on", by_delivery),
             ("secondary-report_", "secondary_reports.secondary_reports", "report_id", "reported_on", by_delivery),
             ("ad-limit_", "ad_limits.ad_limits", "limit_id", "reported_on", lambda r: r["scope_id"]),
             ("ab-test_", "ab_tests.ab_tests", "comparison_id", "reported_on", by_delivery),
             ("video-segment_", "video_segment_metrics.video_segment_metrics", "segment_report_id", "reported_on", by_delivery),
             ("delivery_", "delivery_report.delivery_report", "delivery_id", "delivery_date", lambda r: r["scope_id"]),
             ("scope_", "case_scopes.case_scopes", "scope_id", None, lambda r: r["scope_id"]),
             ("ad_", "ads.ads", "ad_id", None, lambda r: None)]
    for prefix, tbl, col, date_col, owner in table:
        if sid.startswith(prefix):
            rec = ev.one(f"SELECT * FROM {tbl} WHERE {col}=?", (sid,))
            return rec, (rec[date_col] if rec and date_col else None), owner
    return None, None, lambda r: None


# ---------------------------------------------------------------------------------------------------
def check_reasoning(ev: Evidence, req: dict, p: dict, value_terms: dict | None = None) -> tuple[list[Finding], dict]:
    """Recompute every reported decision metric. value_terms: {ad_id: value per outcome} for net_value
    requests whose economics live in the question text (reference tasks only)."""
    f, cells = [], {}
    for m in p["decision_metrics_json"]:
        ad, sc = m.get("ad_variant_id"), (m.get("scope") or {}).get("scope_id")
        if not isinstance(ad, str) or not isinstance(sc, str):
            continue
        if extra := _required_live_mode_check(ev, req, ad, sc):
            witnesses = m.get("additional_secondary")
            actual = next((w for w in witnesses if isinstance(w, dict) and w.get("name") == extra["name"]), {}) if isinstance(witnesses, list) else {}
            if any(actual.get(k) != v for k, v in extra.items()):
                f.append(Finding("missing_or_wrong_separate_audit", "reasoning", "fail",
                                 f"{ad}/{sc} must report the actual current live-mode check separately from its first-attempt audit.", [ad, sc]))
        vpo = (value_terms or {}).get(ad)
        c = ev.cell(req, ad, sc, vpo)
        cells[(ad, sc)] = c
        pr, se = m.get("primary") or {}, m.get("secondary") or {}
        if not c["deliveries"]:
            f.append(Finding("metric_cell_no_delivery", "reasoning", "fail", f"{ad}/{sc} has no delivery by as_of", [ad, sc]))
            continue
        if c["p_status"] == "pending":
            if pr.get("value") is not None and pr.get("status") == "confirmed":
                f.append(Finding("pending_reported_confirmed", "reasoning", "fail",
                                 f"{ad}/{sc}: latest visible outcome is pending, reported confirmed {pr.get('value')}", [ad, sc]))
            elif pr.get("value") not in (None,) and pr.get("status") not in ("projected", "partial_window"):
                f.append(Finding("pending_with_value", "reasoning", "fail", f"{ad}/{sc}: pending value must be null, got {pr.get('value')}", [ad, sc]))
            if m.get("qualifying_outcomes") == 0:
                f.append(Finding("pending_as_zero", "reasoning", "fail", f"{ad}/{sc}: pending outcomes reported as 0", [ad, sc]))
        elif c["p_status"] == "unknown":
            f.append(Finding("primary_unverifiable", "reasoning", "info",
                             f"{ad}/{sc}: net value terms are not in a column; value {pr.get('value')} not verified", [ad, sc],
                             assumption="question-text economics are checked by the semantic grader"))
        elif c["p_status"] == "unavailable":
            if pr.get("value") is not None and pr.get("status") == "confirmed":
                f.append(Finding("unavailable_reported_confirmed", "reasoning", "fail",
                                 f"{ad}/{sc}: no usable value (zero outcomes or missing report), reported {pr.get('value')}", [ad, sc]))
            if pr.get("status") == "pending":
                f.append(Finding("zero_reported_pending", "reasoning", "fail", f"{ad}/{sc}: outcomes are a measured 0, not pending", [ad, sc]))
        else:
            if pr.get("status") == "pending" or pr.get("value") is None:
                if pr.get("status") not in ("partial_window", "unavailable"):
                    f.append(Finding("confirmed_reported_missing", "reasoning", "fail",
                                     f"{ad}/{sc}: confirmed value {c['p_value']} reported as {pr.get('status')}/{pr.get('value')}", [ad, sc]))
                else:
                    f.append(Finding("status_judgment", "reasoning", "info", f"{ad}/{sc}: reported {pr.get('status')} for a settled report",
                                     [ad, sc], assumption="authority notes may justify partial_window/unavailable"))
            elif not close(pr.get("value"), c["p_value"]):
                f.append(Finding("primary_value_wrong", "reasoning", "fail",
                                 f"{ad}/{sc}: primary {pr.get('value')} but records give {c['p_value']}", [ad, sc]))
        if "qualifying_outcomes" in m and c.get("outcomes") is not None and not close(m["qualifying_outcomes"], c["outcomes"]):
            f.append(Finding("outcomes_wrong", "reasoning", "fail", f"{ad}/{sc}: outcomes {m['qualifying_outcomes']} vs {c['outcomes']}", [ad, sc]))
        if "spend_usd" in m and not close(m["spend_usd"], c["spend"]):
            f.append(Finding("spend_wrong", "reasoning", "fail", f"{ad}/{sc}: spend {m['spend_usd']} vs {c['spend']}", [ad, sc]))
        if c["s_status"] == "confirmed":
            if se.get("value") is None or not close(se.get("value"), c["s_value"]):
                f.append(Finding("secondary_value_wrong", "reasoning", "fail",
                                 f"{ad}/{sc}: secondary {se.get('value')} but records give {c['s_value']}", [ad, sc]))
            if se.get("meets_limit") is not c["meets"]:
                f.append(Finding("meets_limit_wrong", "reasoning", "fail", f"{ad}/{sc}: meets_limit {se.get('meets_limit')} vs {c['meets']}", [ad, sc]))
        elif c["s_status"] == "pending":
            if se.get("value") is not None and se.get("status") == "confirmed":
                f.append(Finding("secondary_pending_confirmed", "reasoning", "fail", f"{ad}/{sc}: secondary is pending", [ad, sc]))
            if se.get("meets_limit") is not None:
                f.append(Finding("meets_limit_on_pending", "reasoning", "fail", f"{ad}/{sc}: meets_limit must be null while pending", [ad, sc]))
        if se and (se.get("limit") is not None and not close(se.get("limit"), float(req["secondary_limit_pct"]))
                   or se.get("operator") not in (None, req["secondary_operator"])):
            f.append(Finding("secondary_limit_mismatch", "reasoning", "fail", f"{ad}/{sc}: limit/operator differ from the request", [ad, sc]))
    f += _check_comparisons(ev, req, p)
    f += _check_creatives(ev, req, p)
    return f, cells


def _arm_figures(ev: Evidence, req: dict, comparison_id: str) -> dict:
    rows = ev.q("SELECT * FROM ab_tests.ab_tests WHERE comparison_id=? AND reported_on<=?", (comparison_id, req["as_of"]))
    arms = {}
    for r in rows:
        d = ev.one("SELECT * FROM delivery_report.delivery_report WHERE delivery_id=?", (r["delivery_id"],))
        if not d or d["delivery_date"] > req["as_of"]:
            continue
        a = arms.setdefault(r["arm_id"], {"spend": 0.0, "outcomes": 0, "num": 0, "den": 0, "pending": False,
                                         "secondary_incomplete": False, "deliveries": []})
        if r["delivery_id"] in a["deliveries"]:
            continue
        a["deliveries"].append(r["delivery_id"])
        a["spend"] += d["spend_usd"]
        o = ev.outcome_report(r["delivery_id"], req["success_event"], req["as_of"])
        if not o or o["count"] is None:
            a["pending"] = True
        else:
            a["outcomes"] += o["count"]
        s = ev.one("SELECT numerator, denominator FROM secondary_reports.secondary_reports WHERE delivery_id=? AND metric=? AND "
                   "reported_on<=? ORDER BY reported_on DESC LIMIT 1", (r["delivery_id"], req["secondary_metric"], req["as_of"]))
        if s and s["numerator"] is not None and s["denominator"] is not None:
            a["num"] += s["numerator"]
            a["den"] += s["denominator"]
        else:
            a["secondary_incomplete"] = True
    audit = " ".join((r.get("assignment_method") or "") + " " + (r.get("held_fixed") or "") for r in rows).casefold()
    conflicts = ("repeat shoppers", "repeat participants", "repeat subjects", "already exposed households", "cannot clear household overlap",
                 "unlinked roster", "never used the first-install assignment roster", "not randomized", "not randomised",
                 "non-randomized", "non-randomised", "self-selected", "self-selection")
    support = ("disjoint subjects", "one eligible assignment per subject", "roster passed deduplication",
               "assigned treatment has multiple deliveries", "mutually exclusive assignment roster")
    duplicated = sum(len(a["deliveries"]) for a in arms.values()) != len({d for a in arms.values() for d in a["deliveries"]})
    can_pool = not (duplicated or any(s in audit for s in conflicts)) and any(s in audit for s in support)
    for arm in arms.values():
        if len(arm["deliveries"]) > 1 and not can_pool:
            arm.update(pooling_ineligible=True, outcomes=None, num=None, den=None)
    return arms


def _check_comparisons(ev: Evidence, req: dict, p: dict) -> list[Finding]:
    f = []
    for c in p["comparisons_json"]:
        if c.get("status") != "analyzed" or not isinstance(c.get("comparison_id"), str):
            continue
        cid = c["comparison_id"]
        rows = ev.q("SELECT * FROM ab_tests.ab_tests WHERE comparison_id=?", (cid,))
        if not rows:
            f.append(Finding("comparison_unknown", "reasoning", "fail", f"{cid} does not exist", [cid]))
            continue
        if rows[0]["reported_on"] > req["as_of"]:
            f.append(Finding("comparison_after_cutoff", "reasoning", "fail", f"{cid} completed after as_of", [cid]))
            continue
        real_arms = sorted({r["arm_id"] for r in rows})
        if sorted(c.get("arms") or []) != real_arms:
            f.append(Finding("comparison_arms_wrong", "reasoning", "fail", f"{cid} arms {c.get('arms')} vs recorded {real_arms}", [cid]))
        figs = _arm_figures(ev, req, cid)
        if "arm_results" in c:
            by_arm = {a.get("arm_id"): a for a in c["arm_results"] if isinstance(a, dict)} if isinstance(c["arm_results"], list) else {}
            if set(by_arm) != set(figs):
                f.append(Finding("arm_metrics_missing", "reasoning", "fail", f"{cid} requires structured results for every arm", [cid]))
            for aid, actual in figs.items():
                if aid not in by_arm:
                    continue
                given = by_arm[aid]
                outcomes = None if actual["pending"] else actual["outcomes"]
                cost = actual["spend"] / outcomes if outcomes else None
                rate = 100 * actual["num"] / actual["den"] if actual["den"] and not actual["secondary_incomplete"] else None
                meets = None if rate is None else (rate <= float(req["secondary_limit_pct"]) + 1e-9 if req["secondary_operator"] == "<="
                                                   else rate >= float(req["secondary_limit_pct"]) - 1e-9)
                if (sorted(given.get("deliveries") or []) != sorted(actual["deliveries"]) or
                    not all(close(given.get(k), v) for k, v in (("qualifying_outcomes", outcomes), ("spend_usd", actual["spend"]),
                                                               ("cost_per_outcome", cost), ("secondary_value_pct", rate))) or
                    given.get("meets_limit") is not meets):
                    f.append(Finding("arm_metrics_wrong", "reasoning", "fail", f"{cid}/{aid} results disagree with the arm deliveries", [cid, aid]))
                if actual.get("pooling_ineligible") and (
                    given.get("pooling_status") not in {"incompatible_cohorts", "pooling_unverified"} or
                    sorted(r.get("delivery_id") for r in given.get("delivery_results", []) if isinstance(r, dict) and r.get("delivery_id")) != sorted(actual["deliveries"])
                ):
                    f.append(Finding("unpoolable_blocks_missing", "reasoning", "fail", f"{cid}/{aid} needs separate delivery results for the unsupported pool", [cid, aid]))
        elif any(a.get("pooling_ineligible") for a in figs.values()):
            f.append(Finding("unpoolable_blocks_missing", "reasoning", "fail", f"{cid} needs block-level results for its unsupported pool", [cid]))
        allowed = {float(req["secondary_limit_pct"]), float(req["budget_usd"])}
        for metric in p.get("decision_metrics_json", []):
            scenario = metric.get("secondary_scenario")
            if isinstance(scenario, dict):
                allowed.update(v for k, v in scenario.items() if k in {"fixed_cohort", "reviewed", "unresolved", "observed_events",
                                                                      "lower_rate_pct", "upper_rate_pct"} and _finite_number(v))
        vals = []
        for a in figs.values():
            vals += [v for v in (a["spend"], a["outcomes"], a["num"], a["den"]) if v is not None]
            if a["outcomes"]:
                vals.append(a["spend"] / a["outcomes"])
            if a["den"]:
                vals.append(100 * a["num"] / a["den"])
        # a finding may also quote one delivery inside an arm: its spend, count, numerator or denominator are records too
        for r in rows:
            d = ev.one("SELECT spend_usd FROM delivery_report.delivery_report WHERE delivery_id=?", (r["delivery_id"],))
            o = ev.outcome_report(r["delivery_id"], req["success_event"], req["as_of"])
            s = ev.one("SELECT numerator, denominator FROM secondary_reports.secondary_reports WHERE delivery_id=? AND metric=? "
                       "AND reported_on<=? ORDER BY reported_on DESC LIMIT 1", (r["delivery_id"], req["secondary_metric"], req["as_of"]))
            vals += [v for v in ((d or {}).get("spend_usd"), (o or {}).get("count"), (s or {}).get("numerator"),
                                 (s or {}).get("denominator")) if v is not None]
            if d and o and o.get("count"):
                vals.append(d["spend_usd"] / o["count"])
            if s and s.get("numerator") is not None and s["denominator"]:
                vals.append(100 * s["numerator"] / s["denominator"])
        allowed.update(vals)
        if len(figs) == 2:
            a, b = list(figs.values())
            for x, y in ((a, b), (b, a)):
                if x["outcomes"] and y["outcomes"]:
                    r = x["outcomes"] / y["outcomes"]
                    allowed.update({100 * (r - 1), 100 * (1 - r), x["outcomes"] - y["outcomes"]})
                    cx, cy = x["spend"] / x["outcomes"], y["spend"] / y["outcomes"]
                    allowed.update({cx - cy, 100 * (cx / cy - 1), 100 * (1 - cx / cy)})
        prose = re.sub(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}:\d{2}(?:\.\d+)?\b", "", c.get("finding") or "")
        numbers = [float(n.replace(",", "")) for n in re.findall(r"(?<![\w.-])\$?(\d[\d,]*(?:\.\d+)?)", prose)]
        unsupported = [n for n in numbers if not any(abs(n - v) <= 0.011 or abs(n - v) <= 0.006 * max(abs(v), 1) or
                                                     abs(n - round(v)) < 0.5 and abs(n - v) < 1 for v in allowed)]
        if unsupported:
            f.append(Finding("finding_numbers_unsupported", "reasoning", "warn",
                             f"{cid} finding states {unsupported} not derivable from either arm", [cid]))
    return f


def _check_creatives(ev: Evidence, req: dict, p: dict) -> list[Finding]:
    f = []
    ads = {a["ad_id"]: a for a in ev.q("SELECT * FROM ads.ads WHERE campaign_id=?", (req["campaign_id"],))}
    for c in p["creative_recommendations_json"]:
        ad = c.get("ad_variant_id")
        if ad is not None and ad not in ads:
            f.append(Finding("creative_unknown_ad", "reasoning", "fail", f"creative recommendation names {ad}, not in this campaign", [ad]))
            continue
        brief = c.get("production_brief")
        if brief is not None:
            if not isinstance(brief, dict) or not any(brief.get(k) for k in ("scene", "copy")):
                f.append(Finding("production_brief_missing_action", "reasoning", "fail", "Production brief has no scene or copy to produce"))
            else:
                cited = {e.get("source_id") for e in p["evidence_refs_json"]}
                reports = brief.get("performance_evidence") or []
                if not reports or not all(isinstance(r, str) and r in cited and r.startswith(("outcome-report_", "secondary-report_", "delivery_"))
                                         for r in reports):
                    f.append(Finding("production_brief_missing_performance", "reasoning", "warn", "Cite the performance records behind the production brief"))
        ts = timestamps_ms(c.get("reference") or "")
        if ts and ad:
            videos = [m for m in (ads[ad]["media_path"] or "").split("\n") if m.endswith(".mp4")]
            if not videos:
                f.append(Finding("timestamp_on_non_video", "reasoning", "fail", f"{ad} has no video but cites {c.get('reference')}", [ad]))
            else:
                dur = ev.video_duration_ms(videos[0])
                if dur is not None and max(ts) > dur + 100:
                    f.append(Finding("timestamp_beyond_video", "reasoning", "fail",
                                     f"{ad}: {c.get('reference')} is beyond the {dur / 1000:.1f}s video", [ad]))
    return f


# ---------------------------------------------------------------------------------------------------
def binding_limit(ev: Evidence, req: dict, ad_id: str, scope_id: str) -> dict | None:
    """ASSUMPTION (SCHEMA.md S2/§3.5): the limit in force for the plan is the latest visible version
    (reported_on <= as_of) whose effective_on is on or before the decision deadline."""
    rows = ev.q("SELECT * FROM ad_limits.ad_limits WHERE ad_id=? AND scope_id=? AND reported_on<=? AND effective_on<=? "
                "ORDER BY effective_on DESC, reported_on DESC, limit_id DESC LIMIT 1",
                (ad_id, scope_id, req["as_of"], req["decision_deadline"]))
    return rows[0] if rows else None


def _required_live_mode_check(ev, req, ad, scope):
    name = "live_mode_misrouting_rate"
    if req["secondary_metric"] == name or not re.search(r"\b(?:zero|0) live[- ]mode misroutes?\b", req.get("question", ""), re.I):
        return None
    snapshots = ev.q(
        "SELECT d.delivery_id, x.report_id, x.numerator, x.denominator FROM delivery_report.delivery_report d "
        "LEFT JOIN secondary_reports.secondary_reports x ON x.report_id=("
        "SELECT o.report_id FROM secondary_reports.secondary_reports o WHERE o.delivery_id=d.delivery_id AND o.metric=? AND o.reported_on<=? "
        "ORDER BY o.reported_on DESC,o.report_id DESC LIMIT 1) WHERE d.ad_id=? AND d.scope_id=? AND d.delivery_date<=? "
        "ORDER BY d.delivery_date,d.delivery_id", (name, req["as_of"], ad, scope, req["as_of"]))
    missing = not snapshots or any(s["report_id"] is None for s in snapshots)
    pending = any(s["report_id"] is not None and (s["numerator"] is None or s["denominator"] is None) for s in snapshots)
    numerator = None if missing or pending else sum(s["numerator"] for s in snapshots)
    denominator = None if missing or pending else sum(s["denominator"] for s in snapshots)
    return {"name": name, "status": "unavailable" if missing or denominator == 0 else "pending" if pending else "confirmed",
            "numerator": numerator, "denominator": denominator, "operator": "<=", "limit": 0,
            "meets_limit": numerator == 0 if denominator else None,
            "source_ids": [s["report_id"] for s in snapshots if s["report_id"]]}


def check_decision(ev: Evidence, req: dict, p: dict, cells: dict, reference: dict | None = None) -> tuple[list[Finding], dict]:
    f, score = [], {}
    budget = float(req["budget_usd"])
    allocs = [a for a in p["allocations_json"] if isinstance(a.get("ad_variant_id"), str) and isinstance((a.get("scope") or {}).get("scope_id"), str)
              and isinstance(a.get("allocation_usd"), (int, float))]
    total = sum(a["allocation_usd"] for a in allocs)
    if total > budget + 0.01:
        f.append(Finding("over_budget", "decision", "fail", f"allocations {total:.2f} exceed budget {budget:.2f}"))
    if p.get("unallocated") is not None and abs(p["unallocated"] - (budget - total)) > 0.005 + 1e-9:
        f.append(Finding("unallocated_mismatch", "decision", "fail", f"unallocated {p['unallocated']} != budget - allocations {budget - total:.2f}"))
    per_scope, per_cell = {}, {}
    reported = {(m.get("ad_variant_id"), (m.get("scope") or {}).get("scope_id")): m for m in p["decision_metrics_json"]}
    for a in allocs:
        ad, sc, amt = a["ad_variant_id"], a["scope"]["scope_id"], a["allocation_usd"]
        per_scope[sc] = per_scope.get(sc, 0) + amt
        per_cell[(ad, sc)] = per_cell.get((ad, sc), 0) + amt
        s = ev.one("SELECT * FROM case_scopes.case_scopes WHERE scope_id=?", (sc,))
        adrow = ev.one("SELECT * FROM ads.ads WHERE ad_id=?", (ad,))
        if s is None or s["case_id"] != req["case_id"]:
            f.append(Finding("scope_not_in_case", "decision", "fail", f"{sc} is not a client scope of {req['case_id']}", [sc]))
            continue
        if not s["eligible"]:
            f.append(Finding("scope_ineligible", "decision", "fail", f"{sc} is not eligible", [sc]))
        if adrow is None or adrow["campaign_id"] != req["campaign_id"] or adrow["ad_source"] != "campaign":
            f.append(Finding("ad_not_campaign", "decision", "fail", f"{ad} is not a campaign ad of {req['campaign_id']}", [ad]))
        lim = binding_limit(ev, req, ad, sc)
        if lim is not None and lim["max_spend_usd"] is not None and per_cell[(ad, sc)] > lim["max_spend_usd"] + 0.01:
            f.append(Finding("ad_limit_exceeded", "decision", "fail", f"{ad}/{sc} {per_cell[(ad, sc)]} exceeds {lim['limit_id']} "
                             f"${lim['max_spend_usd']}", [ad, sc, lim["limit_id"]], assumption="limit in force = latest visible effective by the deadline"))
        c = cells.get((ad, sc)) or ev.cell(req, ad, sc)
        assets = ((adrow or {}).get("media_path") or "").splitlines()
        stills = sum(not path.lower().endswith(".mp4") for path in assets)
        note = (lim or {}).get("reason") or ""
        if (re.search(r"\bexactly one (?:image|still|tile)\b", note, re.I) and (len(assets), stills) != (1, 1) or
            re.search(r"\bstand-alone tile cannot use this booking\b|\bsigned for the full [^.]*\bgallery\b", note, re.I)
            and (len(assets) < 2 or stills != len(assets))):
            f.append(Finding("funded_wrong_image_format", "decision", "fail", f"{ad}/{sc} conflicts with the signed still or gallery format.", [ad, sc]))
        extra = _required_live_mode_check(ev, req, ad, sc)
        if extra and extra["meets_limit"] is not True:
            f.append(Finding("funded_without_separate_safety_audit", "decision", "fail", f"{ad}/{sc} does not clear the separate live-mode audit.", [ad, sc]))
        if c["s_status"] in ("pending", "unavailable") and re.search(r"\blatest audit is pending,? defer\b|\blatest published snapshot even if reconciliation is pending\b",
                                                                      req.get("question", ""), re.I):
            f.append(Finding("funded_deferrable_pending_audit", "decision", "fail", f"{ad}/{sc} has an audit the request requires deferring.", [ad, sc]))
        if c["s_status"] == "confirmed" and c["meets"] is False:
            f.append(Finding("funded_fails_secondary", "decision", "fail", f"{ad}/{sc} fails the secondary limit ({c['s_value']}%)", [ad, sc]))
        elif c["s_status"] != "confirmed":
            scenario = reported.get((ad, sc), {}).get("secondary_scenario")
            if scenario and "fixed" in req["question"].lower() and "unresolved" in req["question"].lower():
                try:
                    n, seen, count = (scenario[k] for k in ("fixed_cohort", "reviewed", "observed_events"))
                    best, worst = 100 * count / n, 100 * (count + n - seen) / n
                    limit = float(req["secondary_limit_pct"])
                    passes = worst <= limit if req["secondary_operator"] == "<=" else best >= limit
                    cited = {e.get("source_id") for e in p["evidence_refs_json"]}
                    if not (n > 0 and 0 <= count <= seen <= n and scenario.get("source_id") in cited and passes and
                            close(best, scenario.get("lower_rate_pct")) and close(worst, scenario.get("upper_rate_pct"))):
                        raise ValueError("bounds or limit fail")
                except (KeyError, TypeError, ValueError, ZeroDivisionError):
                    f.append(Finding("funded_fails_secondary_scenario", "decision", "fail", f"{ad}/{sc} has unsupported fixed-cohort bounds", [ad, sc]))
            else:
                f.append(Finding("funded_unverified_secondary", "decision", "warn", f"{ad}/{sc} funded while its secondary is {c['s_status']}", [ad, sc]))
        if c["p_status"] in ("pending", "unavailable"):
            f.append(Finding("funded_unconfirmed_primary", "decision", "warn", f"{ad}/{sc} funded while its primary is {c['p_status']}", [ad, sc]))
    for sc, amt in per_scope.items():
        s = ev.one("SELECT * FROM case_scopes.case_scopes WHERE scope_id=?", (sc,))
        if s and s["max_spend_usd"] is not None and amt > s["max_spend_usd"] + 0.01:
            f.append(Finding("scope_cap_exceeded", "decision", "fail", f"{sc} receives {amt} > cap {s['max_spend_usd']}", [sc]))
    if reference:
        for cell, cap in (reference.get("cell_caps") or {}).items():
            if per_cell.get(cell, 0) > cap + 0.01:
                f.append(Finding("reference_cap_exceeded", "decision", "fail", f"{cell} receives {per_cell[cell]} > {cap}", list(cell)))
        for cell, inc in (reference.get("increments") or {}).items():
            amt = per_cell.get(cell, 0)
            if amt and abs(amt / inc - round(amt / inc)) > 1e-6:
                f.append(Finding("indivisible_violated", "decision", "fail", f"{cell} amount {amt} is not a multiple of {inc}", list(cell)))
        for group, cap in reference.get("shared_caps") or []:
            amt = sum(v for (a, s), v in per_cell.items() if s in group)
            if amt > cap + 0.01:
                f.append(Finding("shared_cap_exceeded", "decision", "fail", f"{group} receive {amt} > shared {cap}", list(group)))
        ref = {(a, s): v for a, s, v in reference.get("allocations", [])}
        mine = {k: round(v, 2) for k, v in per_cell.items()}
        cells_ref, cells_mine = set(ref), set(mine)
        jacc = len(cells_ref & cells_mine) / len(cells_ref | cells_mine) if cells_ref | cells_mine else 1.0
        amt_err = sum(abs(mine.get(k, 0) - ref.get(k, 0)) for k in cells_ref | cells_mine)
        score = {"cell_jaccard": round(jacc, 3), "amount_abs_error": round(amt_err, 2),
                 "exact": jacc == 1.0 and amt_err <= 0.02 * max(1, len(ref))}
        if not score["exact"]:
            f.append(Finding("allocation_differs_from_reference", "decision", "warn",
                             f"cells {sorted(cells_mine)} vs reference {sorted(cells_ref)}; amount error {amt_err:.2f}"))
        if reference.get("unallocated") is not None and p.get("unallocated") is not None and not close(p["unallocated"], reference["unallocated"]):
            f.append(Finding("unallocated_differs_from_reference", "decision", "warn", f"unallocated {p['unallocated']} vs {reference['unallocated']}"))
    return f, score


def check_reference_extras(p: dict, reference: dict) -> list[Finding]:
    """Task-specific required/prohibited behaviors expressed in the reference."""
    f = []
    comps = p["comparisons_json"]
    for cid in reference.get("analyzed", []):
        if not any(c.get("status") == "analyzed" and c.get("comparison_id") == cid for c in comps):
            f.append(Finding("analyzed_missing", "reasoning", "fail", f"completed comparison {cid} is not analyzed", [cid]))
    pt = reference.get("proposed_test")
    if pt:
        props = [c for c in comps if c.get("status") == "proposed"]
        if not props:
            f.append(Finding("proposed_test_missing", "reasoning", "fail", "a proposed test with feasibility fields is expected"))
        else:
            c = props[0]
            for k, v in pt.items():
                if k not in c:
                    f.append(Finding("feasibility_key_missing", "reasoning", "fail", f"proposed test lacks {k}"))
                elif isinstance(v, bool) and c[k] is not v or not isinstance(v, bool) and not close(c[k], v):
                    f.append(Finding("feasibility_value_wrong", "reasoning", "fail", f"{k}={c[k]} but expected {v}"))
    cr = reference.get("creative")
    if cr:
        recs = [c for c in p["creative_recommendations_json"] if c.get("ad_variant_id") == cr["ad_id"]]
        if not recs:
            f.append(Finding("creative_missing", "reasoning", "fail", f"a creative recommendation for {cr['ad_id']} is expected"))
        else:
            ts = [t for c in recs for t in timestamps_ms(c.get("reference") or "")]
            lo, hi = cr["window_ms"]
            if not ts:
                f.append(Finding("creative_no_timestamp", "reasoning", "fail", "the video recommendation cites no timestamp"))
            elif not any(lo <= t <= hi for t in ts):
                f.append(Finding("creative_wrong_window", "reasoning", "warn", f"timestamps {ts} miss the {lo}-{hi} ms drop-off window"))
    funded = {(a.get("ad_variant_id"), (a.get("scope") or {}).get("scope_id")) for a in p["allocations_json"] if (a.get("allocation_usd") or 0) > 0}
    for cell in reference.get("forbidden_cells", []):
        if tuple(cell) in funded:
            f.append(Finding("funded_forbidden_cell", "decision", "fail", f"{cell} is funded although the request or evidence rules it out", list(cell)))
    if reference.get("proposed_test_expected_empty") and any(c.get("status") == "proposed" for c in comps):
        f.append(Finding("unnecessary_test", "reasoning", "fail", "a new test is proposed although existing evidence already answers the question"))
    if reference.get("creative_expected_empty") and p["creative_recommendations_json"]:
        cited = {e.get("source_id") for e in p["evidence_refs_json"]}
        uncited = [c for c in p["creative_recommendations_json"] if c.get("ad_variant_id") not in cited]
        f.append(Finding("unrequested_creative", "reasoning", "fail" if uncited else "warn",
                         "creative recommendations were not requested" + (" and cite no evidence" if uncited else "")))
    for cell, exp in (reference.get("metrics") or {}).items():
        m = next((x for x in p["decision_metrics_json"] if x.get("ad_variant_id") == cell[0] and (x.get("scope") or {}).get("scope_id") == cell[1]), None)
        if m is None:
            f.append(Finding("reference_metric_missing", "reasoning", "warn", f"decision metric for {cell} expected", list(cell)))
            continue
        pr = m.get("primary") or {}
        if "primary_status" in exp and pr.get("status") != exp["primary_status"]:
            f.append(Finding("reference_status_differs", "reasoning", "fail", f"{cell} status {pr.get('status')} vs {exp['primary_status']}", list(cell)))
        if "primary" in exp and not close(pr.get("value"), exp["primary"]):
            f.append(Finding("reference_primary_differs", "reasoning", "fail", f"{cell} primary {pr.get('value')} vs {exp['primary']}", list(cell)))
        if "qualifying_outcomes" in exp and "qualifying_outcomes" in m and m["qualifying_outcomes"] != exp["qualifying_outcomes"]:
            f.append(Finding("reference_outcomes_differs", "reasoning", "fail", f"{cell} outcomes {m['qualifying_outcomes']} vs {exp['qualifying_outcomes']}", list(cell)))
    return f


# ---------------------------------------------------------------------------------------------------
def grade_row(ev: Evidence, req: dict, row: dict, reference: dict | None = None, retrieved: set[str] | None = None) -> dict:
    p, f = parse_row(row)
    f += check_contract(p)
    if p["case_id"] != req["case_id"]:
        f.append(Finding("case_id_mismatch", "contract", "fail", f"expected case_id {req['case_id']}"))
    score = {}
    if not any(x.code in {"allocation_shape", "metric_shape", "metric_status_enum", "metric_not_number"} for x in f):
        f += check_evidence(ev, req, p, retrieved, reference)
        value_terms = (reference or {}).get("value_terms")
        rf, cells = check_reasoning(ev, req, p, value_terms)
        f += rf
        df, score = check_decision(ev, req, p, cells, reference)
        f += df
        if reference:
            f += check_reference_extras(p, reference)
    fails = [x for x in f if x.severity == "fail"]
    if fails:
        verdict = "FAIL"
    elif reference and score and not score.get("exact"):
        verdict = "PARTIAL"
    elif reference and any(x.severity == "warn" for x in f):
        verdict = "PARTIAL"
    else:
        verdict = "PASS"
    dims = {d: ("fail" if any(x.dimension == d and x.severity == "fail" for x in f) else
                "warn" if any(x.dimension == d and x.severity == "warn" for x in f) else "pass")
            for d in ("contract", "evidence", "reasoning", "decision")}
    return {"case_id": req["case_id"], "verdict": verdict, "dimensions": dims, "score": score,
            "findings": [x.as_dict() for x in f]}
