"""Case packet and the read-only tools the model can call (Responses API function tools, strict schemas).

The packet gives the model the request, the brief and an index of every client record visible at the
cutoff (2-6 deliveries per case, ~2-4k tokens). Tools add history, computation and real media:

  get_records          raw visible rows (report histories incl. funnel events, limits, comparison rows,
                       segments, ads incl. peers, peer benchmark deliveries)
  compute_cell_metrics pooled primary/secondary for ad x scope cells, with the model's report and value choices
  analyze_comparison   both arms of a completed A/B test, pooled, with its recorded design text
  inspect_creative     copy, cached factual observation and, on request, real image/video-frame bytes
  allocate             fills cells in the model's priority order under budget, caps, limits, blocks, shared caps
  test_feasibility     cost of both arms + fees vs money left after the rollout; timing vs a use-by date
  submit_plan          the final plan (see plan.py)

Every result is JSON; IDs in results are recorded as "retrieved" for the evaluator.
"""
from __future__ import annotations

import json
import re

from . import audio, booking, compute, creative_evidence, language, media
from .data import Dataset, Request

ID_KEYS = ("report_id", "delivery_id", "limit_id", "comparison_id", "segment_report_id", "scope_id", "ad_id")


def _nullable(t):
    return {"type": [t, "null"]}


def fn(name, desc, props, required=None):
    return {"type": "function", "name": name, "description": desc, "strict": True,
            "parameters": {"type": "object", "additionalProperties": False, "properties": props,
                           "required": required if required is not None else list(props)}}


CELL = {"type": "object", "additionalProperties": False, "required": ["ad_id", "scope_id", "value_per_outcome_usd", "outcome_report_ids"],
        "properties": {"ad_id": {"type": "string"}, "scope_id": {"type": "string"},
                       "value_per_outcome_usd": {**_nullable("number"), "description": "net_value only: per-outcome value from the request text when outcome_value_usd is blank"},
                       "outcome_report_ids": {"type": "array", "items": {"type": "string"},
                                              "description": "Optional: a specific visible report per delivery if the latest is not authoritative"}}}

ARM_INVENTORY = {"type": "object", "additionalProperties": False,
                 "required": ["participants", "participants_per_day", "available_participants", "media_usd_per_participant", "fixed_media_usd"],
                 "properties": {"participants": {"type": "integer"}, "participants_per_day": {"type": "integer"},
                                "available_participants": _nullable("integer"), "media_usd_per_participant": _nullable("number"),
                                "fixed_media_usd": _nullable("number")}}
INVENTORY_FIELDS = {"arms": {"type": "array", "items": ARM_INVENTORY}, "one_time_fees_usd": {"type": "number"},
                    "total_media_usd": _nullable("number"), "start_date": _nullable("string"), "review_days": _nullable("integer"),
                    "use_by_date": _nullable("string")}


def _object(props):
    return {"type": "object", "additionalProperties": False, "required": list(props), "properties": props}


STRINGS = {"type": "array", "items": {"type": "string"}}
BOOKING_FIELDS = {
    "options": {"type": "array", "items": _object({"option_id": {"type": "string"}, "source_id": {"type": "string"},
                     "legs": {"type": "array", "items": _object({"ad_id": {"type": "string"}, "scope_id": {"type": "string"},
                              "spend_usd": {"type": "number"}, "outcomes": {"type": "number"},
                              "secondary_numerator": _nullable("integer"), "secondary_denominator": _nullable("integer"),
                              "unit_contribution_usd": _nullable("number"), "incentive_usd": _nullable("number")})}})},
    "exclusive_sets": {"type": "array", "items": STRINGS, "description": "Each set permits at most one option. Use overlapping pairs when two standalone quotes may coexist but each conflicts with the bundle."},
    "shared_caps": {"type": "array", "items": _object({"scope_ids": STRINGS, "max_usd": {"type": "number"}, "source": {"type": "string"}})},
    "secondary_limits": {"type": "array", "items": _object({"scope_ids": STRINGS, "per_market": {"type": "boolean"},
                         "limit_pct": {"type": "number"}, "operator": {"type": "string", "enum": ["<=", ">="]}}),
                         "description": "Empty scope_ids selects all markets. Set per_market=false to pool counts; add a separate per_market=true constraint if requested."},
    "objective": {"type": "string", "enum": ["maximize_outcomes", "maximize_net_contribution", "minimize_cost_per_outcome"]}}

