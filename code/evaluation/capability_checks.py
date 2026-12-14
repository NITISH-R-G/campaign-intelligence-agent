"""Check media and language evidence against original release records and trace inputs."""
from __future__ import annotations

import hashlib
import datetime as dt
import json
import re
from functools import lru_cache

from graders import close, timestamps_ms
from tool_first_checks import judge_tool_events


def tool_results(events):
    for event in events:
        if event.get("event") != "tool":
            continue
        try:
            result = json.loads(event["result"])
        except (KeyError, TypeError, ValueError):
            continue
        if isinstance(result, dict) and "error" not in result:
            yield event["name"], result


@lru_cache(maxsize=128)
def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_capabilities(ev, req, plan, events):
    findings = judge_tool_events(ev, req, events, plan)

    def add(code, msg, severity="warn", refs=()):
        findings.append({"code": code, "dimension": "trajectory", "severity": severity, "message": msg, "refs": list(refs)})

    verified_language = set()
    audio_witness = set()
    benchmark_witness = set()
    for name, r in tool_results(events):
        if name == 'analyze_comparison':
            for lang in r.get('reconstruction', {}).get('independent_language_evidence', []):
                d = ev.one('SELECT d.ad_id, d.scope_id, s.language FROM delivery_report.delivery_report d JOIN case_scopes.case_scopes s USING(scope_id) '
                           'WHERE d.delivery_id=? AND s.case_id=? AND d.delivery_date<=?', (lang.get('delivery_id'), req['case_id'], req['as_of']))
                if (d and d['scope_id'] == lang.get('scope_id') and d['language'] == lang.get('audience_language_setting') and
                    all(lang.get(k, {}).get('method') for k in ('body_copy', 'cta'))):
                    verified_language.add((d['ad_id'], d['scope_id']))
                else:
                    add('comparison_language_not_source', 'Comparison language evidence disagrees with delivery or audience records.', 'fail')
        if name == "compare_peer_context":
            peer, client = r.get("peer", {}), r.get("client", {})
            pid = peer.get("delivery_id")
            allowed = ev.one("SELECT s.case_id, a.ad_source FROM delivery_report.delivery_report d JOIN ads.ads a USING(ad_id) "
                             "JOIN case_scopes.case_scopes s USING(scope_id) WHERE d.delivery_id=? AND a.campaign_id=? "
                             "AND d.delivery_date<=?", (pid, req["campaign_id"], req["as_of"]))
            named = re.findall(r"\bdelivery_\d+\b", req.get("question", ""))
            ok = allowed and ((allowed["case_id"] is None and allowed["ad_source"] == "peer") or
                              (allowed["case_id"] == req["case_id"] and pid in named))
            live = ev.one("SELECT 1 FROM delivery_report.delivery_report d JOIN case_scopes.case_scopes s USING(scope_id) "
                          "WHERE d.delivery_id=? AND s.case_id=? AND d.delivery_date<=?",
                          (client.get("delivery_id"), req["case_id"], req["as_of"]))
            if ok and live:
                benchmark_witness.add(pid)
            else:
                add("peer_context_wrong_pair", "Peer benchmark evidence uses a delivery outside the campaign or cutoff.", "fail")
        if name not in {"inspect_language", "inspect_audio", "inspect_video_segments"}:
            continue
        ad_id = r.get("ad_id")
        ad = ev.one("SELECT * FROM ads.ads WHERE ad_id=? AND campaign_id=?", (ad_id, req["campaign_id"]))
        if not ad:
            add("media_wrong_campaign", f"Creative tool used {ad_id} outside the campaign.", "fail")
            continue
        media_paths = (ad["media_path"] or "").splitlines()
        if name == "inspect_language":
            audience = r.get("audience", {})
            sid = audience.get("scope_id")
            scope = ev.one("SELECT * FROM case_scopes.case_scopes WHERE scope_id=? AND case_id=?", (sid, req["case_id"]))
            copy = next((f for f in r.get("copy", []) if f.get("field") == "ad_copy"), None)
            if scope is None or "language_setting" not in audience or audience["language_setting"] != scope["language"]:
                add("audience_language_not_source", f"{sid} audience language differs from its setting.", "fail", (sid,))
            elif copy is None or copy.get("text") != ad["ad_copy"]:
                add("creative_language_not_source", f"{ad_id} language was judged without the catalog copy.", "fail", (ad_id,))
            else:
                verified_language.add((ad_id, sid))
        if name in {"inspect_audio", "inspect_language"}:
            assets = (r.get("spoken") or {}).get("assets", []) if name == "inspect_language" else r.get("assets", [])
            for asset in assets:
                provenance = asset.get("provenance", {})
                if not provenance:
                    continue
                rel = provenance.get("path")
                if rel not in media_paths or _digest(ev.root / rel) != provenance.get("sha256"):
                    add("audio_asset_wrong_source", f"Audio evidence is not from the linked original of {ad_id}.", "fail", (ad_id,))
                    continue
                window = provenance.get("window_ms", [])
                duration = ev.video_duration_ms(rel)
                if len(window) != 2 or duration is None or not 0 <= window[0] < window[1] <= duration + 1:
                    add("invalid_audio_window", f"{ad_id} audio window is outside the linked original.", "fail", (ad_id,))
                    continue
                for stream in asset.get("streams", []):
                    items = [*stream.get("transcript", []), *stream.get("speech_intervals", []), *stream.get("quiet_intervals", [])]
                    if any(not window[0] <= s["start_ms"] < s["end_ms"] <= window[1] for s in items):
                        add("audio_timestamps_outside_window", f"{ad_id} audio observations exceed the inspected window.", "fail", (ad_id,))
                if any(s.get("signal_status") in {"silent", "audible_signal"} for s in asset.get("streams", [])):
                    audio_witness.add(ad_id)
                if asset.get("status") == "no_audio_stream":
                    audio_witness.add(ad_id)
        if name == "inspect_video_segments":
            for segment in r.get("segments", []):
                sid = segment.get("segment_report_id")
                actual = ev.one("SELECT v.*, d.ad_id FROM video_segment_metrics.video_segment_metrics v "
                                "JOIN delivery_report.delivery_report d USING(delivery_id) "
                                "JOIN case_scopes.case_scopes s USING(scope_id) WHERE v.segment_report_id=? AND s.case_id=? "
                                "AND v.reported_on<=? AND d.delivery_date<=?", (sid, req["case_id"], req["as_of"], req["as_of"]))
                fields = ("delivery_id", "segment_start_ms", "segment_end_ms")
                if not actual or actual["ad_id"] != ad_id or any(actual[k] != segment.get(k) for k in fields):
                    add("segment_bounds_not_source", f"{sid} result disagrees with the original delivery report.", "fail", (sid,))
                elif any(not actual["segment_start_ms"] <= t < actual["segment_end_ms"] for t in segment.get("frames_ms", [])):
                    add("segment_frame_outside_window", f"{sid} presented a frame outside the segment.", "fail", (sid,))
    language_rows = ev.q("SELECT ab.changed_element, d.ad_id, d.scope_id FROM ab_tests.ab_tests ab "
                         "JOIN delivery_report.delivery_report d USING(delivery_id) JOIN case_scopes.case_scopes s USING(scope_id) "
                         "WHERE s.case_id=? AND ab.reported_on<=? AND d.delivery_date<=?",
                         (req["case_id"], req["as_of"], req["as_of"]))
    needs_language = {(r["ad_id"], r["scope_id"]) for r in language_rows
                      if re.search(r"\b(?:languages?|translat\w*|localiz\w*|telugu|spanish|english)\b", r["changed_element"] or "", re.I)}
    for ad_id, sid in sorted(needs_language - verified_language):
        add("language_pair_unexamined", f"{ad_id}/{sid} needs the original copy and independent audience language evidence.", refs=(ad_id, sid))
    question = req.get("question", "")
    audio_question = re.search(r"\b(?:without sound|sound off|muted|voice[- ]?over|audio track|spoken language)\b", question, re.I)
    if audio_question and not audio_witness:
        add("audio_unexamined", "The request depends on an audio condition and there is no original audio observation in the trace.")
    if re.search(r"\b(?:benchmark|engagement target|reference extract)\b", question, re.I):
        named = set(re.findall(r"\bdelivery_\d+\b", question))
        relevant = next((d for d in sorted(named) if ev.one(
            "SELECT 1 FROM delivery_report.delivery_report d JOIN ads.ads a USING(ad_id) WHERE d.delivery_id=? AND a.campaign_id=? "
            "AND d.delivery_date<=?", (d, req["campaign_id"], req["as_of"]))), None)
        if relevant and relevant not in benchmark_witness:
            add("peer_context_unexamined", f"Benchmark request lacks a scope/window comparison for {relevant}.", refs=(relevant,))
    for rec in plan.get("creative_recommendations_json", []):
        sid = rec.get("source_id")
        if not isinstance(sid, str) or not sid.startswith("video-segment_"):
            continue
        segment = ev.one("SELECT * FROM video_segment_metrics.video_segment_metrics WHERE segment_report_id=?", (sid,))
        if not segment:
            continue
        points = timestamps_ms(rec.get("reference") or "")
        start, end = segment["segment_start_ms"], segment["segment_end_ms"]
        if re.search(r"\b(?:portion|window|played|actually ran|first \d+ seconds)\b", question, re.I) and not {start, end} <= set(points):
            add("segment_bounds_omitted", f"{sid} covers {start}–{end} ms. The recommendation should state both bounds.", refs=(sid,))
    rollout = sum(a.get("allocation_usd", 0) for a in plan.get("allocations_json", []) if isinstance(a.get("allocation_usd"), (int, float)))
    remaining = float(req["budget_usd"]) - rollout
    for metric in plan.get("decision_metrics_json", []):
        scenario = metric.get("secondary_scenario")
        if scenario is None:
            continue
        try:
            cohort, reviewed, events_observed = (scenario[k] for k in ("fixed_cohort", "reviewed", "observed_events"))
            lower, upper = 100 * events_observed / cohort, 100 * (events_observed + cohort - reviewed) / cohort
            guardrail = float(req["secondary_limit_pct"])
            clears = upper <= guardrail if req["secondary_operator"] == "<=" else lower >= guardrail
            source = ev.one("SELECT x.* FROM secondary_reports.secondary_reports x JOIN delivery_report.delivery_report d USING(delivery_id) "
                            "WHERE x.report_id=? AND d.ad_id=? AND d.scope_id=? AND x.metric=? AND x.reported_on<=?",
                            (scenario["source_id"], metric["ad_variant_id"], metric["scope"]["scope_id"],
                             req["secondary_metric"], req["as_of"]))
            known = [re.search(pattern, question, re.I) for pattern in
                     (r"fixed (\d+)[- ](?:\w+[- ])?cohort", r"(\d+) have been adjudicated",
                      r"(?:records?|shows?) (\d+) [\w -]+? among")]
            consistent = (source and 0 <= events_observed <= reviewed <= cohort and scenario["unresolved"] == cohort - reviewed
                          and all(match is None or int(match[1]) == value for match, value in zip(known, (cohort, reviewed, events_observed)))
                          and close(scenario["lower_rate_pct"], lower) and close(scenario["upper_rate_pct"], upper)
                          and scenario["meets_limit_across_all_resolutions"] is clears)
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            consistent = False
        if not consistent:
            add("secondary_scenario_inconsistent", "Fixed-cohort scenario disagrees with its source, unresolved count or risk bounds.", "fail")
    for comp in plan.get("comparisons_json", []):
        if "participant_requirements" not in comp:
            continue
        try:
            arms = comp["participant_requirements"]
            participants = sum(a["participants"] for a in arms)
            delivery = max(-(-a["participants"] // a["participants_per_day"]) for a in arms)
            found = [a.get("available_participants") for a in arms]
            capacity = [n is None or n >= a["participants"] for n, a in zip(found, arms)]
            has_inventory = False if False in capacity else None if None in found else True
            price = comp["total_media_usd"] + comp["one_time_fees_usd"]
            consistent = (len(arms) >= 2 and participants == comp["participants_total"] and delivery == comp["delivery_days"] and
                          has_inventory is comp["fits_participants"] and close(price, comp["estimated_cost_usd"]) and
                          close(remaining, comp["available_for_test_usd"]) and (price <= remaining + 1e-9) is comp["fits_budget"])
            arm_prices = [a.get("media_usd") for a in arms]
            if None not in arm_prices:
                consistent &= close(sum(arm_prices), comp["total_media_usd"])
            if comp.get("use_by_date") and comp.get("review_days") is not None:
                ready = dt.date.fromisoformat(comp["start_date"]) + dt.timedelta(days=delivery + comp["review_days"])
                consistent &= ready.isoformat() == comp["result_ready_on"]
                consistent &= (ready <= dt.date.fromisoformat(comp["use_by_date"])) is comp["fits_deadline"]
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            consistent = False
        if not consistent:
            add("test_inventory_inconsistent", "Proposed participant inventory, price, remaining budget or settlement date is inconsistent.", "fail")
    return findings
