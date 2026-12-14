"""Model-based grader for the semantic judgments a deterministic check cannot make.

Rubric criteria (each: pass | partial | fail | unknown | not_applicable, with a reason and a quote):
  creative_claims        creative recommendations follow from the copy, image/video observation or segments
  comparison_attribution both arms reported; element credit only when the comparison isolates it
  test_design            proposed test answers the question, varied/fixed, decision rule on both metrics,
                         cost and timing when the request gives them
  objective_fit          plan follows the objective and the request's specific asks
  rationale              rationale is consistent with the plan and names goal, budget and secondary limit

`unknown` is required when the evidence shown to the judge is insufficient (e.g. a visual claim with no
observation of that asset). The judge sees an evidence digest built here, independently of the agent,
plus the deterministic findings, so it does not re-check arithmetic.

These judgments are NOT calibrated yet: calibration/CALIBRATION.md holds examples for human review.
Every call goes through costguard (role "evaluator"); offline tests use a mock client.
"""
from __future__ import annotations

import base64
import hashlib
import io
import json
import re
import subprocess
from functools import lru_cache

from graders import Evidence, _arm_figures, timestamps_ms

EVIDENCE_TOOLS = {
    "inspect_creative", "inspect_language", "inspect_audio", "inspect_video_segments", "inspect_image_region",
    "compare_peer_context", "forecast_cell", "resolve_placement_authority", "analyze_comparison",
    "project_booking", "bound_unresolved_secondary", "optimize_bookings", "test_inventory", "test_feasibility",
}

CRITERIA = {
    "creative_claims": "Each creative recommendation follows from cited evidence: the ad copy text, the observed image or video "
                       "content, or video segment metrics. Timestamps, image details and copy lines must match the asset. "
                       "For language comparisons verify creative wording against the actual copy or media and compare with the independently "
                       "recorded audience setting. For sound-dependent claims require original audio evidence, and for an identified delivery "
                       "segment require both bounds when which portion ran affects the decision. For a requested new creative, check for a "
                       "specific scene or image, draft copy and CTA as applicable with linked reasons. "
                       "FAIL: the change is unrelated to any evidence, or the plan describes the asset wrongly. UNKNOWN: a visual "
                       "claim and no observation of that asset in the digest.",
    "comparison_attribution": "Judge the text of each analyzed comparison entry itself (its finding), against the recomputed "
                              "arm_results in the digest. PASS: the finding states the primary result AND the secondary result for "
                              "BOTH arms, reports distinct delivered blocks when a pooled figure is invalid, and credits a single element only when the test isolated it (one change, randomized, "
                              "audience/placement/offer fixed); otherwise it compares only the whole ads. FAIL: an arm's results are "
                              "missing from the finding, a figure contradicts arm_results, or one element is credited by a test that "
                              "changed several things or was not randomized, or a pooled result double-counts overlapping subjects. Also FAIL if the request calls for a completed "
                              "comparison and the relevant case comparison in the digest is omitted from the plan.",
    "test_design": "PASS: the proposed test varies only the element the request asks about, says what stays fixed, and its "
                   "decision rule uses the client's primary metric AND the secondary limit. Cost and timing are required only "
                   "when the request or signed test terms give those prices, costs or a deadline for the test. Treat a booking "
                   "cutoff as a test deadline only when the source explicitly links them. FAIL: the decision rule lacks the "
                   "primary metric or the secondary limit, uses a different success metric, or the test varies several things so "
                   "it cannot answer the question. PARTIAL: only a minor omission that would not change the decision (for "
                   "example randomization not stated).",
    "objective_fit": "The plan follows the client's objective and the request's specific asks, funds only supported placements and "
                     "leaves unsupported money unallocated. A peer numeric benchmark needs a comparable goal, audience and measurement "
                     "window. Conditional forecasts need their assumptions and requested bounds. Check each explicit ask, including what would "
                     "change the funding decision. FAIL: the plan states or shows that it optimizes a different "
                     "objective, funds something the evidence says is unsupported, or omits a material deliverable such as a "
                     "requested creative brief, forecast, completed comparison, decision rule, or deadline assessment.",
    "rationale": "Rationales are meant to be brief (two to four sentences); do not require every metric, the budget split or "
                 "the secondary limit to be restated. PASS: consistent with the allocations and metrics and explains the main "
                 "choice. FAIL: contradicts the allocations or metrics (e.g. says an unfunded or zero-cap ad is funded, or gives "
                 "wrong figures).",
}
VERDICTS = ["pass", "partial", "fail", "unknown", "not_applicable"]

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["criteria", "summary"],
    "properties": {
        "criteria": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["criterion", "verdict", "reason", "quote"],
            "properties": {"criterion": {"type": "string", "enum": list(CRITERIA)}, "verdict": {"type": "string", "enum": VERDICTS},
                           "reason": {"type": "string"}, "quote": {"type": ["string", "null"]}}}},
        "summary": {"type": "string"}}}

