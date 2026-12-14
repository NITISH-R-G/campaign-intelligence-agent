"""Deficiency review of a plan that already passed verification (plan.verify).

Two layers, both advisory to the solving model and neither allowed to override a verified constraint:
  1. deterministic(): code checks that need no judgment.
     - the requirement checklist exists, every answer is filled, and every figure an answer gives appears in the output;
     - every creative recommendation rests on ads inspected in this case (frames/images seen when the change is visual);
     - figures in free text are found in the evidence the agent saw or follow from two figures in the output.
  2. critic(): one model call that reads the request and the output and lists explicit asks left unanswered, claims the
     output does not support, and grounding gaps. Its findings are FILTERED by code before anyone sees them:
     - a finding must quote the request (missing_answer) or the output (other kinds) verbatim, or it is dropped;
     - a finding that asks to change which cells get money or how much is dropped (allocation is decided by the solving
       model under code-checked constraints; a reviewer may not override them);
     - a finding the solving model already dismissed with a reason is not raised again.
Findings go back to the solving model, which fixes or dismisses each one (review_responses).
"""
from __future__ import annotations

import json
import re

VISUAL_WORDS = ("image", "visual", "shot", "frame", "scene", "opening", "still", "video", "colour", "color", "logo", "background",
                "on-screen", "on screen", "close-up", "product shot", "thumbnail", "end card", "animation")
_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}:\d{2}(?:[.:]\d+)?\b|\b(?:ad|scope|delivery|outcome-report|secondary-report|"
                   r"ad-limit|ab-test|video-segment|case|campaign|arm)_\d+\b", re.I)
_NUM = re.compile(r"(?<![\w.])\$?(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?(%?)")
ALLOC_CHANGE = re.compile(r"\b(re-?allocat\w*|fund(?:ing)?\b|unfund\w*|move (?:the )?(?:money|budget|dollars|spend)|shift (?:the )?(?:money|budget)|"
                          r"(?:increase|decrease|raise|lower|cut|add) (?:the )?(?:spend|budget|allocation|amount)|book (?:more|less)|"
                          r"allocate)\b", re.I)


COPY_WORDS = ("copy", "text", "headline", "line", "caption", "cta", "wording", "sentence", "message", "body", "title")


def _is_visual(cr: dict) -> bool:
    """A visual recommendation names a visual element (shot, frame, image...), not a line of copy that opens the ad."""
    el = (cr.get("element") or "").lower()
    if any(w in el for w in COPY_WORDS):
        return False
    return any(w in el for w in VISUAL_WORDS) or any(w in (cr.get("proposed_change") or "").lower()
                                                     for w in ("frame", "shot", "image", "scene", "visual", "on-screen"))


def numbers(text: str) -> list[float]:
    text = _DATE.sub(" ", text or "")
    return [float(a.replace(",", "") + (b or "")) for a, b, _ in _NUM.findall(text)]


def _close(a: float, b: float) -> bool:
    return abs(a - b) <= max(0.0051, 0.0015 * abs(b))


def _derived(nums: list[float]) -> set[float]:
    """Figures that follow from two figures in the output: ratio, percentage, difference, sum, product, per-100."""
    out, ns = set(), sorted({n for n in nums if n != 0})[:120]
    for i, a in enumerate(ns):
        for b in ns[i + 1:]:
            out |= {a + b, b - a, a * b, a / b, b / a, 100 * a / b, 100 * b / a}
    return out


class Support:
    """Numbers (and raw texts) the agent saw: packet, tool results, request, and the code-assembled row."""

    def __init__(self):
        self.nums: list[float] = []
        self.texts: list[str] = []

    def add_text(self, text: str):
        self.nums += numbers(text)
        self.texts.append(text or "")

    def corpus(self) -> str:
        return _norm(" ".join(self.texts))

    def has(self, n: float, extra: set[float] = frozenset()) -> bool:
        cand = (n, n / 100, n * 100)
        return any(_close(c, s) for c in cand for s in self.nums) or any(_close(n, d) for d in extra)


def _out_text(row: dict) -> str:
    return " ".join(str(row.get(k, "")) for k in ("allocations_json", "unallocated_budget_usd", "decision_metrics_json",
                                                    "creative_recommendations_json", "comparisons_json", "rationale"))


