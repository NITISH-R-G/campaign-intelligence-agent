"""Offline evidence tests using the release and synthetic counterexamples."""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

CODE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(CODE), str(CODE / "evaluation")]

from campaign import audio, compute, language, media, plan
from campaign.data import Dataset, read_requests
from campaign.tools import Toolbox
from capability_checks import check_capabilities
from costguard.report import local_media_usage
from graders import Evidence, _check_comparisons, _check_creatives
from semantic import summarize

DATA = CODE.parent / "dataset"
DS = Dataset(DATA)
EV = Evidence(DATA)
REQUESTS = {r.case_id: r for filename in ("marketing_requests.csv", "sample_marketing_requests.csv")
            for r in read_requests(DATA / filename)}


class MediaTests(unittest.TestCase):
    def test_decoded_signal_and_content_addressed_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = next((DATA / "media" / "amazon").glob("*.mp4"))
            rel = path.relative_to(DATA).as_posix()
            duration = media.video_duration_ms(str(path))
            result = audio.inspect_audio(path, rel, duration, 750, 2900, False, Path(tmp))
            self.assertEqual(result["status"], "audio_present")
            self.assertEqual(result["streams"][0]["signal_status"], "audible_signal")
            self.assertEqual(result["provenance"]["window_ms"], [750, 2900])
            self.assertEqual(result["provenance"]["sha256"], media.sha256(path))
            self.assertTrue(audio.inspect_audio(path, rel, duration, 750, 2900, False, Path(tmp))["cache_hit"])
            with self.assertRaises(ValueError):
                audio.inspect_audio(path, rel, duration, 2900, 750)
            with patch.object(audio, "extract_audio", side_effect=OSError):
                failed = audio.inspect_audio(path, rel, duration, 751, 2900, False, Path(tmp))
            self.assertEqual(failed["streams"][0]["signal_status"], "extraction_failed")

    def test_no_stream_and_silent_track_are_distinct(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty, silent = Path(tmp) / "no-track.mp4", Path(tmp) / "audio-present.mp4"
            base = [media._ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "color=s=32x32:r=25:d=1"]
            subprocess.run([*base, "-an", str(empty)], check=True, capture_output=True)
            subprocess.run([*base, "-f", "lavfi", "-i", "anullsrc=r=16000:cl=mono", "-shortest", str(silent)],
                           check=True, capture_output=True)
            self.assertEqual(audio.inspect_audio(empty, empty.name, 1000)["status"], "no_audio_stream")
            track = audio.inspect_audio(silent, silent.name, 1000)["streams"][0]
            self.assertEqual(track["speech_status"], "silent")
            self.assertGreater(track["measured_end_ms"], 900)
            self.assertEqual(track["quiet_intervals"], [{"start_ms": 0, "end_ms": track["measured_end_ms"]}])

    def test_completed_vision_retry_can_split_truncated_video(self):
        path = next((DATA / "media" / "starbucks").glob("*.mp4"))
        rel = path.relative_to(DATA).as_posix()
        attempts = []

        def create(**kwargs):
            key = kwargs["step"]
            if "+part" not in key:
                return SimpleNamespace(status="incomplete", output_text='{"summary":"cut', id=key)
            return SimpleNamespace(status="completed", id=key, output_text=json.dumps(
                {"kind": "video", "summary": "observed", "on_screen_text": [], "elements": [], "timeline": []}))

        with tempfile.TemporaryDirectory() as tmp:
            cache = media.ObservationCache(Path(tmp))
            client = SimpleNamespace(create=create)
            result = media.observe_asset(client, cache, DATA, rel, "offline-test", attempts.append)
            self.assertEqual(len(attempts), 4)
            self.assertEqual(result["provenance"]["completeness"], "complete")
            self.assertEqual(len(result["provenance"]["frames_ms"]), 8)
            self.assertEqual(attempts[0]["status"], "incomplete")
            self.assertIn("sha256_of_data_url", attempts[2]["input_parts"][-1])
            truncated = SimpleNamespace(create=lambda **kw: SimpleNamespace(status="incomplete", output_text="", id=None))
            failed = media.observe_asset(truncated, cache, DATA, rel, "offline-failure")
            self.assertEqual(failed["provenance"]["completeness"], "unavailable")
            self.assertIsNone(cache.get(media.sha256(path), "offline-failure"))


class CapabilityTests(unittest.TestCase):
    def test_mixed_neutral_and_short_text(self):
        result = language.text_language("This product is available in your neighborhood. Compra este producto ahora en nuestra tienda.")
        self.assertEqual(result["languages"], ["en", "es"])
        self.assertEqual(language.audience_compatibility("ES-us", result["languages"], result["status"]), "partly_compatible")
        self.assertEqual(language.text_language("💚 25% 2026")["status"], "no_linguistic_text")
        self.assertEqual(language.text_language("OK")["status"], "ambiguous")
        self.assertEqual(language.audience_compatibility(None, ["en"], "identified"), "audience_language_unknown")

    def test_release_copy_and_audience_are_independent_and_trace_checked(self):
        req = REQUESTS["case_640"]
        calls = []
        for ad_id, expected in (("ad_85", "language_mismatch"), ("ad_189", "same_language")):
            args = {"ad_id": ad_id, "scope_id": "scope_1458", "include_on_screen": False,
                    "include_audio": False, "frames_ms": []}
            payload, _ = Toolbox(DS, req).dispatch("inspect_language", args)
            result = json.loads(payload)
            self.assertEqual(result["audience"]["language_setting"], "te-IN")
            self.assertEqual(result["copy"][0]["compatibility"], expected)
            calls.append({"event": "tool", "name": "inspect_language", "args": args, "result": payload})
        self.assertEqual(check_capabilities(EV, req.as_dict(), {}, calls), [])
        changed = json.loads(calls[0]["result"])
        changed["audience"]["language_setting"] = "en-IN"
        calls[0]["result"] = json.dumps(changed)
        self.assertIn("audience_language_not_source", {f["code"] for f in check_capabilities(EV, req.as_dict(), {}, calls)})

    def test_real_segment_frames_and_tampered_boundary(self):
        records = DS.q("SELECT s.case_id, v.delivery_id FROM video_segment_metrics.video_segment_metrics v "
                       "JOIN delivery_report.delivery_report d USING(delivery_id) JOIN case_scopes.case_scopes s USING(scope_id) "
                       "WHERE s.case_id IS NOT NULL ORDER BY v.segment_report_id")
        req, segment = next((REQUESTS[r["case_id"]], r) for r in records if r["case_id"] in REQUESTS and
                            DS.segments([r["delivery_id"]], REQUESTS[r["case_id"]].as_of))
        result, images = Toolbox(DS, req).inspect_video_segments(segment["delivery_id"], True)
        self.assertTrue(images)
        for record in result["segments"]:
            self.assertTrue(record["valid_original_video_window"])
            self.assertTrue(all(record["segment_start_ms"] <= t < record["segment_end_ms"] for t in record["frames_ms"]))
        trace = [{"event": "tool", "name": "inspect_video_segments", "result": json.dumps(result)}]
        self.assertFalse(check_capabilities(EV, req.as_dict(), {}, trace))
        result["segments"][0]["segment_end_ms"] += 100
        trace[0]["result"] = json.dumps(result)
        self.assertEqual(check_capabilities(EV, req.as_dict(), {}, trace)[0]["code"], "segment_bounds_not_source")

    def test_peer_context_rejects_cross_campaign_and_exposes_axes(self):
        req = REQUESTS["case_106"]
        client = DS.deliveries(req.case_id, req.as_of)[0]["delivery_id"]
        result = compute.peer_context(DS, req, client, "delivery_2014")
        self.assertEqual(result["peer"]["ad_source"], "peer")
        self.assertIn("audience_settings", result["peer"])
        self.assertIn("client_success_event", result)
        self.assertIn("secondary_window_comparison", result)
        with self.assertRaises(ValueError):
            compute.peer_context(DS, req, client, "delivery_03")

    def test_exact_bounds_and_settlement_counterexample(self):
        clear = compute.unresolved_secondary(REQUESTS["case_642"], 98, 0, 100)
        blocked = compute.unresolved_secondary(REQUESTS["case_643"], 98, 1, 100)
        self.assertEqual((clear["lower_rate_pct"], clear["upper_rate_pct"], clear["max_additional_events_for_upper_limit"]), (0, 2, 2))
        self.assertTrue(clear["meets_limit_across_all_resolutions"])
        self.assertFalse(blocked["meets_limit_across_all_resolutions"])
        arm = {"participants": 16, "participants_per_day": 16, "available_participants": 17}
        result = compute.test_inventory([arm, arm], 0, "2026-02-22", 2, "2026-02-25", 22, 22)
        self.assertEqual(result["result_ready_on"], "2026-02-25")
        self.assertTrue(result["fits_budget"] and result["fits_deadline"] and result["fits_participants"])
        bad_arm = {**arm, "available_participants": 15, "participants_per_day": 15}
        bad = compute.test_inventory([arm, bad_arm], 0, "2026-02-22", 2, "2026-02-25", 22, 22)
        self.assertFalse(bad["fits_participants"] or bad["fits_deadline"])
        self.assertIsNone(compute.test_feasibility([5, 5], 0, 10, "2026-02-22", 1, None, "2026-02-25")["fits_deadline"])

    def test_conditional_forecast_and_uncertainty(self):
        req = REQUESTS["case_03"]
        delivery = next(d for d in DS.deliveries(req.case_id, req.as_of)
                        if (m := compute.cell_metrics(DS, req, d["ad_id"], d["scope_id"]))["primary"]["status"] == "confirmed"
                        and m["secondary"]["status"] == "confirmed")
        cell = {k: delivery[k] for k in ("ad_id", "scope_id")}
        result = compute.forecast_cell(DS, req, cell, 100, 0.95)
        self.assertEqual(result["status"], "projected")
        self.assertLess(result["outcomes"]["lower"], result["outcomes"]["estimate"])
        self.assertGreater(result["secondary"]["upper"], result["secondary"]["estimate"])
        self.assertEqual(compute.forecast_cell(DS, req, {**cell, "scope_id": "scope_0"}, 100, 0.95)["status"],
                         "insufficient_settled_primary_evidence")

    def test_duplicate_semantic_judgment_is_uncertain(self):
        bad = summarize({"criteria": [{"criterion": "test_design", "verdict": "fail"},
                                      {"criterion": "test_design", "verdict": "pass"}]})
        self.assertEqual(bad["overall"], "UNKNOWN")
        self.assertEqual(next(c for c in bad["criteria"] if c["criterion"] == "test_design")["verdict"], "unknown")

    def test_completed_arm_metrics_and_production_brief_independently_checked(self):
        req = REQUESTS["case_640"]
        comparison = compute.comparison_arms(DS, req, "ab-test_640")
        arm_results = comparison["arms"]
        comp = {"status": "analyzed", "comparison_id": "ab-test_640", "arms": [a["arm_id"] for a in arm_results],
                "finding": "Complete results for each arm.", "arm_results": arm_results}
        self.assertEqual(_check_comparisons(EV, req.as_dict(), {"comparisons_json": [comp]}), [])
        arm_results[0]["qualifying_outcomes"] += 1
        self.assertIn("arm_metrics_wrong", [f.code for f in _check_comparisons(EV, req.as_dict(), {"comparisons_json": [comp]})])
        r = arm_results[0]["outcome_reports"][0]
        brief = {"scene": "Show the order-tracking screen and point to the location checker.",
                 "copy": "Check your delivery location before ordering.", "cta": "Shop Now", "performance_evidence": [r]}
        creative = {"element": "first-order message", "proposed_change": "Make a delivery-check still.", "production_brief": brief}
        allocation = {"order": [], "shared_caps": [], "limit_policy": "in_force_at_deadline"}
        row, _ = plan.assemble(DS, req, {"allocation": allocation, "creative_recommendations": [creative],
                                         "evidence_refs": [{"source_id": r, "detail": "Trial outcome used in the brief"}]})
        parsed = {k: json.loads(row[k]) for k in ("creative_recommendations_json", "evidence_refs_json")}
        self.assertEqual(_check_creatives(EV, req.as_dict(), parsed), [])
        parsed["creative_recommendations_json"][0]["production_brief"] = {"scene": None, "copy": None}
        self.assertEqual(_check_creatives(EV, req.as_dict(), parsed)[0].code, "production_brief_missing_action")

    def test_local_usage_does_not_rebill_a_cached_transcript(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            asset = {"provenance": {"asr_model": "small"}, "streams": [{"asr_invocations": 2, "asr_decoder_tokens": 21}]}
            trace = [{"event": "tool", "name": "inspect_audio", "result": json.dumps({"assets": [a]})}
                     for a in (asset, {**asset, "cache_hit": True})]
            (folder / "case.jsonl").write_text("\n".join(json.dumps(e) for e in trace), encoding="utf-8")
            report = "\n".join(local_media_usage(folder))
            self.assertIn("2 completed decoder invocations", report)
            self.assertIn("21 decoded tokens returned", report)
            self.assertIn("1 cached asset reads", report)