INSTRUCTIONS = """You are an independent evaluator of a marketing budget plan. Judge ONLY the criteria listed, using ONLY the
evidence digest provided. Arithmetic, eligibility, caps and cutoffs were already checked deterministically; their findings
are given and you must not re-litigate them. For each criterion return pass, partial, fail, not_applicable (the plan has
nothing the criterion covers and the request did not call for it) or unknown (the digest does not let you decide, for
example a visual claim about an asset you have no observation for). Quote the exact output text your verdict rests on.
Be strict about credit attribution: a test that changed two things, or was not randomized, cannot credit one element.
Judge the answer across its fields. A booking decision deadline does not automatically govern a separate future test.
An observed frame supports content at that instant and does not establish when an element first appears.
Use partial only for minor omissions that would not change the client's decision. Any error that would mislead the client
about what to fund, what caused a result, or how to decide a test is a fail."""


@lru_cache(maxsize=128)
def _original_frame(path, timestamp):
    from imageio_ffmpeg import get_ffmpeg_exe

    try:
        frame = subprocess.run([get_ffmpeg_exe(), "-nostdin", "-v", "error", "-ss", f"{timestamp / 1000:.3f}",
                                "-i", path, "-map", "0:v:0", "-frames:v", "1", "-f", "image2pipe", "-vcodec", "png", "-"],
                               check=True, capture_output=True, timeout=15).stdout
    except (OSError, subprocess.SubprocessError):
        return b""
    return frame


