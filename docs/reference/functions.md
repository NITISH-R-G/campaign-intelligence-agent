# Source functions and entry points

Extracted with Python AST from the selected freeze. Links target byte-identical published files. Nested functions include the lexical owner. Details are taken from source docstrings when available.

## code/campaign/agent.py

| Line | Signature | Description |
| --- | --- | --- |
| [35](../../code/campaign/agent.py#L35) | `is_account_error(e: BaseException) -> bool` |  |
| [65](../../code/campaign/agent.py#L65) | `_sha(obj) -> str` |  |
| [70](../../code/campaign/agent.py#L70) | `versions(cfg: 'AgentConfig') -> dict` | What produced this trace: hashes of the decision code, prompts and tool schemas, and the loop settings. |
| [80](../../code/campaign/agent.py#L80) | `_dump(item) -> dict` |  |
| [89](../../code/campaign/agent.py#L89) | `Trace.__init__(self, path: Path \| None)` |  |
| [93](../../code/campaign/agent.py#L93) | `Trace.add(self, event: str, **kw)` |  |
| [101](../../code/campaign/agent.py#L101) | `observable(item)` | One input item as the trace keeps it: exactly what was sent, except that image pixels become their hash (the text |
| [114](../../code/campaign/agent.py#L114) | `_strip_images(parts)` |  |
| [124](../../code/campaign/agent.py#L124) | `run_case(guard, ds: Dataset, req: Request, cfg: AgentConfig, trace: Trace, toolbox: Toolbox, keep_back: Callable[[], float]=lambda: 0.0) -> dict` |  |
| [142](../../code/campaign/agent.py#L142) | `run_case.flush()` |  |
| [148](../../code/campaign/agent.py#L148) | `run_case.done(reason_if_none: str)` |  |
| [333](../../code/campaign/agent.py#L333) | `_truncated_call(out: list[dict]) -> bool` | True when the response holds no usable function call because the last one was cut off (unparseable JSON). |
| [345](../../code/campaign/agent.py#L345) | `decision_fp(row: dict) -> tuple` | What a reviewer must not degrade without evidence: which cells get how much money, and each reported metric's |
| [354](../../code/campaign/agent.py#L354) | `_degrades(prev: tuple, new: tuple) -> list[str]` | Decision changes from prev to new: any allocation change, or a metric that was settled and no longer is. |
| [367](../../code/campaign/agent.py#L367) | `_only_adds(prev: tuple, new: tuple) -> bool` | True when the revision keeps every funded amount and every settled metric and only puts more money to work. |
| [379](../../code/campaign/agent.py#L379) | `_decision_backing(prev: dict) -> list[str]` | Evidence on the revised candidate's review that bears on the DECISION: code sufficiency questions about which cells |
| [392](../../code/campaign/agent.py#L392) | `select_candidate(cands: list[dict]) -> dict` | Evidence-backed candidate selection (replaces "fewest reviewer complaints"). |
| [425](../../code/campaign/agent.py#L425) | `_finish(ds: Dataset, req: Request, trace: Trace, last, reason: str) -> dict` |  |
| [437](../../code/campaign/agent.py#L437) | `sanitize(ds: Dataset, req: Request, plan: dict, issues: list[str])` | Remove the parts of the model's own plan that failed verification, then re-verify. No new decisions are made. |

## code/campaign/audio.py

| Line | Signature | Description |
| --- | --- | --- |
| [25](../../code/campaign/audio.py#L25) | `_event_model_digest(model)` |  |
| [29](../../code/campaign/audio.py#L29) | `audio_events(samples, start_ms, model)` |  |
| [50](../../code/campaign/audio.py#L50) | `_with_events(result, path, cache_dir)` |  |
| [78](../../code/campaign/audio.py#L78) | `_store_observation(path, result)` |  |
| [86](../../code/campaign/audio.py#L86) | `audio_streams(path: Path) -> list[dict]` |  |
| [96](../../code/campaign/audio.py#L96) | `extract_audio(path: Path, stream_index: int, end_ms: int, start_ms: int=0)` | Decode actual samples, filling presentation timestamp gaps, then slice the requested bounds. |
| [110](../../code/campaign/audio.py#L110) | `waveform(samples, start_ms: int) -> dict` |  |
| [113](../../code/campaign/audio.py#L113) | `waveform.dbfs(amplitude)` |  |
| [136](../../code/campaign/audio.py#L136) | `_model(name: str)` |  |
| [142](../../code/campaign/audio.py#L142) | `transcribe_audio(samples, start_ms: int, model_name: str) -> dict` |  |
| [181](../../code/campaign/audio.py#L181) | `inspect_audio(path: Path, rel: str, duration_ms: int, start_ms: int=0, end_ms: int \| None=None, transcribe: bool=True, cache_dir: Path \| None=None) -> dict` |  |

## code/campaign/booking.py

| Line | Signature | Description |
| --- | --- | --- |
| [9](../../code/campaign/booking.py#L9) | `_decimal(value)` |  |
| [16](../../code/campaign/booking.py#L16) | `_money(value)` |  |
| [23](../../code/campaign/booking.py#L23) | `projection(historical_spend, historical_outcomes, booking_spend, contribution_per_outcome, incentive_per_outcome, incremental_cost, round_down)` |  |
| [45](../../code/campaign/booking.py#L45) | `optimize(ds, req, options, exclusive_sets, shared_caps, secondary_limits, objective)` | Exact enumeration of the short signed option menus. The caller supplies the quote fields and scope of each rule. |
| [103](../../code/campaign/booking.py#L103) | `optimize.evaluate(names)` |  |

## code/campaign/compute.py

| Line | Signature | Description |
| --- | --- | --- |
| [19](../../code/campaign/compute.py#L19) | `_latest(rows: list[dict], key: str) -> dict[str, dict]` |  |
| [32](../../code/campaign/compute.py#L32) | `authoritative(rows: list[dict]) -> dict` | rows: visible reports of one delivery and event, oldest first. |
| [38](../../code/campaign/compute.py#L38) | `additional_secondary(ds, req, delivery_ids)` | Keep independent funnel and safety snapshots separate from the request's primary guardrail. |
| [62](../../code/campaign/compute.py#L62) | `explicit_pending_deferral(question)` |  |
| [67](../../code/campaign/compute.py#L67) | `cell_metrics(ds: Dataset, req: Request, ad_id: str, scope_id: str, value_per_outcome: float \| None=None, outcome_report_ids: list[str] \| None=None) -> dict` | Pooled metrics for one ad x scope at the cutoff. |
| [160](../../code/campaign/compute.py#L160) | `comparison_arms(ds: Dataset, req: Request, comparison_id: str) -> dict` |  |
| [235](../../code/campaign/compute.py#L235) | `limit_in_force(limits: list[dict], deadline: str, policy: str) -> dict \| None` | limits: visible versions for one cell. Policies (the model chooses; the default is the documented assumption): |
| [250](../../code/campaign/compute.py#L250) | `allocate(ds: Dataset, req: Request, order: list[dict], shared_caps: list[dict] \| None=None, limit_policy: str='in_force_at_deadline') -> dict` | Fill cells in the model's priority order. Each cell gets |
| [313](../../code/campaign/compute.py#L313) | `test_feasibility(arm_media_usd: list[float], one_time_fees_usd: float, available_usd: float, start_date: str, delivery_days: int \| None=None, review_days: int \| None=None, use_by_date: str \| None=None) -> dict` |  |
| [331](../../code/campaign/compute.py#L331) | `peer_context(ds: Dataset, req: Request, client_delivery_id: str, peer_delivery_id: str) -> dict` |  |
| [344](../../code/campaign/compute.py#L344) | `peer_context.evidence(delivery)` |  |
| [360](../../code/campaign/compute.py#L360) | `peer_context.latest_window(side)` |  |
| [367](../../code/campaign/compute.py#L367) | `peer_context.timing_sources(side)` |  |
| [395](../../code/campaign/compute.py#L395) | `forecast_cell(ds: Dataset, req: Request, cell: dict, planned_spend_usd: float, confidence: float) -> dict` |  |
| [418](../../code/campaign/compute.py#L418) | `forecast_cell.interval(point, low, high, method)` |  |
| [451](../../code/campaign/compute.py#L451) | `unresolved_secondary(req: Request, reviewed: int, observed_events: int, fixed_cohort: int) -> dict` | Exact identification bounds when each unresolved participant can add at most one event. |
| [468](../../code/campaign/compute.py#L468) | `test_inventory(arms: list[dict], fees_usd: float, start_on: str, review_days: int \| None, use_by: str \| None, remaining: float, total_media_usd: float \| None=None) -> dict` | Parallel arm delivery, followed by the requested review window for the slower arm. |

## code/campaign/creative_evidence.py

| Line | Signature | Description |
| --- | --- | --- |
| [16](../../code/campaign/creative_evidence.py#L16) | `locks_delivered_package(limit)` | Identify signed text that approves the delivered asset, caption and CTA together. |
| [23](../../code/campaign/creative_evidence.py#L23) | `signed_image_format(limit)` |  |
| [32](../../code/campaign/creative_evidence.py#L32) | `placement_authority(ds, req, ad_id, scope_id)` |  |
| [48](../../code/campaign/creative_evidence.py#L48) | `crop_clearance(req, authority, box)` |  |
| [69](../../code/campaign/creative_evidence.py#L69) | `raster_region(path, digest, box)` | Decode the original pixels, apply EXIF orientation, crop losslessly in normalized basis points. |
| [87](../../code/campaign/creative_evidence.py#L87) | `inspect_region(ds, req, ad_id, scope_id, asset_index, box_bps, production_crop, include_ocr)` |  |
| [113](../../code/campaign/creative_evidence.py#L113) | `playback_evidence(segments, duration, context='')` | Report the observed union, keeping the completeness of the delivery record explicit. |
| [140](../../code/campaign/creative_evidence.py#L140) | `delivery_payload(ds, req, delivery, records=())` |  |
| [159](../../code/campaign/creative_evidence.py#L159) | `compare_payloads(ds, req, rows, case_deliveries)` |  |
| [164](../../code/campaign/creative_evidence.py#L164) | `compare_payloads.values(key, payload)` |  |
| [214](../../code/campaign/creative_evidence.py#L214) | `cohort_pooling(rows)` | Apply the recorded assignment audit before using combined unique-subject counts. |

## code/campaign/data.py

| Line | Signature | Description |
| --- | --- | --- |
| [29](../../code/campaign/data.py#L29) | `_authorizer(op, *_)` |  |
| [50](../../code/campaign/data.py#L50) | `Request.from_row(cls, r: dict) -> 'Request'` |  |
| [51](../../code/campaign/data.py#L51) | `Request.from_row.num(v)` |  |
| [59](../../code/campaign/data.py#L59) | `Request.as_dict(self) -> dict` |  |
| [63](../../code/campaign/data.py#L63) | `read_requests(path: Path) -> list[Request]` |  |
| [75](../../code/campaign/data.py#L75) | `Dataset.__init__(self, root: Path)` |  |
| [84](../../code/campaign/data.py#L84) | `Dataset._conn(self) -> sqlite3.Connection` |  |
| [97](../../code/campaign/data.py#L97) | `Dataset.q(self, sql: str, args: tuple \| dict=()) -> list[dict]` |  |
| [100](../../code/campaign/data.py#L100) | `Dataset._load_briefs(self) -> dict[str, dict]` |  |
| [110](../../code/campaign/data.py#L110) | `Dataset.brief(self, campaign_id: str) -> dict \| None` |  |
| [113](../../code/campaign/data.py#L113) | `Dataset.scopes(self, case_id: str) -> list[dict]` |  |
| [116](../../code/campaign/data.py#L116) | `Dataset.scope(self, scope_id: str) -> dict \| None` |  |
| [120](../../code/campaign/data.py#L120) | `Dataset.campaign_ads(self, campaign_id: str, source: str \| None=None) -> list[dict]` |  |
| [124](../../code/campaign/data.py#L124) | `Dataset.ad(self, ad_id: str) -> dict \| None` |  |
| [129](../../code/campaign/data.py#L129) | `Dataset.deliveries(self, case_id: str, as_of: str) -> list[dict]` |  |
| [133](../../code/campaign/data.py#L133) | `Dataset.deliveries_for(self, ad_id: str, scope_id: str, as_of: str) -> list[dict]` |  |
| [137](../../code/campaign/data.py#L137) | `Dataset.delivery(self, delivery_id: str, as_of: str) -> dict \| None` |  |
| [141](../../code/campaign/data.py#L141) | `Dataset.outcome_history(self, delivery_ids: list[str], as_of: str, event: str \| None=None) -> list[dict]` |  |
| [152](../../code/campaign/data.py#L152) | `Dataset.secondary_history(self, delivery_ids: list[str], as_of: str, metric: str \| None=None) -> list[dict]` |  |
| [163](../../code/campaign/data.py#L163) | `Dataset.limits(self, scope_ids: list[str], as_of: str) -> list[dict]` |  |
| [170](../../code/campaign/data.py#L170) | `Dataset.comparisons_for(self, delivery_ids: list[str], as_of: str) -> list[str]` |  |
| [178](../../code/campaign/data.py#L178) | `Dataset.comparison(self, comparison_id: str, as_of: str) -> list[dict]` |  |
| [182](../../code/campaign/data.py#L182) | `Dataset.segments(self, delivery_ids: list[str], as_of: str) -> list[dict]` |  |
| [189](../../code/campaign/data.py#L189) | `Dataset.peer_deliveries(self, campaign_id: str, as_of: str) -> list[dict]` | Peer ads related to this campaign and their deliveries into peer scopes (case_id IS NULL). |
| [197](../../code/campaign/data.py#L197) | `Dataset.media_path(self, rel: str) -> Path` |  |
| [215](../../code/campaign/data.py#L215) | `Dataset.resolve(self, source_id: str) -> list[dict]` |  |

## code/campaign/language.py

| Line | Signature | Description |
| --- | --- | --- |
| [15](../../code/campaign/language.py#L15) | `_detector()` |  |
| [21](../../code/campaign/language.py#L21) | `lang_code(value: str \| None) -> str \| None` |  |
| [26](../../code/campaign/language.py#L26) | `text_language(text: str) -> dict` |  |
| [39](../../code/campaign/language.py#L39) | `text_language.classify(chunk)` |  |
| [73](../../code/campaign/language.py#L73) | `audience_compatibility(setting: str \| None, languages: list[str], status: str) -> str` |  |
| [88](../../code/campaign/language.py#L88) | `_ocr_detector()` |  |
| [94](../../code/campaign/language.py#L94) | `ocr_language(observed: str) -> dict` | Classify supported lines without letting isolated OCR glyphs establish a language. |
| [106](../../code/campaign/language.py#L106) | `ocr_language.scripts(text)` |  |
| [112](../../code/campaign/language.py#L112) | `ocr_language.identify(fragment)` |  |
| [141](../../code/campaign/language.py#L141) | `ocr(jpeg: bytes) -> dict` |  |

## code/campaign/media.py

| Line | Signature | Description |
| --- | --- | --- |
| [43](../../code/campaign/media.py#L43) | `sha256(path: Path) -> str` |  |
| [51](../../code/campaign/media.py#L51) | `_ffmpeg() -> str` |  |
| [57](../../code/campaign/media.py#L57) | `video_duration_ms(path: str) -> int` |  |
| [64](../../code/campaign/media.py#L64) | `container_duration_ms(path: str) -> int` |  |
| [73](../../code/campaign/media.py#L73) | `_jpeg(img) -> bytes` |  |
| [82](../../code/campaign/media.py#L82) | `image_jpeg(path: Path) -> bytes` |  |
| [88](../../code/campaign/media.py#L88) | `frame_seek_ms(at_ms: int, duration_ms: int) -> int` |  |
| [92](../../code/campaign/media.py#L92) | `video_frame_jpeg(path: Path, at_ms: int) -> bytes` | One real frame at `at_ms` (clamped inside the video), as a downscaled JPEG. |
| [105](../../code/campaign/media.py#L105) | `frame_inside_window(path: Path, seek_ms: int, end_ms: int) -> tuple[int, bytes] \| None` | Return a decoded frame with a presentation timestamp inside [seek_ms, end_ms). |
| [125](../../code/campaign/media.py#L125) | `data_url(jpeg: bytes) -> str` |  |
| [129](../../code/campaign/media.py#L129) | `default_frame_times(duration_ms: int, n: int=8) -> list[int]` |  |
| [137](../../code/campaign/media.py#L137) | `ObservationCache.__init__(self, folder: Path)` |  |
| [142](../../code/campaign/media.py#L142) | `ObservationCache._path(self, digest: str, model: str) -> Path` |  |
| [145](../../code/campaign/media.py#L145) | `ObservationCache.get(self, digest: str, model: str) -> dict \| None` |  |
| [149](../../code/campaign/media.py#L149) | `ObservationCache.put(self, digest: str, model: str, record: dict) -> None` |  |
| [161](../../code/campaign/media.py#L161) | `_digest_lock(digest: str)` |  |
| [166](../../code/campaign/media.py#L166) | `observe_asset(client, cache: ObservationCache, dataset_root: Path, rel: str, model: str, journal=None) -> dict` | Return the cached observation for a media file, creating it with one model call if needed. |
| [183](../../code/campaign/media.py#L183) | `_observe_new(client, cache, path, rel, model, digest, journal)` |  |
| [197](../../code/campaign/media.py#L197) | `_observe_new.observe(group, cap, suffix)` |  |

## code/campaign/mock.py

| Line | Signature | Description |
| --- | --- | --- |
| [25](../../code/campaign/mock.py#L25) | `_nid(prefix)` |  |
| [30](../../code/campaign/mock.py#L30) | `fcall(name, args)` |  |
| [35](../../code/campaign/mock.py#L35) | `message(text)` |  |
| [40](../../code/campaign/mock.py#L40) | `_size(obj) -> int` |  |
| [47](../../code/campaign/mock.py#L47) | `MockClient.__init__(self, policy)` |  |
| [53](../../code/campaign/mock.py#L53) | `MockClient.__init__._Raw.create(self, **params)` |  |
| [58](../../code/campaign/mock.py#L58) | `MockClient._respond(self, params)` |  |
| [73](../../code/campaign/mock.py#L73) | `_fmt_name(params)` |  |
| [77](../../code/campaign/mock.py#L77) | `default_structured(params)` | Canned structured outputs for the non-agent roles. |
| [95](../../code/campaign/mock.py#L95) | `ScriptedPolicy.__call__(self, params)` |  |
| [122](../../code/campaign/mock.py#L122) | `ScriptedPolicy._plan(self, packet, results, drop=())` |  |

## code/campaign/plan.py

| Line | Signature | Description |
| --- | --- | --- |
| [94](../../code/campaign/plan.py#L94) | `_dumps(v) -> str` |  |
| [98](../../code/campaign/plan.py#L98) | `assemble(ds: Dataset, req: Request, plan: dict) -> tuple[dict, dict]` | Return (output row, assembly details for the trace). |
| [245](../../code/campaign/plan.py#L245) | `_num(x)` |  |
| [250](../../code/campaign/plan.py#L250) | `_fmt(x) -> str` |  |
| [255](../../code/campaign/plan.py#L255) | `verify(ds: Dataset, req: Request, row: dict, details: dict) -> list[str]` | Agent-side self-check (the evaluator has its own independent graders). Returns problems to repair. |
| [345](../../code/campaign/plan.py#L345) | `_rank_key(req: Request, m: dict)` | Smaller is better. Mirrors the objective definitions in prompts/agent.md. |
| [355](../../code/campaign/plan.py#L355) | `sufficiency(ds: Dataset, req: Request, plan: dict, row: dict, details: dict) -> list[str]` | Decision-sufficiency review: is the evidence the plan rests on complete enough for the conclusion, |
| [423](../../code/campaign/plan.py#L423) | `_timestamps(text: str) -> list[int]` | Video positions (mm:ss from the start) in a reference. A creative can also show clock times ("10:00 AM", a |
| [430](../../code/campaign/plan.py#L430) | `fallback_row(ds: Dataset, req: Request, reason: str) -> dict` | Used only when no verified model plan exists: recommend no spend and say why (honest, no guessing). |

## code/campaign/review.py

| Line | Signature | Description |
| --- | --- | --- |
| [34](../../code/campaign/review.py#L34) | `_is_visual(cr: dict) -> bool` | A visual recommendation names a visual element (shot, frame, image...), not a line of copy that opens the ad. |
| [43](../../code/campaign/review.py#L43) | `numbers(text: str) -> list[float]` |  |
| [48](../../code/campaign/review.py#L48) | `_close(a: float, b: float) -> bool` |  |
| [52](../../code/campaign/review.py#L52) | `_derived(nums: list[float]) -> set[float]` | Figures that follow from two figures in the output: ratio, percentage, difference, sum, product, per-100. |
| [64](../../code/campaign/review.py#L64) | `Support.__init__(self)` |  |
| [68](../../code/campaign/review.py#L68) | `Support.add_text(self, text: str)` |  |
| [72](../../code/campaign/review.py#L72) | `Support.corpus(self) -> str` |  |
| [75](../../code/campaign/review.py#L75) | `Support.has(self, n: float, extra: set[float]=frozenset()) -> bool` |  |
| [80](../../code/campaign/review.py#L80) | `_out_text(row: dict) -> str` |  |
| [85](../../code/campaign/review.py#L85) | `_free_text(row: dict) -> str` |  |
| [94](../../code/campaign/review.py#L94) | `deterministic(ds, req, plan: dict, row: dict, inspected: dict[str, int], support: Support) -> list[dict]` | inspected: ad_id -> number of images/frames the model was shown for it in this case (0 = copy/observation only). |
| [177](../../code/campaign/review.py#L177) | `_norm(s: str) -> str` |  |
| [181](../../code/campaign/review.py#L181) | `evidence_text(support: 'Support', cap: int=EVIDENCE_CAP) -> str` | The evidence the planner saw, verbatim (packet first, then tool results in order), capped for the critic. |
| [193](../../code/campaign/review.py#L193) | `critic(guard, req, row: dict, plan: dict, model: str, keep_back: float, step: str, support: 'Support \| None'=None, record: dict \| None=None) -> tuple[list, list, str \| None]` | Returns (kept findings, dropped findings with reasons, response id). Kept findings carry `backed`: |
| [245](../../code/campaign/review.py#L245) | `feedback(findings: list[dict]) -> list[str]` |  |
| [260](../../code/campaign/review.py#L260) | `status_checks(ds, req, plan: dict) -> list[dict]` | Independent check of metric-status judgments. A settled value computed from records visible at the cutoff may be |

## code/campaign/settings.py

| Line | Signature | Description |
| --- | --- | --- |
| [18](../../code/campaign/settings.py#L18) | `load_env(path: Path=ENV_FILE) -> str \| None` | Load KEY=VALUE lines into os.environ without overriding variables already set. |
| [36](../../code/campaign/settings.py#L36) | `key_status() -> dict` |  |
| [41](../../code/campaign/settings.py#L41) | `openai_client(timeout_s: float=180.0)` | OpenAI client for costguard: SDK retries off (every retry must be a ledger reservation). |

## code/campaign/tools.py

| Line | Signature | Description |
| --- | --- | --- |
| [28](../../code/campaign/tools.py#L28) | `_nullable(t)` |  |
| [32](../../code/campaign/tools.py#L32) | `fn(name, desc, props, required=None)` |  |
| [54](../../code/campaign/tools.py#L54) | `_object(props)` |  |
| [138](../../code/campaign/tools.py#L138) | `case_packet(ds: Dataset, req: Request) -> dict` |  |
| [150](../../code/campaign/tools.py#L150) | `case_packet.versions(rows, d)` |  |
| [174](../../code/campaign/tools.py#L174) | `Toolbox.__init__(self, ds: Dataset, req: Request, obs_cache: media.ObservationCache \| None=None, obs_model: str \| None=None, observer=None)` |  |
| [182](../../code/campaign/tools.py#L182) | `Toolbox._record_ids(self, obj)` |  |
| [195](../../code/campaign/tools.py#L195) | `Toolbox.dispatch(self, name: str, args: dict) -> tuple[str, list[dict]]` | Returns (json text, extra content parts such as images). |
| [258](../../code/campaign/tools.py#L258) | `Toolbox.get_records(self, kind: str, ids: list[str])` |  |
| [283](../../code/campaign/tools.py#L283) | `Toolbox.inspect_creative(self, ad_id: str, include_images: bool, frames_ms: list[int])` |  |
| [319](../../code/campaign/tools.py#L319) | `Toolbox._campaign_ad(self, ad_id: str) -> dict` |  |
| [325](../../code/campaign/tools.py#L325) | `Toolbox.inspect_audio(self, ad_id: str, start_ms: int \| None, end_ms: int \| None, transcribe: bool) -> dict` |  |
| [339](../../code/campaign/tools.py#L339) | `Toolbox.inspect_language(self, ad_id, scope_id, include_on_screen, include_audio, frames_ms)` |  |
| [346](../../code/campaign/tools.py#L346) | `Toolbox.inspect_language.compared(detection)` |  |
| [380](../../code/campaign/tools.py#L380) | `Toolbox.inspect_video_segments(self, delivery_id, include_images, frames_ms=None)` |  |

## code/costguard/__init__.py

| Line | Signature | Description |
| --- | --- | --- |
| [12](../../code/costguard/__init__.py#L12) | `open_ledger(path: Path \| None=None, prices: Path \| None=None, budget: Path \| None=None) -> Ledger` |  |

## code/costguard/__main__.py

| Line | Signature | Description |
| --- | --- | --- |
| [21](../../code/costguard/__main__.py#L21) | `main() -> int` |  |

## code/costguard/estimate.py

| Line | Signature | Description |
| --- | --- | --- |
| [22](../../code/costguard/estimate.py#L22) | `text_tokens(s: str) -> int` |  |
| [26](../../code/costguard/estimate.py#L26) | `image_tokens(image_url: str \| None) -> int` |  |
| [39](../../code/costguard/estimate.py#L39) | `_content_tokens(content) -> int` |  |
| [55](../../code/costguard/estimate.py#L55) | `estimate_request(input_items, instructions: str \| None=None, tools: list \| None=None, text_format: dict \| None=None) -> int` |  |

## code/costguard/guarded.py

| Line | Signature | Description |
| --- | --- | --- |
| [21](../../code/costguard/guarded.py#L21) | `_usage_dict(usage: Any) -> dict` |  |
| [35](../../code/costguard/guarded.py#L35) | `GuardedResponses.__init__(self, client, ledger: Ledger, run_id: str, max_concurrency: int=4, count_fn: Callable[..., int] \| None=None)` |  |
| [46](../../code/costguard/guarded.py#L46) | `GuardedResponses.create(self, *, case_id: str \| None, role: str, step: str, model: str, input, max_output_tokens: int, instructions: str \| None=None, tools: list \| None=None, keep_back_usd: float=0.0, **kwargs)` |  |

## code/costguard/ledger.py

| Line | Signature | Description |
| --- | --- | --- |
| [92](../../code/costguard/ledger.py#L92) | `Policy.load(cls, path: Path) -> 'Policy'` |  |
| [102](../../code/costguard/ledger.py#L102) | `_now_iso() -> str` |  |
| [106](../../code/costguard/ledger.py#L106) | `_pid_alive(pid: int) -> bool` |  |
| [131](../../code/costguard/ledger.py#L131) | `Ledger.__init__(self, path: Path, prices: PriceTable, policy: Policy)` |  |
| [146](../../code/costguard/ledger.py#L146) | `Ledger._conn(self) -> sqlite3.Connection` |  |
| [154](../../code/costguard/ledger.py#L154) | `Ledger._auto(self)` |  |
| [161](../../code/costguard/ledger.py#L161) | `Ledger._tx(self)` |  |
| [167](../../code/costguard/ledger.py#L167) | `Ledger._charged(c, where: str, args: tuple) -> float` |  |
| [171](../../code/costguard/ledger.py#L171) | `Ledger.authorize(self, envelope: str, note: str) -> None` |  |
| [179](../../code/costguard/ledger.py#L179) | `Ledger.revoke(self, envelope: str) -> None` |  |
| [183](../../code/costguard/ledger.py#L183) | `Ledger.start_run(self, run_id: str, envelope: str, n_requests: int \| None=None, note: str='') -> None` |  |
| [209](../../code/costguard/ledger.py#L209) | `Ledger.finish_run(self, run_id: str, status: str='finished') -> None` |  |
| [213](../../code/costguard/ledger.py#L213) | `Ledger.recover(self, force: bool=False) -> list[int]` | Close reservations left open by a process that died. They stay charged at the full reservation. |
| [235](../../code/costguard/ledger.py#L235) | `Ledger.reserve(self, run_id: str, case_id: str \| None, role: str, step: str, model: str, est_input_tokens: int, max_output_tokens: int, keep_back_usd: float=0.0) -> Reservation` | Reserve the worst-case cost of one call. `keep_back_usd` is envelope money that must remain |
| [293](../../code/costguard/ledger.py#L293) | `Ledger.settle(self, res: Reservation, usage: dict, response_model: str \| None, service_tier: str \| None, response_id: str \| None=None, response_status: str \| None=None, ratelimit: dict \| None=None) -> float` | Record actual usage. Usage keys: input_tokens, output_tokens, cached_tokens, cache_write_tokens, reasoning_tokens. |
| [328](../../code/costguard/ledger.py#L328) | `Ledger.fail(self, res: Reservation, possibly_billed: bool, error: str) -> None` |  |
| [335](../../code/costguard/ledger.py#L335) | `Ledger.checkpoint(self, run_id: str, case_id: str, status: str, output_sha256: str \| None=None) -> None` |  |
| [341](../../code/costguard/ledger.py#L341) | `Ledger.done_cases(self, run_id: str) -> set[str]` |  |
| [346](../../code/costguard/ledger.py#L346) | `Ledger.status(self) -> dict` |  |
| [360](../../code/costguard/ledger.py#L360) | `Ledger.calls(self, run_id: str) -> list[dict]` |  |
| [364](../../code/costguard/ledger.py#L364) | `Ledger.run(self, run_id: str) -> dict \| None` |  |
| [369](../../code/costguard/ledger.py#L369) | `Ledger.envelope_remaining(self, envelope: str) -> float` |  |

## code/costguard/prices.py

| Line | Signature | Description |
| --- | --- | --- |
| [39](../../code/costguard/prices.py#L39) | `PriceTable.load(cls, path: Path) -> 'PriceTable'` |  |
| [45](../../code/costguard/prices.py#L45) | `PriceTable.price(self, model: str) -> ModelPrice` |  |
| [50](../../code/costguard/prices.py#L50) | `PriceTable.upper_bound(self, model: str, input_tokens: int, max_output_tokens: int) -> float` | Most a request can cost, given an input-token upper bound and the output cap. |
| [58](../../code/costguard/prices.py#L58) | `PriceTable.actual(self, model: str, input_tokens: int, cached_tokens: int, cache_write_tokens: int, output_tokens: int, *, audio_input_tokens: int=0, audio_output_tokens: int=0) -> float` | Cost of a settled request from its reported usage. cached and cache-write tokens are subsets of input. |

## code/costguard/report.py

| Line | Signature | Description |
| --- | --- | --- |
| [18](../../code/costguard/report.py#L18) | `_charged(c: dict) -> float` |  |
| [26](../../code/costguard/report.py#L26) | `render(ledger: Ledger, run_id: str, output_csv: Path \| None=None, n_requests: int \| None=None, trace_dir: Path \| None=None, judge_attempt_ids: list[str] \| None=None) -> str` |  |
| [95](../../code/costguard/report.py#L95) | `local_media_usage(trace_dir: Path) -> list[str]` |  |

## code/evaluation/audit/allocation_screen.py

| Line | Signature | Description |
| --- | --- | --- |
| [26](../../code/evaluation/audit/allocation_screen.py#L26) | `screen(cid)` |  |
| [58](../../code/evaluation/audit/allocation_screen.py#L58) | `screen.room(key)` |  |
| [62](../../code/evaluation/audit/allocation_screen.py#L62) | `screen.better(a, b)` |  |

## code/evaluation/audit/case_records.py

| Line | Signature | Description |
| --- | --- | --- |
| [17](../../code/evaluation/audit/case_records.py#L17) | `q(db, sql, args=())` |  |
| [23](../../code/evaluation/audit/case_records.py#L23) | `main(cid, video=True)` |  |
| [35](../../code/evaluation/audit/case_records.py#L35) | `main.mark(rows, key='reported_on')` |  |

## code/evaluation/audit/component_metrics.py

| Line | Signature | Description |
| --- | --- | --- |
| [23](../../code/evaluation/audit/component_metrics.py#L23) | `fp(row)` |  |

## code/evaluation/audit/reconstruct_inputs.py

| Line | Signature | Description |
| --- | --- | --- |
| [21](../../code/evaluation/audit/reconstruct_inputs.py#L21) | `check(path: Path) -> dict` |  |
| [55](../../code/evaluation/audit/reconstruct_inputs.py#L55) | `main(argv) -> int` |  |

## code/evaluation/audit/regrade_offline.py

| Line | Signature | Description |
| --- | --- | --- |
| [27](../../code/evaluation/audit/regrade_offline.py#L27) | `first_row(cid)` |  |

## code/evaluation/audit/replay_corrections.py

| Line | Signature | Description |
| --- | --- | --- |
| [31](../../code/evaluation/audit/replay_corrections.py#L31) | `norm(row, k)` |  |

## code/evaluation/audit/trace_audit.py

| Line | Signature | Description |
| --- | --- | --- |
| [35](../../code/evaluation/audit/trace_audit.py#L35) | `jl(p: Path) -> list[dict]` |  |
| [39](../../code/evaluation/audit/trace_audit.py#L39) | `audit_case(cid, ev, req, ds, led_calls, row_file, csv_row, evals, chk, obs_index)` |  |
| [210](../../code/evaluation/audit/trace_audit.py#L210) | `main(argv=None)` |  |

## code/evaluation/audit/trajectory_metrics.py

| Line | Signature | Description |
| --- | --- | --- |
| [20](../../code/evaluation/audit/trajectory_metrics.py#L20) | `alloc_fp(row: dict \| None)` |  |
| [27](../../code/evaluation/audit/trajectory_metrics.py#L27) | `metric_status(row: dict \| None)` |  |
| [34](../../code/evaluation/audit/trajectory_metrics.py#L34) | `main(run_id: str)` |  |

## code/evaluation/calibration/build_calibration.py

| Line | Signature | Description |
| --- | --- | --- |
| [23](../../code/evaluation/calibration/build_calibration.py#L23) | `corrupt(row, col, fn)` |  |
| [31](../../code/evaluation/calibration/build_calibration.py#L31) | `examples()` |  |
| [60](../../code/evaluation/calibration/build_calibration.py#L60) | `main()` |  |

## code/evaluation/calibration/calibrate.py

| Line | Signature | Description |
| --- | --- | --- |
| [42](../../code/evaluation/calibration/calibrate.py#L42) | `_edit(row, col, fn)` |  |
| [53](../../code/evaluation/calibration/calibrate.py#L53) | `items()` | (id, task, kind, criterion, row, what changed). Paraphrases and corruptions are hand-written, one per item. |
| [60](../../code/evaluation/calibration/calibrate.py#L60) | `items.add(i, task, kind, crit, row, note)` |  |
| [123](../../code/evaluation/calibration/calibrate.py#L123) | `cached_observations(ev, parsed, model='gpt-6.1-terra')` | Asset observations already in the agent's shared cache (made by earlier runs); no new model call. |
| [140](../../code/evaluation/calibration/calibrate.py#L140) | `brief_for(ev, campaign_id)` |  |
| [148](../../code/evaluation/calibration/calibrate.py#L148) | `main(argv=None)` |  |
| [186](../../code/evaluation/calibration/calibrate.py#L186) | `main.one(it)` |  |

## code/evaluation/calibration/critic_probe.py

| Line | Signature | Description |
| --- | --- | --- |
| [13](../../code/evaluation/calibration/critic_probe.py#L13) | `final_plan(cid)` |  |

## code/evaluation/calibration/fresh_items.py

| Line | Signature | Description |
| --- | --- | --- |
| [8](../../code/evaluation/calibration/fresh_items.py#L8) | `items()` |  |
| [13](../../code/evaluation/calibration/fresh_items.py#L13) | `items.add(i, case, kind, crit, row, note)` |  |

## code/evaluation/capability_checks.py

| Line | Signature | Description |
| --- | --- | --- |
| [14](../../code/evaluation/capability_checks.py#L14) | `tool_results(events)` |  |
| [27](../../code/evaluation/capability_checks.py#L27) | `_digest(path)` |  |
| [31](../../code/evaluation/capability_checks.py#L31) | `check_capabilities(ev, req, plan, events)` |  |
| [34](../../code/evaluation/capability_checks.py#L34) | `check_capabilities.add(code, msg, severity='warn', refs=())` |  |

## code/evaluation/graders.py

| Line | Signature | Description |
| --- | --- | --- |
| [39](../../code/evaluation/graders.py#L39) | `Finding.as_dict(self)` |  |
| [43](../../code/evaluation/graders.py#L43) | `close(a, b) -> bool` |  |
| [56](../../code/evaluation/graders.py#L56) | `Evidence.__init__(self, root: Path)` |  |
| [60](../../code/evaluation/graders.py#L60) | `Evidence._c(self)` |  |
| [71](../../code/evaluation/graders.py#L71) | `Evidence.q(self, sql, args=())` |  |
| [74](../../code/evaluation/graders.py#L74) | `Evidence.one(self, sql, args=())` |  |
| [78](../../code/evaluation/graders.py#L78) | `Evidence.outcome_report(self, delivery_id: str, event: str, as_of: str) -> dict \| None` | The report that governs a delivery's qualifying count at the cutoff: the latest visible one, except that a |
| [90](../../code/evaluation/graders.py#L90) | `Evidence.cell(self, req: dict, ad_id: str, scope_id: str, value_per_outcome: float \| None=None) -> dict` |  |
| [150](../../code/evaluation/graders.py#L150) | `Evidence.video_duration_ms(self, rel: str) -> int \| None` |  |
| [155](../../code/evaluation/graders.py#L155) | `_duration(path: str) -> int \| None` |  |
| [167](../../code/evaluation/graders.py#L167) | `_num(v)` |  |
| [174](../../code/evaluation/graders.py#L174) | `_finite_number(value)` |  |
| [178](../../code/evaluation/graders.py#L178) | `_cell_key(row)` |  |
| [187](../../code/evaluation/graders.py#L187) | `timestamps_ms(text: str) -> list[int]` |  |
| [195](../../code/evaluation/graders.py#L195) | `parse_row(row: dict) -> tuple[dict, list[Finding]]` | Parse the JSON cells of one output row. Returns parsed values and contract findings. |
| [224](../../code/evaluation/graders.py#L224) | `check_contract(p: dict) -> list[Finding]` |  |
| [299](../../code/evaluation/graders.py#L299) | `check_evidence(ev: Evidence, req: dict, p: dict, retrieved: set[str] \| None=None, reference: dict \| None=None) -> list[Finding]` |  |
| [335](../../code/evaluation/graders.py#L335) | `_peer_of_campaign(ev: Evidence, scope_id: str, campaign_id: str) -> bool` |  |
| [340](../../code/evaluation/graders.py#L340) | `_resolve(ev: Evidence, sid: str)` | Return (record, visibility date, function giving the record's scope or None). |
| [342](../../code/evaluation/graders.py#L342) | `_resolve.by_delivery(rec)` |  |
| [361](../../code/evaluation/graders.py#L361) | `check_reasoning(ev: Evidence, req: dict, p: dict, value_terms: dict \| None=None) -> tuple[list[Finding], dict]` | Recompute every reported decision metric. value_terms: {ad_id: value per outcome} for net_value |
| [434](../../code/evaluation/graders.py#L434) | `_arm_figures(ev: Evidence, req: dict, comparison_id: str) -> dict` |  |
| [473](../../code/evaluation/graders.py#L473) | `_check_comparisons(ev: Evidence, req: dict, p: dict) -> list[Finding]` |  |
| [559](../../code/evaluation/graders.py#L559) | `_check_creatives(ev: Evidence, req: dict, p: dict) -> list[Finding]` |  |
| [591](../../code/evaluation/graders.py#L591) | `binding_limit(ev: Evidence, req: dict, ad_id: str, scope_id: str) -> dict \| None` | ASSUMPTION (SCHEMA.md S2/§3.5): the limit in force for the plan is the latest visible version |
| [600](../../code/evaluation/graders.py#L600) | `_required_live_mode_check(ev, req, ad, scope)` |  |
| [620](../../code/evaluation/graders.py#L620) | `check_decision(ev: Evidence, req: dict, p: dict, cells: dict, reference: dict \| None=None) -> tuple[list[Finding], dict]` |  |
| [714](../../code/evaluation/graders.py#L714) | `check_reference_extras(p: dict, reference: dict) -> list[Finding]` | Task-specific required/prohibited behaviors expressed in the reference. |
| [772](../../code/evaluation/graders.py#L772) | `grade_row(ev: Evidence, req: dict, row: dict, reference: dict \| None=None, retrieved: set[str] \| None=None) -> dict` |  |

## code/evaluation/heldout/build.py

| Line | Signature | Description |
| --- | --- | --- |
| [15](../../code/evaluation/heldout/build.py#L15) | `build(dataset=HERE.parents[2] / 'dataset', out=HERE / 'data')` |  |

## code/evaluation/heldout/tasks.py

| Line | Signature | Description |
| --- | --- | --- |
| [41](../../code/evaluation/heldout/tasks.py#L41) | `scope(sid, case, region, cap, audience='New customers 25-54', eligible=1)` |  |
| [47](../../code/evaluation/heldout/tasks.py#L47) | `ad(aid, copy, cta='Order now', media='')` |  |
| [51](../../code/evaluation/heldout/tasks.py#L51) | `request(case, question, as_of, deadline, budget, limit='8')` |  |
| [57](../../code/evaluation/heldout/tasks.py#L57) | `abrow(cid, arm, did, method, changed, fixed, rep)` |  |

## code/evaluation/main.py

| Line | Signature | Description |
| --- | --- | --- |
| [44](../../code/evaluation/main.py#L44) | `read_csv(path: Path) -> list[dict]` |  |
| [51](../../code/evaluation/main.py#L51) | `file_checks(path: Path, req_ids: list[str]) -> list[str]` | SUBMISSION.md output.csv checks on the generated file itself. |
| [78](../../code/evaluation/main.py#L78) | `load_trace(path: Path) -> list[dict]` |  |
| [84](../../code/evaluation/main.py#L84) | `trajectory(events: list[dict], parsed_row: dict) -> tuple[list[dict], dict]` | Findings about HOW the agent reached its plan. Outcome-agnostic: no tool order is required, only |
| [89](../../code/evaluation/main.py#L89) | `trajectory.add(code, sev, msg)` |  |
| [139](../../code/evaluation/main.py#L139) | `reason_line(det: dict, traj: list[dict], sem: dict \| None) -> str` |  |
| [152](../../code/evaluation/main.py#L152) | `steps_lines(det: dict, traj_stats: dict, retrieved: int, sem: dict \| None, sem_mode: str) -> list[str]` |  |
| [170](../../code/evaluation/main.py#L170) | `main(argv=None) -> int` |  |
| [283](../../code/evaluation/main.py#L283) | `main.grade_case(item)` |  |

## code/evaluation/semantic.py

| Line | Signature | Description |
| --- | --- | --- |
| [94](../../code/evaluation/semantic.py#L94) | `_original_frame(path, timestamp)` |  |
| [106](../../code/evaluation/semantic.py#L106) | `original_frame_witnesses(ev, req, parsed)` | Supply a few independently decoded cited frames, with source labels, for visual judging. |
| [153](../../code/evaluation/semantic.py#L153) | `evidence_digest(ev: Evidence, req: dict, parsed: dict, observations: dict \| None=None) -> dict` | What the judge sees: request, brief text, the cells the plan touches (recomputed), comparisons, segments, ad copy. |
| [214](../../code/evaluation/semantic.py#L214) | `judge(client, ev: Evidence, req: dict, row: dict, parsed: dict, det_findings: list, model: str, case_id: str, brief_text: str='', observations: dict \| None=None, keep_back_usd: float=0.0, record: dict \| None=None) -> dict` |  |
| [257](../../code/evaluation/semantic.py#L257) | `_output_text(resp) -> str` |  |
| [268](../../code/evaluation/semantic.py#L268) | `summarize(data: dict) -> dict` |  |
| [291](../../code/evaluation/semantic.py#L291) | `combine(det_verdict: str, sem: dict \| None) -> str` | Overall case verdict from the deterministic verdict and (optional) semantic verdict. |

## code/evaluation/suite.py

| Line | Signature | Description |
| --- | --- | --- |
| [40](../../code/evaluation/suite.py#L40) | `_csv(path: Path) -> list[dict]` |  |
| [44](../../code/evaluation/suite.py#L44) | `reference_from_sample(gold: dict) -> dict` |  |
| [57](../../code/evaluation/suite.py#L57) | `load_samples(dataset: Path \| None=None) -> list[Task]` |  |
| [65](../../code/evaluation/suite.py#L65) | `load_synthetic(data_dir: Path \| None=None) -> list[Task]` |  |
| [77](../../code/evaluation/suite.py#L77) | `load_regression() -> set[str]` |  |
| [82](../../code/evaluation/suite.py#L82) | `load_heldout(data_dir: Path \| None=None) -> list[Task]` | Held-out adversarial tasks (heldout/tasks.py), written before any held-out run. |

## code/evaluation/synthetic/build.py

| Line | Signature | Description |
| --- | --- | --- |
| [31](../../code/evaluation/synthetic/build.py#L31) | `build(dataset: Path, out: Path) -> Path` |  |
| [62](../../code/evaluation/synthetic/build.py#L62) | `main() -> int` |  |

## code/evaluation/synthetic/reference_rows.py

| Line | Signature | Description |
| --- | --- | --- |
| [12](../../code/evaluation/synthetic/reference_rows.py#L12) | `m(ad, sc, p, ps, s, sstat='confirmed', meets=True, name='cost_per_outcome', unit='USD', outs=None, spend=None, num=None, den=None)` |  |
| [26](../../code/evaluation/synthetic/reference_rows.py#L26) | `a(ad, sc, usd)` |  |
| [30](../../code/evaluation/synthetic/reference_rows.py#L30) | `e(sid, detail)` |  |
| [130](../../code/evaluation/synthetic/reference_rows.py#L130) | `reference_row(task_id: str, case_id: str) -> dict` |  |

## code/evaluation/synthetic/tasks.py

| Line | Signature | Description |
| --- | --- | --- |
| [51](../../code/evaluation/synthetic/tasks.py#L51) | `scope(sid, case, region, eligible=1, cap=None, channel='facebook_feed', platform='Facebook', language='en')` |  |
| [57](../../code/evaluation/synthetic/tasks.py#L57) | `ad(aid, copy, cta='Order now', media='', source='campaign')` |  |
| [61](../../code/evaluation/synthetic/tasks.py#L61) | `delivery(did, sid, aid, date, spend, imps=5000, clicks=150, inter=200, starts=None)` |  |
| [66](../../code/evaluation/synthetic/tasks.py#L66) | `outcome(rid, did, count, rep, settles=None, md=None, event=EV, stage='outcome')` |  |
| [71](../../code/evaluation/synthetic/tasks.py#L71) | `secondary(rid, did, num, den, rep, settles=None, window=3, metric=SEC)` |  |
| [76](../../code/evaluation/synthetic/tasks.py#L76) | `request(case, question, as_of, deadline, budget, objective='cost_per_outcome', value='', limit='8')` |  |

## code/evaluation/tool_first_checks.py

| Line | Signature | Description |
| --- | --- | --- |
| [15](../../code/evaluation/tool_first_checks.py#L15) | `check_ordered_creative(ev, req, event, result)` |  |
| [38](../../code/evaluation/tool_first_checks.py#L38) | `check_image_region(ev, req, event, result)` |  |
| [86](../../code/evaluation/tool_first_checks.py#L86) | `check_authority(ev, req, result)` |  |
| [98](../../code/evaluation/tool_first_checks.py#L98) | `check_reconstruction(ev, req, result)` |  |
| [150](../../code/evaluation/tool_first_checks.py#L150) | `independently_optimize(ev, req, args)` |  |
| [218](../../code/evaluation/tool_first_checks.py#L218) | `judge_tool_events(ev, req, events, final_plan=None)` |  |

## code/main.py

| Line | Signature | Description |
| --- | --- | --- |
| [51](../../code/main.py#L51) | `parse_args(argv=None)` |  |
| [73](../../code/main.py#L73) | `mock_ledger(run_dir: Path)` | A throwaway ledger for an offline mock run, with an auto-authorized 'mock' envelope. Never the real ledger. |
| [84](../../code/main.py#L84) | `write_csv(path: Path, rows: list[dict]) -> None` |  |
| [95](../../code/main.py#L95) | `_atomic_json(path: Path, obj) -> None` |  |
| [101](../../code/main.py#L101) | `_git_head() -> str \| None` |  |
| [108](../../code/main.py#L108) | `main(argv=None, mock_policy=None) -> int` | mock_policy: tests only, a policy object for the offline MockClient (requires --mock). |
| [167](../../code/main.py#L167) | `main.keep_back() -> float` |  |
| [183](../../code/main.py#L183) | `main.one(req)` |  |
| [192](../../code/main.py#L192) | `main.one.observer(rel)` |  |
| [195](../../code/main.py#L195) | `main.one.observer.journal(entry)` |  |