def _free_text(row: dict) -> str:
    parts = [row.get("rationale", "")]
    for c in json.loads(row.get("comparisons_json") or "[]"):
        parts += [c.get("finding") or "", c.get("decision_rule") or ""]
    for c in json.loads(row.get("creative_recommendations_json") or "[]"):
        parts += [c.get("reason") or "", c.get("proposed_change") or ""]
    return " ".join(parts)


def deterministic(ds, req, plan: dict, row: dict, inspected: dict[str, int], support: Support) -> list[dict]:
    """inspected: ad_id -> number of images/frames the model was shown for it in this case (0 = copy/observation only)."""
    f = []
    out = _out_text(row)
    out_nums = numbers(out)
    reqs = plan.get("requirements") or []
    if not reqs:
        f.append({"kind": "checklist", "quote": "", "problem": "The requirement checklist is empty.",
                  "fix": "List every explicit ask in the request in `requirements` and answer each one in the output."})
    for r in reqs:
        ans = (r.get("answer") or "").strip()
        if not ans:
            f.append({"kind": "missing_answer", "quote": r.get("ask", ""), "problem": "The checklist leaves this ask unanswered.",
                      "fix": "Answer it in the output, with its figure if it asks for one."})
            continue
        missing = [n for n in numbers(ans) if not any(_close(n, m) or _close(n, m * 100) or _close(n * 100, m) for m in out_nums)]
        if missing:
            f.append({"kind": "missing_figure", "quote": r.get("ask", ""),
                      "problem": f"The checklist answer gives {', '.join(f'{x:g}' for x in missing[:4])}, but the submitted output "
                                 f"(rationale, metrics, comparisons, recommendations) does not state it.",
                      "fix": "Put the requested figure in the output itself, normally the rationale; the checklist is not part of the output."})
    campaign = {a["ad_id"] for a in ds.campaign_ads(req.campaign_id)}
    for cr in json.loads(row.get("creative_recommendations_json") or "[]"):
        text = " ".join(str(cr.get(k) or "") for k in ("element", "proposed_change", "reference", "reason"))
        ads = {a for a in [cr.get("ad_variant_id"), cr.get("source_id")] if a and str(a).startswith("ad_")}
        ads |= set(re.findall(r"\bad_\d+\b", text))
        for a in sorted(x for x in ads if x in campaign):
            if a not in inspected:
                f.append({"kind": "grounding_gap", "quote": text[:160],
                          "problem": f"The creative recommendation relies on {a}, which was not inspected in this case.",
                          "fix": f"Call inspect_creative on {a} (include_images true if the point is visual), then keep, correct or drop the recommendation."})
            elif inspected[a] == 0 and _is_visual(cr) and (ds.ad(a) or {}).get("media_path"):
                f.append({"kind": "grounding_gap", "quote": text[:160],
                          "problem": f"The recommendation makes a visual point about {a} without viewing its frames or image.",
                          "fix": f"Call inspect_creative on {a} with include_images true (and frames_ms for the moment cited), then confirm or correct it."})
    f += status_checks(ds, req, plan)
    extra = _derived(out_nums)
    unsupported = [n for n in numbers(_free_text(row)) if n > 12 and not support.has(n, extra)]
    if unsupported:
        f.append({"kind": "unsupported_claim", "quote": ", ".join(f"{x:g}" for x in sorted(set(unsupported))[:6]),
                  "problem": "These figures in the rationale, findings or recommendations are not in any record or tool result you saw "
                             "and do not follow from two figures in the output.",
                  "fix": "Recompute them with a tool (compute_cell_metrics, analyze_comparison, allocate, test_feasibility) or remove them."})
    return f