TOOLS = [
    fn("get_records", "Raw rows visible at the cutoff.", {
        "kind": {"type": "string", "enum": ["outcome_history", "secondary_history", "limits", "comparison_rows", "video_segments",
                                            "ads", "scopes", "peer_benchmarks"]},
        "ids": {"type": "array", "items": {"type": "string"},
                "description": "delivery ids (histories, segments), scope ids (limits, scopes), comparison ids, ad ids; [] = all for this case"}}),
    fn("compute_cell_metrics", "Pooled primary and secondary metrics for ad x scope cells at the cutoff.",
       {"cells": {"type": "array", "items": CELL}}),
    fn("analyze_comparison", "Completed A/B reconstruction with per-delivery counts, pooling validity, assignment records and observed payload differences. Do not pool overlapping or unverified cohorts.",
       {"comparison_id": {"type": "string"}}),
    fn("inspect_creative", "Ad copy, CTA and actual media in delivered catalog order. A gallery's cards are numbered from zero; null copy or CTA is unrecorded. Set include_images to see every still or "
                           "video-frame bytes; frames_ms picks video timestamps (max 6 per video).",
       {"ad_id": {"type": "string"}, "include_images": {"type": "boolean"}, "frames_ms": {"type": "array", "items": {"type": "integer"}}}),
    fn("inspect_image_region", "Inspect original-resolution pixels or render a non-destructive production crop. box_bps is [left,top,right,bottom] on 0–10000; null is the whole image. "
                               "Example: [0,0,10000,7600] is the top 76%. Diagnostic regions do not confer production permission.",
       {"ad_id": {"type": "string"}, "scope_id": _nullable("string"), "asset_index": {"type": "integer"},
        "box_bps": {"type": ["array", "null"], "items": {"type": "integer"}}, "production_crop": {"type": "boolean"},
        "include_ocr": {"type": "boolean"}}),
    fn("resolve_placement_authority", "Read the placement record in force at the deadline, earlier revisions, future clearance and exact request terms.",
       {"ad_id": {"type": "string"}, "scope_id": {"type": "string"}}),
    fn("inspect_audio", "Extract actual video audio locally. Return tracks, timestamped silence and speech, an uncertain transcript "
                        "and spoken languages. Null bounds select the whole clip; transcribe=false measures audio signal only.",
       {"ad_id": {"type": "string"}, "start_ms": _nullable("integer"), "end_ms": _nullable("integer"),
        "transcribe": {"type": "boolean"}}),
    fn("inspect_language", "Identify languages from actual ad copy and optional local OCR/audio. Independently read the target scope's "
                           "recorded language and compare each modality. Never derives language from geography.",
       {"ad_id": {"type": "string"}, "scope_id": {"type": "string"}, "include_on_screen": {"type": "boolean"},
        "include_audio": {"type": "boolean"}, "frames_ms": {"type": "array", "items": {"type": "integer"}}}),
    fn("inspect_video_segments", "Inspect footage for a delivery, distinguish the covered playback window from full source duration, and seek original-source timestamps only within evidence-backed ranges. "
                                 "Use frames_ms=[] to sample each reported segment. Request frames near the clause or cue you need to verify.",
       {"delivery_id": {"type": "string"}, "include_images": {"type": "boolean"}, "frames_ms": {"type": "array", "items": {"type": "integer"}}}),
    fn("compare_peer_context", "Compare one peer or named reference delivery with one client delivery: goal/event, audience settings, report definitions "
                              "and measurement windows. Unknown axes need evidence before treating peer numbers as a benchmark.",
       {"client_delivery_id": {"type": "string"}, "peer_delivery_id": {"type": "string"}}),
    fn("forecast_cell", "Conditional forecast from a specific settled historical cell at proposed spend. Returns expected outcomes, "
                        "primary and secondary bounds, assumptions, and what would invalidate the estimate.",
       {"cell": CELL, "planned_spend_usd": {"type": "number"}, "confidence": {"type": "number"}}),
    fn("bound_unresolved_secondary", "Exact lower/upper rates and tolerance for a fixed cohort if each unresolved member "
                                    "can add at most one event. Supply counts from the request and its audit record.",
       {"reviewed": {"type": "integer"}, "observed_events": {"type": "integer"}, "fixed_cohort": {"type": "integer"}}),
    fn("project_booking", "Deterministic projection from historical spend and qualifying outcomes, optional floor rounding, signed contribution, incentives and incremental cost. Returns break-even sensitivity.",
       {"historical_spend": {"type": "number"}, "historical_outcomes": {"type": "number"}, "booking_spend": {"type": "number"},
        "contribution_per_outcome": _nullable("number"), "incentive_per_outcome": {"type": "number"}, "incremental_cost": {"type": "number"},
        "round_down": {"type": "boolean"}}),
    fn("optimize_bookings", "Choose whole fixed quotes or multi-market packages without prorating. Supply sourced projections, overlap exclusions, shared caps and pooled versus per-market guardrails. "
                            "If funding these fixed bookings, submit the same problem in allocation.booking_plan.", BOOKING_FIELDS),
    fn("allocate", "Fill cells in YOUR priority order under the budget, scope caps, ad limits, your per-cell max, booking increments "
                   "and shared caps. Returns amounts and the binding constraint per cell.", {
        "order": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                             "required": ["ad_id", "scope_id", "max_usd", "increment_usd"],
                                             "properties": {"ad_id": {"type": "string"}, "scope_id": {"type": "string"},
                                                            "max_usd": _nullable("number"), "increment_usd": _nullable("number")}}},
        "shared_caps": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["scope_ids", "max_usd", "source"],
                                                   "properties": {"scope_ids": {"type": "array", "items": {"type": "string"}},
                                                                  "max_usd": {"type": "number"}, "source": {"type": "string"}}}},
        "limit_policy": {"type": "string", "enum": ["in_force_at_deadline", "latest_visible", "strictest_visible"]}}),
    fn("test_feasibility", "Use for separate quoted arm prices. Supply a price for each of at least two arms. If the signed price is a single slot total, use test_inventory with total_media_usd.", {
        "arm_media_usd": {"type": "array", "items": {"type": "number"}, "description": "One media price per arm; pass both arms."}, "one_time_fees_usd": {"type": "number"},
        "start_date": _nullable("string"), "delivery_days": _nullable("integer"), "review_days": _nullable("integer"),
        "use_by_date": _nullable("string")}),
    fn("test_inventory", "Compute participants, media plus fees, and delivery and settlement for priced arms "
                          "running in parallel. Uses the money left after allocate. Call for each inventory option you consider.",
       INVENTORY_FIELDS),
]