def original_frame_witnesses(ev, req, parsed):
    """Supply a few independently decoded cited frames, with source labels, for visual judging."""
    from PIL import Image, ImageDraw, ImageOps

    claims = []
    for creative in parsed["creative_recommendations_json"]:
        reference = creative.get("reference") or ""
        ad_id = creative.get("ad_variant_id")
        if isinstance(ad_id, str):
            claims.extend((ad_id, point) for point in timestamps_ms(reference)[:6])
    for comp in parsed["comparisons_json"]:
        for arm in comp.get("arms", []):
            ad_id = re.search(r"\bad_\d+\b", arm)
            if ad_id:
                claims.extend((ad_id[0], point) for point in timestamps_ms(arm)[:2])
    frames, sources = [], []
    for ad_id, timestamp in dict.fromkeys(claims):
        ad = ev.one("SELECT media_path FROM ads.ads WHERE ad_id=? AND campaign_id=?", (ad_id, req["campaign_id"]))
        videos = [p for p in ((ad or {}).get("media_path") or "").splitlines() if p.lower().endswith(".mp4")]
        if len(videos) != 1:
            continue
        duration = ev.video_duration_ms(videos[0])
        if duration is None or not 0 <= timestamp < duration:
            continue
        raw = _original_frame(str(ev.root / videos[0]), timestamp)
        if raw:
            with Image.open(io.BytesIO(raw)) as frame:
                frames.append(ImageOps.contain(frame.convert("RGB"), (460, 280)))
            sources.append({"ad_id": ad_id, "asset": videos[0], "original_seek_ms": timestamp,
                            "decoded_png_sha256": hashlib.sha256(raw).hexdigest()})
        if len(frames) == 6:
            break
    if not frames:
        return None, sources
    width, height = 480, 310
    sheet = Image.new("RGB", (width * 2, height * ((len(frames) + 1) // 2)), "white")
    draw = ImageDraw.Draw(sheet)
    for index, (frame, source) in enumerate(zip(frames, sources)):
        x, y = (index % 2) * width, (index // 2) * height
        sheet.paste(frame, (x + 10, y))
        draw.text((x + 10, y + 282), f"{source['ad_id']} original seek {source['original_seek_ms']} ms", fill="black")
    image = io.BytesIO()
    sheet.save(image, format="JPEG", quality=87)
    data = "data:image/jpeg;base64," + base64.b64encode(image.getvalue()).decode("ascii")
    return data, sources


def evidence_digest(ev: Evidence, req: dict, parsed: dict, observations: dict | None = None) -> dict:
    """What the judge sees: request, brief text, the cells the plan touches (recomputed), comparisons, segments, ad copy."""
    cells = {(m.get("ad_variant_id"), (m.get("scope") or {}).get("scope_id")) for m in parsed["decision_metrics_json"]}
    cells |= {(a.get("ad_variant_id"), (a.get("scope") or {}).get("scope_id")) for a in parsed["allocations_json"]}
    cell_rows = []
    for ad, sc in sorted(c for c in cells if all(c)):
        c = ev.cell(req, ad, sc)
        cell_rows.append({"ad": ad, "scope": sc, **{k: c.get(k) for k in ("spend", "outcomes", "p_status", "p_value", "s_status",
                                                                          "s_value", "meets")},
                          # when in-flight results are due: needed to judge claims such as "not settled by the deadline"
                          "pending_primary": [{"report_id": r.get("report_id"), "reported_on": r.get("reported_on"),
                                               "settles_on": r.get("settles_on")} for r in c.get("reports", []) if r.get("count") is None],
                          "pending_secondary": [{"report_id": r.get("report_id"), "reported_on": r.get("reported_on"),
                                                 "settles_on": r.get("settles_on")} for r in c.get("sec_reports", [])
                                                if r.get("numerator") is None or r.get("denominator") is None],
                          # which report gave the count and what it says it measures: needed to judge authority claims
                          "outcome_report_definitions": [{"report_id": r.get("report_id"), "count": r.get("count"),
                                                          "reported_on": r.get("reported_on"), "definition": r["measurement_definition"]}
                                                         for r in c.get("reports", []) if r.get("measurement_definition")]})
    ads_named = {a for a, _ in cells} | {c.get("ad_variant_id") for c in parsed["creative_recommendations_json"]}
    ads_named |= set(re.findall(r"\bad_\d+\b", json.dumps(parsed, ensure_ascii=False)))  # ads named in arms, findings, rationale
    ads = [ev.one("SELECT ad_id, ad_copy, cta, media_path, ad_source FROM ads.ads WHERE ad_id=?", (a,)) for a in sorted(x for x in ads_named if x)]
    comparison_ids = {r["comparison_id"] for r in ev.q(
        "SELECT DISTINCT b.comparison_id FROM ab_tests.ab_tests b JOIN delivery_report.delivery_report d USING(delivery_id) "
        "JOIN case_scopes.case_scopes s USING(scope_id) WHERE s.case_id=? AND b.reported_on<=? AND d.delivery_date<=?",
        (req["case_id"], req["as_of"], req["as_of"]))}
    reported_ids = {c["comparison_id"] for c in parsed["comparisons_json"]
                    if c.get("status") == "analyzed" and isinstance(c.get("comparison_id"), str)}
    comps = []
    for comparison_id in sorted(comparison_ids | reported_ids):
        rows = ev.q("SELECT b.* FROM ab_tests.ab_tests b JOIN delivery_report.delivery_report d USING(delivery_id) "
                    "WHERE b.comparison_id=? AND b.reported_on<=? AND d.delivery_date<=?",
                    (comparison_id, req["as_of"], req["as_of"]))
        if rows:
            comps.append({"comparison_id": comparison_id, "reported_in_plan": comparison_id in reported_ids,
                          "rows": rows, "arm_results": _arm_figures(ev, req, comparison_id)})
    dels = [d for c in cell_rows for d in ev.cell(req, c["ad"], c["scope"])["deliveries"]]
    segs = ev.q(f"SELECT * FROM video_segment_metrics.video_segment_metrics WHERE delivery_id IN ({','.join('?' * len(dels))}) "
                "AND reported_on<=?", (*dels, req["as_of"])) if dels else []
    obs = {a["ad_id"]: (observations or {}).get(a["ad_id"]) for a in ads if a and (observations or {}).get(a["ad_id"])}
    case_observations = (observations or {}).get("case", {})
    # every delivery of the campaign's ads visible at the cutoff, in or out of the case's scopes, with its latest success count:
    # needed to judge claims such as "the archive's highest count is out of scope" (fresh validation item f29-of-g)
    archive = ev.q("SELECT d.delivery_id, d.ad_id, d.scope_id, s.case_id, s.region, s.country, s.eligible, d.spend_usd, "
                   "(SELECT o.count FROM outcome_reports.outcome_reports o WHERE o.delivery_id=d.delivery_id AND o.event=? "
                   "AND o.reported_on<=? ORDER BY (lower(coalesce(o.measurement_definition,'')) LIKE '%operational dashboard%'), "
                   "o.reported_on DESC LIMIT 1) AS latest_success_count "
                   "FROM delivery_report.delivery_report d JOIN ads.ads a ON a.ad_id=d.ad_id "
                   "LEFT JOIN case_scopes.case_scopes s ON s.scope_id=d.scope_id "
                   "WHERE a.campaign_id=? AND d.delivery_date<=? LIMIT 60",
                   (req["success_event"], req["as_of"], req["campaign_id"], req["as_of"]))
    # signed limits and placement notes visible at the cutoff: their text often carries the creative rule a plan must meet
    notes = ev.q("SELECT l.limit_id, l.ad_id, l.scope_id, l.max_spend_usd, l.effective_on, l.reported_on, l.reason FROM "
                 "ad_limits.ad_limits l JOIN case_scopes.case_scopes s ON s.scope_id=l.scope_id WHERE s.case_id=? AND "
                 "l.reported_on<=? ORDER BY l.scope_id, l.ad_id, l.reported_on LIMIT 40", (req["case_id"], req["as_of"]))
    scopes = ev.q("SELECT * FROM case_scopes.case_scopes WHERE case_id=? ORDER BY scope_id", (req["case_id"],))
    return {"request": req, "ad_limit_notes": notes, "cells": cell_rows, "scopes": scopes,
            "campaign_delivery_archive": archive, "ads": [a for a in ads if a], "comparisons": comps, "video_segments": segs,
            "asset_observations": obs or "none available", "case_tool_observations": case_observations}


def judge(client, ev: Evidence, req: dict, row: dict, parsed: dict, det_findings: list, model: str, case_id: str,
          brief_text: str = "", observations: dict | None = None, keep_back_usd: float = 0.0, record: dict | None = None) -> dict:
    digest = evidence_digest(ev, req, parsed, observations)
    image, frames = original_frame_witnesses(ev, req, parsed)
    if frames:
        digest["original_frame_witnesses"] = frames
    plan = {k: row[k] for k in row}
    user = json.dumps({"criteria": CRITERIA, "brief": brief_text[:4000], "evidence_digest": digest, "plan": plan,
                       "deterministic_findings": det_findings[:40]}, ensure_ascii=False, default=str)
    data = None
    if record is not None:  # what the judge saw, so its verdict can be audited against it
        record.update(model=model, instructions=INSTRUCTIONS, input=user, attempts=[])
        if image:
            record.update(visual_witnesses=frames, visual_data_url=image)
    for attempt in (1, 2):  # one retry when the reply is cut off or malformed (fresh validation item f34-cc-g)
        content = [{"type": "input_text", "text": user}, {"type": "input_image", "image_url": image}] if image else user
        resp = client.create(case_id=case_id, role="evaluator", step="semantic" if attempt == 1 else "semantic-retry", model=model,
                             max_output_tokens=1500 if attempt == 1 else 2500,
                             input=[{"role": "developer", "content": INSTRUCTIONS}, {"role": "user", "content": content}],
                             text={"format": {"type": "json_schema", "name": "semantic_verdict", "schema": SCHEMA, "strict": True}},
                             keep_back_usd=keep_back_usd)
        try:
            text = _output_text(resp)
            status = getattr(resp, "status", None)
            if record is not None:
                record["attempts"].append({"response_id": getattr(resp, "id", None), "status": status,
                                           "output_text": text, "max_output_tokens": 1500 if attempt == 1 else 2500})
            if status not in (None, "completed"):
                raise ValueError(f"judge response {status}")
            data = json.loads(text)
            if not isinstance(data, dict) or not isinstance(data.get("criteria"), list):
                raise ValueError("judge response is missing criteria")
            break
        except (json.JSONDecodeError, ValueError):
            if attempt == 2:
                raise
    if not digest["comparisons"] and not any(c.get("status") == "analyzed" for c in parsed["comparisons_json"]):
        for c in data.get("criteria", []):
            if c.get("criterion") == "comparison_attribution":
                c.update(verdict="not_applicable", reason="no completed comparison in the case or plan (set by code)")
    return summarize(data)


def _output_text(resp) -> str:
    t = getattr(resp, "output_text", None)
    if t:
        return t
    for item in getattr(resp, "output", []) or []:
        for c in getattr(item, "content", []) or []:
            if getattr(c, "type", "") == "output_text":
                return c.text
    raise ValueError("judge returned no text")


def summarize(data: dict) -> dict:
    got, duplicates = {}, set()
    for c in data.get("criteria", []):
        if isinstance(c, dict) and c.get("criterion") in CRITERIA and c.get("verdict") in VERDICTS:
            key = c["criterion"]
            if key in got:
                duplicates.add(key)
            got[key] = c
    for key in duplicates:
        got[key] = {"criterion": key, "verdict": "unknown", "reason": "duplicate judge responses", "quote": None}
    verdicts = [got.get(k, {"verdict": "unknown"})["verdict"] for k in CRITERIA]
    if "fail" in verdicts:
        overall = "FAIL"
    elif "unknown" in verdicts:
        overall = "UNKNOWN"
    elif "partial" in verdicts:
        overall = "PARTIAL"
    else:
        overall = "PASS"
    return {"overall": overall, "criteria": [got.get(k, {"criterion": k, "verdict": "unknown", "reason": "not returned", "quote": None})
                                              for k in CRITERIA], "summary": data.get("summary", "")}


def combine(det_verdict: str, sem: dict | None) -> str:
    """Overall case verdict from the deterministic verdict and (optional) semantic verdict."""
    if det_verdict == "FAIL":
        return "FAIL"
    if sem is None:
        return det_verdict
    s = sem["overall"]
    if s == "FAIL":
        return "FAIL"
    if s == "UNKNOWN":
        return "UNKNOWN" if det_verdict == "PASS" else det_verdict
    if s == "PARTIAL" or det_verdict == "PARTIAL":
        return "PARTIAL"
    return "PASS"