CRITIC_PROMPT = """You review a marketing budget plan that already passed code checks for arithmetic, eligibility, limits in force,
caps, budget and cutoff dates. Those checks are authoritative: never ask to change which ads or scopes get money or how much,
and never ask to change a metric's status or value.

You get the request, the output, and the EVIDENCE the planner saw (the case packet and its tool results, verbatim).
List only deficiencies that would leave the client without something they explicitly asked for, or mislead them:
- missing_answer: an explicit ask in the request (a question, a figure to report, something to check, compare, explain or
  decide) that the output does not answer. Quote the ask VERBATIM from the request.
- unsupported_claim: a statement in the output that the evidence or the output's own figures CONTRADICT. Quote the statement
  VERBATIM from the output.
- grounding_gap: a creative or comparison claim stated as fact without the evidence the plan cites (for example crediting
  one element from a test that changed several things, or a proposed test that does not say how the audience is split).
  Quote it VERBATIM from the output.
For every finding set `severity`:
- "contradicted": the evidence shows the statement is wrong. Put in `evidence` a VERBATIM quote (at least a few words) from
  the evidence or the request that contradicts it. Without such a quote the finding is not "contradicted".
- "unanswered": a missing_answer (no evidence quote needed; `evidence` may be empty).
- "uncertain": you merely cannot confirm the statement, or you would like a caveat. Uncertainty is NOT incorrectness: the
  only acceptable fix is wording (a caveat or a source), never removing a decision, money or a figure.
Judge requirements by their exact words: do not demand a stricter standard than the request states (for example, a request
for a "visual" is not a request for a particular screen or detail), and do not doubt a record's definition unless the
evidence itself says it is incomplete, pending or superseded.
The `requirements` list is the planner's own checklist and is not part of the output; check the output itself.
Do not report style, length or wording preferences. Return an empty list when nothing material is missing."""

CRITIC_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["findings"],
                 "properties": {"findings": {"type": "array", "items": {
                     "type": "object", "additionalProperties": False,
                     "required": ["kind", "severity", "quote", "evidence", "problem", "fix"],
                     "properties": {"kind": {"type": "string", "enum": ["missing_answer", "unsupported_claim", "grounding_gap"]},
                                    "severity": {"type": "string", "enum": ["contradicted", "unanswered", "uncertain"]},
                                    "quote": {"type": "string"}, "evidence": {"type": "string"},
                                    "problem": {"type": "string"}, "fix": {"type": "string"}}}}}}

EVIDENCE_CAP = 30000


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9%$.]+", " ", (s or "").lower().replace("’", "'")).strip()


def evidence_text(support: "Support", cap: int = EVIDENCE_CAP) -> str:
    """The evidence the planner saw, verbatim (packet first, then tool results in order), capped for the critic."""
    out, n = [], 0
    for t in support.texts:
        if n + len(t) > cap:
            out.append(t[: max(0, cap - n)] + " [...evidence truncated]")
            break
        out.append(t)
        n += len(t)
    return "\n---\n".join(out)


def critic(guard, req, row: dict, plan: dict, model: str, keep_back: float, step: str,
           support: "Support | None" = None, record: dict | None = None) -> tuple[list, list, str | None]:
    """Returns (kept findings, dropped findings with reasons, response id). Kept findings carry `backed`:
    True when the finding is a code-verified contradiction (its evidence quote exists verbatim in the evidence or the
    request) or an unanswered explicit ask; False for uncertainty, which may only lead to wording changes."""
    support = support or Support()
    user = json.dumps({"request": {"question": req.question, "objective": req.objective, "success_event": req.success_event,
                                   "budget_usd": req.budget_usd, "secondary_metric": req.secondary_metric,
                                   "secondary_limit": f"{req.secondary_operator} {req.secondary_limit_pct}%",
                                   "as_of": req.as_of, "decision_deadline": req.decision_deadline},
                       "output": {k: row[k] for k in row}, "planner_checklist": plan.get("requirements") or [],
                       "evidence": evidence_text(support)}, ensure_ascii=False, default=str)
    resp = guard.create(case_id=req.case_id, role="critic", step=step, model=model, max_output_tokens=2500, keep_back_usd=keep_back,
                        input=[{"role": "developer", "content": CRITIC_PROMPT}, {"role": "user", "content": user}],
                        text={"format": {"type": "json_schema", "name": "plan_review", "schema": CRITIC_SCHEMA, "strict": True}},
                        reasoning={"effort": "low"})
    text = getattr(resp, "output_text", None) or ""
    if record is not None:  # the exact input and raw reply, before any filtering, for the trace
        record.update(model=model, max_output_tokens=2500, input=user, output_text=text, response_id=getattr(resp, "id", None),
                      response_status=getattr(resp, "status", None))
    try:
        found = json.loads(text).get("findings", [])
    except json.JSONDecodeError:
        return [], [{"dropped": "critic returned malformed JSON"}], getattr(resp, "id", None)
    q_req, q_out = _norm(req.question), _norm(_out_text(row))
    corpus = support.corpus() + " " + q_req
    dismissed = [_norm(r.get("finding", "")) for r in plan.get("review_responses") or [] if r.get("action") == "dismissed" and r.get("reason")]
    kept, dropped = [], []
    for x in found:
        q = _norm(x.get("quote", ""))
        hay = q_req if x.get("kind") == "missing_answer" else q_out
        sev = x.get("severity") or "uncertain"
        ev = _norm(x.get("evidence", ""))
        if len(q) < 8 or q not in hay:
            dropped.append({**x, "dropped": "quote not found verbatim"})
            continue
        if ALLOC_CHANGE.search(x.get("fix", "")) and x.get("kind") != "missing_answer":
            dropped.append({**x, "dropped": "asks to change the allocation; verified constraints and the planner decide money"})
            continue
        if any(q[:60] in d or d[:60] in q for d in dismissed if d):
            dropped.append({**x, "dropped": "planner dismissed this finding with a reason"})
            continue
        if sev == "contradicted" and (len(ev) < 12 or ev not in corpus):
            sev = "uncertain"  # a contradiction must quote the evidence that contradicts; otherwise it is only doubt
            x = {**x, "downgraded": "contradiction without a verbatim evidence quote"}
        if x.get("kind") == "missing_answer":
            sev = "unanswered"
        backed = sev in ("contradicted", "unanswered")
        kept.append({**x, "severity": sev, "backed": backed})
    return kept, dropped, getattr(resp, "id", None)