def case_packet(ds: Dataset, req: Request) -> dict:
    scopes = ds.scopes(req.case_id)
    ads = ds.campaign_ads(req.campaign_id)
    dels = ds.deliveries(req.case_id, req.as_of)
    ids = [d["delivery_id"] for d in dels]
    oh = ds.outcome_history(ids, req.as_of, req.success_event)
    secondary = ds.secondary_history(ids, req.as_of)
    sh = [row for row in secondary if row["metric"] == req.secondary_metric]
    other = [row for row in secondary if row["metric"] != req.secondary_metric]
    seg = {s["delivery_id"] for s in ds.segments(ids, req.as_of)}
    brief = ds.brief(req.campaign_id)

    def versions(rows, d):
        return [{k: r[k] for k in r if k != "delivery_id"} for r in rows if r["delivery_id"] == d]
    deliveries = []
    for d in dels:
        deliveries.append({**d, "success_event_reports": versions(oh, d["delivery_id"]),
                           "secondary_reports": versions(sh, d["delivery_id"]), "has_video_segments": d["delivery_id"] in seg})
        if related := versions(other, d["delivery_id"]):
            deliveries[-1]["other_secondary_reports"] = related
    return {
        "request": req.as_dict(),
        "brief": brief["text"] if brief else None,
        "client_scopes": scopes,
        "campaign_ads": [{"ad_id": a["ad_id"], "ad_copy": a["ad_copy"], "cta": a["cta"],
                          "media": [m for m in (a["media_path"] or "").split("\n") if m]} for a in ads if a["ad_source"] == "campaign"],
        "peer_ads": [a["ad_id"] for a in ads if a["ad_source"] == "peer"],
        "deliveries": deliveries,
        "ad_limits_visible": ds.limits([s["scope_id"] for s in scopes], req.as_of),
        "completed_comparisons": ds.comparisons_for(ids, req.as_of),
        "notes": ["All rows are filtered to the cutoff (reported_on / delivery_date <= as_of).",
                  "Report lists are ordered oldest to newest; a NULL count with settles_on means pending; 0 is a measured zero."],
    }


class Toolbox:
    def __init__(self, ds: Dataset, req: Request, obs_cache: media.ObservationCache | None = None, obs_model: str | None = None,
                 observer=None):
        self.ds, self.req = ds, req
        self.obs_cache, self.obs_model, self.observer = obs_cache, obs_model, observer
        self.retrieved: set[str] = set()
        self.last_allocation: dict | None = None
        self.calls: list[dict] = []

    def _record_ids(self, obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in ID_KEYS and isinstance(v, str):
                    self.retrieved.add(v)
                else:
                    self._record_ids(v)
        elif isinstance(obj, list):
            for x in obj:
                self._record_ids(x)
        elif isinstance(obj, str) and re.fullmatch(r"(outcome-report|secondary-report|ad-limit|ab-test|video-segment|delivery|scope|ad)_\d+", obj):
            self.retrieved.add(obj)

    def dispatch(self, name: str, args: dict) -> tuple[str, list[dict]]:
        """Returns (json text, extra content parts such as images)."""
        images: list[dict] = []
        try:
            if name == "get_records":
                result = self.get_records(args["kind"], args.get("ids") or [])
            elif name == "compute_cell_metrics":
                result = [compute.cell_metrics(self.ds, self.req, c["ad_id"], c["scope_id"], c.get("value_per_outcome_usd"),
                                               c.get("outcome_report_ids") or None) for c in args["cells"]]
            elif name == "analyze_comparison":
                result = compute.comparison_arms(self.ds, self.req, args["comparison_id"])
            elif name == "inspect_creative":
                result, images = self.inspect_creative(args["ad_id"], bool(args.get("include_images")), args.get("frames_ms") or [])
            elif name == "inspect_image_region":
                result, images = creative_evidence.inspect_region(self.ds, self.req, **args)
            elif name == "resolve_placement_authority":
                result = creative_evidence.placement_authority(self.ds, self.req, args["ad_id"], args["scope_id"])
            elif name == "inspect_audio":
                result = self.inspect_audio(args["ad_id"], args.get("start_ms"), args.get("end_ms"), args["transcribe"])
            elif name == "inspect_language":
                result = self.inspect_language(args["ad_id"], args["scope_id"], args["include_on_screen"],
                                               args["include_audio"], args["frames_ms"])
            elif name == "inspect_video_segments":
                result, images = self.inspect_video_segments(args["delivery_id"], args["include_images"], args.get("frames_ms"))
            elif name == "compare_peer_context":
                result = compute.peer_context(self.ds, self.req, args["client_delivery_id"], args["peer_delivery_id"])
            elif name == "forecast_cell":
                result = compute.forecast_cell(self.ds, self.req, args["cell"], args["planned_spend_usd"], args["confidence"])
            elif name == "bound_unresolved_secondary":
                result = compute.unresolved_secondary(self.req, args["reviewed"], args["observed_events"], args["fixed_cohort"])
            elif name == "project_booking":
                result = booking.projection(**args)
            elif name == "optimize_bookings":
                result = booking.optimize(self.ds, self.req, **args)
                self.last_allocation = {"args": args, "result": result}
            elif name == "allocate":
                result = compute.allocate(self.ds, self.req, args["order"], args.get("shared_caps") or [],
                                          args.get("limit_policy") or "in_force_at_deadline")
                self.last_allocation = {"args": args, "result": result}
            elif name in {"test_feasibility", "test_inventory"}:
                if self.last_allocation is None:
                    result = {"error": "call allocate first; the test budget is what the rollout leaves"}
                else:
                    remaining = self.last_allocation["result"]["unallocated_budget_usd"]
                    start = args.get("start_date") or self.req.decision_deadline
                    fees = args.get("one_time_fees_usd") or 0
                    if name == "test_inventory":
                        result = compute.test_inventory(args["arms"], fees, start, args.get("review_days"), args.get("use_by_date"),
                                                        remaining, args.get("total_media_usd"))
                    else:
                        result = compute.test_feasibility(args["arm_media_usd"], fees, remaining, start, args.get("delivery_days"),
                                                          args.get("review_days"), args.get("use_by_date"))
            else:
                result = {"error": f"unknown tool {name}"}
        except Exception as e:  # tool errors go back to the model, they do not crash the case
            from .agent import is_account_error
            if is_account_error(e):
                raise
            result = {"error": f"{type(e).__name__}: {e}"}
        self._record_ids(result)
        self.calls.append({"tool": name, "args": args, "n_images": len(images)})
        return json.dumps(result, ensure_ascii=False, default=str), images

    def get_records(self, kind: str, ids: list[str]):
        ds, req = self.ds, self.req
        case_dels = [d["delivery_id"] for d in ds.deliveries(req.case_id, req.as_of)]
        scope_ids = [s["scope_id"] for s in ds.scopes(req.case_id)]
        if kind == "outcome_history":
            return ds.outcome_history(ids or case_dels, req.as_of)
        if kind == "secondary_history":
            return ds.secondary_history(ids or case_dels, req.as_of)
        if kind == "limits":
            return ds.limits(ids or scope_ids, req.as_of)
        if kind == "comparison_rows":
            return [r for c in (ids or ds.comparisons_for(case_dels, req.as_of)) for r in ds.comparison(c, req.as_of)]
        if kind == "video_segments":
            return ds.segments(ids or case_dels, req.as_of)
        if kind == "ads":
            return [a for a in (ds.ad(i) for i in ids) if a and a["campaign_id"] == req.campaign_id] if ids else ds.campaign_ads(req.campaign_id)
        if kind == "scopes":
            return [s for s in (ds.scope(i) for i in ids) if s] if ids else ds.scopes(req.case_id)
        if kind == "peer_benchmarks":
            peers = ds.peer_deliveries(req.campaign_id, req.as_of)
            pid = [p["delivery_id"] for p in peers]
            return {"peer_deliveries": peers, "outcome_reports": ds.outcome_history(pid, req.as_of),
                    "secondary_reports": ds.secondary_history(pid, req.as_of)}
        return {"error": f"unknown kind {kind}"}

    def inspect_creative(self, ad_id: str, include_images: bool, frames_ms: list[int]):
        a = self.ds.ad(ad_id)
        if a is None or a["campaign_id"] != self.req.campaign_id:
            return {"error": f"{ad_id} is not an ad of this campaign"}, []
        paths = [m for m in (a["media_path"] or "").split("\n") if m]
        assets, images = [], []
        for index, rel in enumerate(paths):
            p = self.ds.media_path(rel)
            info = {"path": rel, "asset_index": index, "sha256": media.sha256(p), "kind": "video" if rel.lower().endswith(".mp4") else "image"}
            if info["kind"] == "video":
                info["duration_ms"] = media.container_duration_ms(str(p))
                info["picture_duration_ms"] = media.video_duration_ms(str(p))
                info["audio_inspection"] = "Use inspect_audio for track, signal, and timestamped speech evidence."
            if self.obs_cache is not None and self.obs_model:
                obs = self.obs_cache.get(media.sha256(p), self.obs_model)
                if obs is None and self.observer is not None:
                    obs = self.observer(rel)
                if obs and obs.get("provenance", {}).get("completeness") == "unavailable":
                    info["observation_failure"] = obs["provenance"].get("attempts", [])
                info["observation"] = obs["observation"] if obs else None
                info["observation_provenance"] = obs["provenance"] if obs else None
            assets.append(info)
            if include_images:
                if info["kind"] == "image":
                    images += [{"type": "input_text", "text": f"{ad_id} image {rel} (card {index + 1} of {len(paths)}, asset_index={index})"},
                               {"type": "input_image", "image_url": media.data_url(media.image_jpeg(p))}]
                else:
                    times = (frames_ms or media.default_frame_times(info["picture_duration_ms"], 4))[:6]
                    for t in times:
                        actual = media.frame_seek_ms(t, info["picture_duration_ms"])
                        images += [{"type": "input_text", "text": f"{ad_id} video {rel} seek {actual} ms (requested {t} ms)"},
                                   {"type": "input_image", "image_url": media.data_url(media.video_frame_jpeg(p, actual))}]
        return {"ad_id": ad_id, "ad_copy": a["ad_copy"], "cta": a["cta"], "ad_source": a["ad_source"], "assets": assets,
                "asset_count": len(assets), "asset_order": "catalog_sequence",
                "images_attached": len([i for i in images if i["type"] == "input_image"])}, images

    def _campaign_ad(self, ad_id: str) -> dict:
        ad = self.ds.ad(ad_id)
        if not ad or ad["campaign_id"] != self.req.campaign_id:
            raise ValueError(f"{ad_id} is not an ad of this campaign")
        return ad

    def inspect_audio(self, ad_id: str, start_ms: int | None, end_ms: int | None, transcribe: bool) -> dict:
        ad = self._campaign_ad(ad_id)
        paths = [p for p in (ad["media_path"] or "").splitlines() if p.lower().endswith(".mp4")]
        results = []
        for rel in paths:
            path = self.ds.media_path(rel)
            try:
                duration = media.container_duration_ms(str(path))
                folder = self.obs_cache.folder / "audio" if self.obs_cache else None
                results.append(audio.inspect_audio(path, rel, duration, start_ms or 0, end_ms, transcribe, folder))
            except (ValueError, OSError, RuntimeError) as exc:
                results.append({"status": "audio_inspection_failed", "path": rel, "error": str(exc)})
        return {"ad_id": ad_id, "status": "video_assets" if paths else "no_video_asset", "assets": results}

    def inspect_language(self, ad_id, scope_id, include_on_screen, include_audio, frames_ms):
        ad = self._campaign_ad(ad_id)
        scope = self.ds.scope(scope_id)
        if not scope or scope["case_id"] != self.req.case_id:
            raise ValueError(f"{scope_id} is not a client scope of this case")
        setting = scope["language"]

        def compared(detection):
            return {**detection, "compatibility": language.audience_compatibility(
                setting, detection.get("languages", []), detection["status"])}

        copy = [dict(field=field, text=ad[field], **compared(language.text_language(ad[field] or "")))
                for field in ("ad_copy", "cta")]
        screen = []
        if include_on_screen:
            for rel in (ad["media_path"] or "").splitlines():
                path = self.ds.media_path(rel)
                digest = media.sha256(path)
                video = rel.lower().endswith(".mp4")
                if video:
                    duration = media.video_duration_ms(str(path))
                    times = sorted({media.frame_seek_ms(t, duration)
                                    for t in (frames_ms or media.default_frame_times(duration, 4))[:6]})
                else:
                    times = [None]
                for t in times:
                    jpeg = media.image_jpeg(path) if t is None else media.video_frame_jpeg(path, t)
                    read = language.ocr(jpeg)
                    if "language" in read:
                        read["language"] = compared(read["language"])
                    screen.append({"path": rel, "sha256": digest, "frame_seek_ms": t, **read})
        spoken = self.inspect_audio(ad_id, None, None, True) if include_audio else None
        for asset in (spoken or {}).get("assets", []):
            for stream in asset.get("streams", []):
                decision = compared({"languages": stream.get("languages", []),
                                     "status": stream.get("spoken_language_status", stream["speech_status"])})
                stream["compatibility"] = decision["compatibility"]
        return {"ad_id": ad_id, "audience": {"scope_id": scope_id, "language_setting": setting,
                                               "source": "case_scopes.language", "country": scope["country"]},
                "copy": copy, "screen_examined": include_on_screen, "on_screen": screen, "spoken": spoken}

    def inspect_video_segments(self, delivery_id, include_images, frames_ms=None):
        delivery = next((d for d in self.ds.deliveries(self.req.case_id, self.req.as_of)
                         if d["delivery_id"] == delivery_id), None)
        if not delivery:
            raise ValueError(f"{delivery_id} is not a visible delivery of this case")
        ad = self._campaign_ad(delivery["ad_id"])
        paths = [p for p in (ad["media_path"] or "").splitlines() if p.lower().endswith(".mp4")]
        segments = self.ds.segments([delivery_id], self.req.as_of)
        result = {"delivery_id": delivery_id, "ad_id": ad["ad_id"], "segments": segments, "video_paths": paths}
        if len(paths) != 1:
            return {**result, "status": "ambiguous_video_link" if paths else "no_video_link"}, []
        rel = paths[0]
        path = self.ds.media_path(rel)
        duration = media.container_duration_ms(str(path))
        picture_duration = media.video_duration_ms(str(path))
        design = [r for cid in self.ds.comparisons_for([delivery_id], self.req.as_of)
                  for r in self.ds.comparison(cid, self.req.as_of) if r['delivery_id'] == delivery_id]
        payload = creative_evidence.delivery_payload(self.ds, self.req, delivery, design)
        result['playback'] = payload['playback']
        requested_frames = set(frames_ms or [])
        if len(requested_frames) > 12:
            raise ValueError('request at most 12 original-source frame timestamps')
        result['frames_outside_reported_ranges_ms'] = sorted(t for t in requested_frames if not any(
            s['segment_start_ms'] <= t < s['segment_end_ms'] <= duration for s in segments))
        images = []
        for s in segments:
            start, end = s["segment_start_ms"], s["segment_end_ms"]
            s["valid_original_video_window"] = 0 <= start < end <= duration
            if include_images and s["valid_original_video_window"]:
                s["frames_ms"] = []
                selected = ({t for t in requested_frames if start <= t < end} if requested_frames else {start, (start + end) // 2})
                for requested in sorted(selected):
                    frame = media.frame_inside_window(path, requested, end)
                    if not frame or frame[0] in s["frames_ms"]:
                        continue
                    actual, jpeg = frame
                    s["frames_ms"].append(actual)
                    images += [{"type": "input_text", "text": f"{ad['ad_id']} video {rel} presented frame {actual} ms "
                                                                   f"(seek {requested} ms) within {s['segment_report_id']} [{start},{end})"},
                               {"type": "input_image", "image_url": media.data_url(jpeg)}]
        return {**result, "status": "linked", "duration_ms": duration, "picture_duration_ms": picture_duration,
                "sha256": media.sha256(path)}, images