def feedback(findings: list[dict]) -> list[str]:
    out = []
    for x in findings:
        head = f"[{x['kind']}] {('\"' + x['quote'][:160] + '\": ') if x.get('quote') else ''}{x['problem']} Fix: {x['fix']}"
        if x.get("backed") is False:
            head = ("[advisory: uncertainty, not an error] " + head + " This item is doubt, not evidence of an error: at most add a "
                    "caveat or cite the source. Do NOT change the allocation, a metric status or a figure because of it; "
                    "dismiss it with the evidence if the output is already supported.")
        out.append(head)
    return out


_RID = re.compile(r"\b(?:outcome-report|secondary-report|ad-limit|ab-test|video-segment|delivery)_\d+\b")


def status_checks(ds, req, plan: dict) -> list[dict]:
    """Independent check of metric-status judgments. A settled value computed from records visible at the cutoff may be
    downgraded (to unavailable / pending / partial_window) only with a status_reason that cites a record, visible at the
    cutoff, that supports the downgrade. Uncertainty about a record's definition is not such a reason."""
    from . import compute
    f = []
    for c in plan.get("metric_cells") or []:
        for part in ("primary", "secondary"):
            ov = c.get(f"{part}_status_override")
            if ov not in ("unavailable", "pending", "partial_window"):
                continue
            m = compute.cell_metrics(ds, req, c["ad_id"], c["scope_id"], c.get("value_per_outcome_usd"), c.get("outcome_report_ids") or None)
            if not m["sources"]["deliveries"] or m[part]["status"] != "confirmed" or m[part]["value"] is None:
                continue
            reason = c.get("status_reason") or ""
            cited = [r for r in _RID.findall(reason) if (ds.resolve(r) or [{}])[0]]
            ok = [r for r in cited if ((ds.resolve(r)[0].get("reported_on") or ds.resolve(r)[0].get("delivery_date") or "") <= req.as_of)]
            if not ok:
                f.append({"kind": "unsupported_status", "backed": True, "decision": True,
                          "quote": f"{c['ad_id']}/{c['scope_id']} {part} {ov}",
                          "problem": f"The records visible at the cutoff give a settled {part} value ({m[part]['value']}) for "
                                     f"{c['ad_id']}/{c['scope_id']}, but the plan reports it as {ov} without citing a record that "
                                     "supports the downgrade.",
                          "fix": f"Report the computed value as confirmed, or cite in status_reason the record (visible by {req.as_of}) "
                                 "that makes it unusable. Doubt about a definition is a caveat for the rationale, not a status."})
    return f
