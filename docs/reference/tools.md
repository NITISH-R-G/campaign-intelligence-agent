# Tool reference

![Tool invocation frequency for all 17 investigation tools.](../assets/tool-frequency.svg)

The strict parameter schemas below are identical across all 500 recorded case registries. Types, nullable properties and required fields are represented directly in JSON Schema. Return outlines summarize one successful traced branch. Dispatcher errors are JSON with an error field. The run recorded no top-level investigation errors. Nested statuses can still report unavailable or contradictory evidence. `submit_plan` uses a separate proposal and review protocol.

## allocate

Fill cells in YOUR priority order under the budget, scope caps, ad limits, your per-cell max, booking increments and shared caps. Returns amounts and the binding constraint per cell.

**Implementation** [compute.py · allocate](../../code/campaign/compute.py#L250) · **Scored invocations** 483.

**Example and evidence** Apply a model-chosen order after verifying eligible cells. An increment can leave a residual balance.

**Related checks** [test_separate_safety_audit_cannot_be_omitted_or_pass_a_nonzero_snapshot](../../code/tests/test_tool_first_capabilities.py#L261).

### allocate arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "order": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "ad_id",
          "scope_id",
          "max_usd",
          "increment_usd"
        ],
        "properties": {
          "ad_id": {
            "type": "string"
          },
          "scope_id": {
            "type": "string"
          },
          "max_usd": {
            "type": [
              "number",
              "null"
            ]
          },
          "increment_usd": {
            "type": [
              "number",
              "null"
            ]
          }
        }
      }
    },
    "shared_caps": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "scope_ids",
          "max_usd",
          "source"
        ],
        "properties": {
          "scope_ids": {
            "type": "array",
            "items": {
              "type": "string"
            }
          },
          "max_usd": {
            "type": "number"
          },
          "source": {
            "type": "string"
          }
        }
      }
    },
    "limit_policy": {
      "type": "string",
      "enum": [
        "in_force_at_deadline",
        "latest_visible",
        "strictest_visible"
      ]
    }
  },
  "required": [
    "order",
    "shared_caps",
    "limit_policy"
  ]
}
```

### allocate observed return shape

```json
{
  "allocations": [
    {
      "allocation_usd": "float",
      "binding": "str",
      "limit_id": "str",
      "future_limits_not_applied": [
        "str"
      ],
      "increment_usd": "NoneType"
    }
  ],
  "all_cells": [
    {
      "allocation_usd": "float",
      "binding": "str",
      "limit_id": "str",
      "future_limits_not_applied": [
        "str"
      ],
      "increment_usd": "NoneType"
    }
  ],
  "unallocated_budget_usd": "float",
  "limit_policy": "str",
  "problems": []
}
```

## analyze_comparison

Completed A/B reconstruction with per-delivery counts, pooling validity, assignment records and observed payload differences. Do not pool overlapping or unverified cohorts.

**Implementation** [compute.py · comparison_arms](../../code/campaign/compute.py#L160) · **Scored invocations** 96.

**Example and evidence** Inspect a completed experiment with one treatment split across deliveries. Check overlap before aggregation.

**Related checks** [test_experiment_reconstruction_and_false_claim](../../code/tests/test_tool_first_capabilities.py#L90), [test_overlapping_cohorts_are_reported_by_block](../../code/tests/test_tool_first_capabilities.py#L217).

### analyze_comparison arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "comparison_id": {
      "type": "string"
    }
  },
  "required": [
    "comparison_id"
  ]
}
```

### analyze_comparison observed return shape

```json
{
  "comparison_id": "str",
  "reported_on": "str",
  "assignment_method": "str",
  "changed_element": "str",
  "held_fixed": "str",
  "arms": [
    {
      "arm_id": "str",
      "deliveries": [
        "str"
      ],
      "ads": [
        "str"
      ],
      "scopes": [
        "str"
      ],
      "spend_usd": "float",
      "qualifying_outcomes": "int",
      "cost_per_outcome": "float",
      "outcome_count_status": "str",
      "secondary_status": "str",
      "secondary_pending_deliveries": [],
      "secondary_value_pct": "float",
      "secondary_numerator": "int",
      "secondary_denominator": "int",
      "meets_limit": "bool",
      "pending_deliveries": [],
      "outcome_reports": [
        "str"
      ],
      "secondary_reports": [
        "str"
      ]
    }
  ],
  "reconstruction": {
    "observed_differences": [
      "str"
    ],
    "delivered_window_comparability": "str",
    "deliveries": [
      {
        "body_copy": "str",
        "cta": "str",
        "asset_sha256": [
          "str"
        ],
        "asset_paths": [
          "str"
        ],
        "playback": {
          "observed_ranges_ms": "list",
          "status": "str",
          "source_duration_ms": "int",
          "segment_report_ids": "list"
        },
        "country": "str",
        "region": "str",
        "audience": "str",
        "language": "str",
        "age_band": "str",
        "platform": "str",
        "channel": "str",
        "device": "str",
        "os": "str",
        "arm_id": "str"
      }
    ],
    "assignment": "str",
    "multi_delivery_pooling": "str",
    "independent_language_evidence": [
      {
        "audience_language_setting": "str",
        "audience_source": "str",
        "body_copy": {
          "languages": "list",
          "status": "str",
          "method": "str",
          "compatibility": "str"
        },
        "cta": {
          "languages": "list",
          "status": "str",
          "method": "str",
          "compatibility": "str"
        }
      }
    ],
    "recorded_fixed_or_changed_terms": {
      "offer": {
        "status": "str",
        "original_statements": [
          "str"
        ]
      },
      "destination": {
        "status": "str",
        "original_statements": []
      }
    },
    "design_records": [
      {
        "comparison_id": "str",
        "arm_id": "str",
        "assignment_method": "str",
        "changed_element": "str",
        "held_fixed": "str",
        "reported_on": "str"
      }
    ],
    "offer_and_destination": "str",
    "attribution_note": "str"
  }
}
```

## bound_unresolved_secondary

Exact lower/upper rates and tolerance for a fixed cohort if each unresolved member can add at most one event. Supply counts from the request and its audit record.

**Implementation** [compute.py · unresolved_secondary](../../code/campaign/compute.py#L451) · **Scored invocations** 39.

**Example and evidence** For a fixed cohort of 100 with 98 reviewed and zero adverse events, two pending subjects imply a 0–2% range.

**Related checks** [test_upper_bound_uses_cache_write_rate_and_output_cap](../../code/tests/test_costguard.py#L108), [test_real_segment_frames_and_tampered_boundary](../../code/tests/test_official_capabilities.py#L115), [test_exact_bounds_and_settlement_counterexample](../../code/tests/test_official_capabilities.py#L143).

### bound_unresolved_secondary arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "reviewed": {
      "type": "integer"
    },
    "observed_events": {
      "type": "integer"
    },
    "fixed_cohort": {
      "type": "integer"
    }
  },
  "required": [
    "reviewed",
    "observed_events",
    "fixed_cohort"
  ]
}
```

### bound_unresolved_secondary observed return shape

```json
{
  "metric": "str",
  "operator": "str",
  "limit_pct": "float",
  "observed_events": "int",
  "reviewed": "int",
  "unresolved": "int",
  "fixed_cohort": "int",
  "lower_rate_pct": "float",
  "upper_rate_pct": "float",
  "meets_limit_across_all_resolutions": "bool",
  "max_additional_events_for_upper_limit": "int",
  "min_additional_events_for_lower_limit": "NoneType",
  "assumptions": "str"
}
```

## compare_peer_context

Compare one peer or named reference delivery with one client delivery: goal/event, audience settings, report definitions and measurement windows. Unknown axes need evidence before treating peer numbers as a benchmark.

**Implementation** [compute.py · peer_context](../../code/campaign/compute.py#L331) · **Scored invocations** 101.

**Example and evidence** Compare goal, audience and windows before using a click rate as a target. An eligible peer can still be incomparable.

**Related checks** [test_peer_context_rejects_cross_campaign_and_exposes_axes](../../code/tests/test_official_capabilities.py#L132), [test_peer_shared_click_window_and_incomplete_archive_are_distinct](../../code/tests/test_tool_first_capabilities.py#L146).

### compare_peer_context arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "client_delivery_id": {
      "type": "string"
    },
    "peer_delivery_id": {
      "type": "string"
    }
  },
  "required": [
    "client_delivery_id",
    "peer_delivery_id"
  ]
}
```

### compare_peer_context observed return shape

```json
{
  "client_objective": "str",
  "client_success_event": "str",
  "client": {
    "audience_settings": {
      "audience": "str",
      "country": "str",
      "region": "str",
      "language": "str",
      "age_band": "str",
      "device": "str",
      "os": "str",
      "platform": "str",
      "channel": "str"
    },
    "outcome_reports": [
      {
        "report_id": "str",
        "event": "str",
        "stage": "str",
        "count": "int",
        "reported_on": "str",
        "settles_on": "NoneType",
        "measurement_definition": "str"
      }
    ],
    "secondary_reports": [
      {
        "report_id": "str",
        "metric": "str",
        "numerator": "int",
        "denominator": "int",
        "window_days": "int",
        "reported_on": "str",
        "settles_on": "NoneType"
      }
    ]
  },
  "peer": {
    "audience_settings": {
      "audience": "str",
      "country": "str",
      "region": "str",
      "language": "str",
      "age_band": "str",
      "device": "str",
      "os": "str",
      "platform": "str",
      "channel": "str"
    },
    "outcome_reports": [
      {
        "report_id": "str",
        "event": "str",
        "stage": "str",
        "count": "int",
        "reported_on": "str",
        "settles_on": "NoneType",
        "measurement_definition": "str"
      }
    ],
    "secondary_reports": []
  },
  "same_recorded_outcome_event": "bool",
  "audience_and_delivery_differences": {},
  "audience_and_delivery_unknowns": [],
  "secondary_metric": "str",
  "secondary_window_days_client_peer": [
    "int"
  ],
  "secondary_window_comparison": "str",
  "client_brief_attribution_lines": [
    "str"
  ],
  "timing_and_attribution_sources": {
    "client": [
      {
        "report_id": "str",
        "event": "str",
        "stage": "str",
        "reported_window": [
          "str"
        ],
        "attribution_text": "NoneType",
        "partial_or_provisional": "bool"
      }
    ],
    "reference": [
      {
        "report_id": "str",
        "event": "str",
        "stage": "str",
        "reported_window": [
          "str"
        ],
        "attribution_text": "NoneType",
        "partial_or_provisional": "bool"
      }
    ],
    "same_report_event_windows": [
      {
        "event": "str",
        "client_report_id": "str",
        "peer_report_id": "str",
        "same_dates": "bool",
        "partial_on_either_side": "bool"
      }
    ]
  },
  "benchmark_decision": "str"
}
```

## compute_cell_metrics

Pooled primary and secondary metrics for ad x scope cells at the cutoff.

**Implementation** [compute.py · cell_metrics](../../code/campaign/compute.py#L67) · **Scored invocations** 542.

**Example and evidence** Recompute cost per qualifying order from spend and settled counts. Unit contribution inputs still need historical authority.

**Related checks** [test_pending_is_not_zero_and_zero_is_confirmed](../../code/tests/test_agent_offline.py#L207), [test_revision_and_cutoff](../../code/tests/test_agent_offline.py#L214), [test_doubt_cannot_downgrade_a_settled_metric](../../code/tests/test_corrections.py#L90).

### compute_cell_metrics arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "cells": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "ad_id",
          "scope_id",
          "value_per_outcome_usd",
          "outcome_report_ids"
        ],
        "properties": {
          "ad_id": {
            "type": "string"
          },
          "scope_id": {
            "type": "string"
          },
          "value_per_outcome_usd": {
            "type": [
              "number",
              "null"
            ],
            "description": "net_value only: per-outcome value from the request text when outcome_value_usd is blank"
          },
          "outcome_report_ids": {
            "type": "array",
            "items": {
              "type": "string"
            },
            "description": "Optional: a specific visible report per delivery if the latest is not authoritative"
          }
        }
      }
    }
  },
  "required": [
    "cells"
  ]
}
```

### compute_cell_metrics observed return shape

```json
[
  {
    "spend_usd": "float",
    "qualifying_outcomes": "int",
    "primary": {
      "name": "str",
      "value": "float",
      "unit": "str",
      "status": "str"
    },
    "secondary": {
      "name": "str",
      "value": "float",
      "unit": "str",
      "status": "str",
      "numerator": "int",
      "denominator": "int",
      "operator": "str",
      "limit": "float",
      "meets_limit": "bool"
    },
    "additional_secondary": [],
    "pending": [],
    "secondary_pending": [],
    "sources": {
      "deliveries": [
        "str"
      ],
      "outcome_reports": [
        "str"
      ],
      "secondary_reports": [
        "str"
      ],
      "measurement_notes": []
    },
    "notes": []
  }
]
```

## forecast_cell

Conditional forecast from a specific settled historical cell at proposed spend. Returns expected outcomes, primary and secondary bounds, assumptions, and what would invalidate the estimate.

**Implementation** [compute.py · forecast_cell](../../code/campaign/compute.py#L395) · **Scored invocations** 1.

**Example and evidence** Scale a settled event rate to a contemplated spend and report the modeling assumptions.

**Related checks** [test_conditional_forecast_and_uncertainty](../../code/tests/test_official_capabilities.py#L158).

### forecast_cell arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "cell": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "ad_id",
        "scope_id",
        "value_per_outcome_usd",
        "outcome_report_ids"
      ],
      "properties": {
        "ad_id": {
          "type": "string"
        },
        "scope_id": {
          "type": "string"
        },
        "value_per_outcome_usd": {
          "type": [
            "number",
            "null"
          ],
          "description": "net_value only: per-outcome value from the request text when outcome_value_usd is blank"
        },
        "outcome_report_ids": {
          "type": "array",
          "items": {
            "type": "string"
          },
          "description": "Optional: a specific visible report per delivery if the latest is not authoritative"
        }
      }
    },
    "planned_spend_usd": {
      "type": "number"
    },
    "confidence": {
      "type": "number"
    }
  },
  "required": [
    "cell",
    "planned_spend_usd",
    "confidence"
  ]
}
```

### forecast_cell observed return shape

```json
{
  "planned_spend_usd": "int",
  "confidence": "float",
  "sources": {
    "deliveries": [
      "str"
    ],
    "outcome_reports": [
      "str"
    ],
    "secondary_reports": [
      "str"
    ],
    "measurement_notes": []
  },
  "assumptions": [
    "str"
  ],
  "revisit_when": [
    "str"
  ],
  "outcomes": {
    "estimate": "float",
    "lower": "float",
    "upper": "float",
    "method": "str"
  },
  "primary": {
    "estimate": "float",
    "lower": "float",
    "upper": "float",
    "method": "str"
  },
  "secondary": {
    "estimate": "float",
    "lower": "float",
    "upper": "float",
    "method": "str",
    "limit": "float",
    "operator": "str",
    "interval_supports_limit": "bool"
  },
  "status": "str"
}
```

## get_records

Raw rows visible at the cutoff.

**Implementation** [tools.py · get_records](../../code/campaign/tools.py#L258) · **Scored invocations** 586.

**Example and evidence** Inspect the cited report ID for its cutoff and scope before using it in rationale.

**Related checks** [test_revision_and_cutoff](../../code/tests/test_agent_offline.py#L214), [test_downgrade_needs_a_visible_record](../../code/tests/test_corrections.py#L165).

### get_records arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "kind": {
      "type": "string",
      "enum": [
        "outcome_history",
        "secondary_history",
        "limits",
        "comparison_rows",
        "video_segments",
        "ads",
        "scopes",
        "peer_benchmarks"
      ]
    },
    "ids": {
      "type": "array",
      "items": {
        "type": "string"
      },
      "description": "delivery ids (histories, segments), scope ids (limits, scopes), comparison ids, ad ids; [] = all for this case"
    }
  },
  "required": [
    "kind",
    "ids"
  ]
}
```

### get_records observed return shape

```json
[
  {
    "report_id": "str",
    "metric": "str",
    "numerator": "int",
    "denominator": "int",
    "window_days": "int",
    "reported_on": "str",
    "settles_on": "NoneType"
  }
]
```

## inspect_audio

Extract actual video audio locally. Return tracks, timestamped silence and speech, an uncertain transcript and spoken languages. Null bounds select the whole clip; transcribe=false measures audio signal only.

**Implementation** [tools.py · inspect_audio](../../code/campaign/tools.py#L325) · **Scored invocations** 29.

**Example and evidence** Check a bounded interval for audible signal, speech and language. Unknown speech is possible even with an audible mix.

**Related checks** [test_audio_probe_reserves_at_audio_rate_and_settles_by_modality](../../code/tests/test_costguard.py#L114), [test_decoded_signal_and_content_addressed_cache](../../code/tests/test_official_capabilities.py#L32).

### inspect_audio arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "ad_id": {
      "type": "string"
    },
    "start_ms": {
      "type": [
        "integer",
        "null"
      ]
    },
    "end_ms": {
      "type": [
        "integer",
        "null"
      ]
    },
    "transcribe": {
      "type": "boolean"
    }
  },
  "required": [
    "ad_id",
    "start_ms",
    "end_ms",
    "transcribe"
  ]
}
```

### inspect_audio observed return shape

```json
{
  "status": "str",
  "assets": [
    {
      "provenance": {
        "path": "str",
        "sha256": "str",
        "window_ms": [
          "int"
        ],
        "method": "str",
        "asr_method": "str",
        "asr_model": "str",
        "asr_model_revision": "str"
      },
      "cache_hit": "bool",
      "streams": [
        {
          "stream_index": "int",
          "codec": "str",
          "channels": "int",
          "sample_rate": "int",
          "declared_language": "str",
          "speech_status": "str",
          "signal_status": "str",
          "peak_dbfs": "float",
          "rms_dbfs": "float",
          "silence_peak_threshold_dbfs": "int",
          "measured_end_ms": "int",
          "quiet_intervals": "list",
          "audible_coverage_note": "str",
          "speech_intervals": "list",
          "transcript": "list",
          "languages": "list",
          "audible_characteristics": "dict"
        }
      ],
      "status": "str"
    }
  ]
}
```

## inspect_creative

Ad copy, CTA and actual media in delivered catalog order. A gallery's cards are numbered from zero; null copy or CTA is unrecorded. Set include_images to see every still or video-frame bytes; frames_ms picks video timestamps (max 6 per video).

**Implementation** [tools.py · inspect_creative](../../code/campaign/tools.py#L283) · **Scored invocations** 746.

**Example and evidence** Review two gallery cards in their served sequence and compare caption and button text separately.

**Related checks** [test_gallery_evidence_requires_order_and_current_format](../../code/tests/test_tool_first_capabilities.py#L241).

### inspect_creative arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "ad_id": {
      "type": "string"
    },
    "include_images": {
      "type": "boolean"
    },
    "frames_ms": {
      "type": "array",
      "items": {
        "type": "integer"
      }
    }
  },
  "required": [
    "ad_id",
    "include_images",
    "frames_ms"
  ]
}
```

### inspect_creative observed return shape

```json
{
  "cta": "str",
  "assets": [
    {
      "path": "str",
      "asset_index": "int",
      "sha256": "str",
      "kind": "str",
      "duration_ms": "int",
      "picture_duration_ms": "int",
      "audio_inspection": "str",
      "observation": {
        "kind": "str",
        "summary": "str",
        "on_screen_text": [
          "str"
        ],
        "elements": [
          "str"
        ],
        "timeline": [
          "dict"
        ]
      },
      "observation_provenance": {
        "path": "str",
        "sha256": "str",
        "kind": "str",
        "duration_ms": "int",
        "frames_ms": [
          "int"
        ],
        "model": "str",
        "prompt_version": "str",
        "response_id": "str",
        "created_at": "str"
      }
    }
  ],
  "asset_count": "int",
  "asset_order": "str",
  "images_attached": "int"
}
```

## inspect_image_region

Inspect original-resolution pixels or render a non-destructive production crop. box_bps is [left,top,right,bottom] on 0–10000; null is the whole image. Example: [0,0,10000,7600] is the top 76%. Diagnostic regions do not confer production permission.

**Implementation** [creative_evidence.py · inspect_region](../../code/campaign/creative_evidence.py#L87) · **Scored invocations** 30.

**Example and evidence** Inspect an original region and query permission separately before proposing a transformed asset.

**Related checks** [test_authorized_crop_pair_and_pixel_tamper](../../code/tests/test_tool_first_capabilities.py#L49), [test_wrong_crop_percentage_is_rejected](../../code/tests/test_tool_first_capabilities.py#L70), [test_signed_top_crop_in_account_prose_is_usable](../../code/tests/test_tool_first_capabilities.py#L287).

### inspect_image_region arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "ad_id": {
      "type": "string"
    },
    "scope_id": {
      "type": [
        "string",
        "null"
      ]
    },
    "asset_index": {
      "type": "integer"
    },
    "box_bps": {
      "type": [
        "array",
        "null"
      ],
      "items": {
        "type": "integer"
      }
    },
    "production_crop": {
      "type": "boolean"
    },
    "include_ocr": {
      "type": "boolean"
    }
  },
  "required": [
    "ad_id",
    "scope_id",
    "asset_index",
    "box_bps",
    "production_crop",
    "include_ocr"
  ]
}
```

### inspect_image_region observed return shape

```json
{
  "path": "str",
  "source_sha256": "str",
  "box_bps": [
    "int"
  ],
  "production_crop": "bool",
  "approval": {
    "status": "str"
  },
  "copy_unchanged": "str",
  "cta_unchanged": "str",
  "source_size_px": [
    "int"
  ],
  "box_px": [
    "int"
  ],
  "size_px": [
    "int"
  ],
  "pixel_sha256": "str",
  "status": "str",
  "png_sha256": "str",
  "ocr": {
    "status": "str",
    "text": "str",
    "language": {
      "status": "str",
      "languages": [],
      "method": "str"
    },
    "method": "str",
    "trained_languages": "str",
    "uncertainty": "str"
  }
}
```

## inspect_language

Identify languages from actual ad copy and optional local OCR/audio. Independently read the target scope's recorded language and compare each modality. Never derives language from geography.

**Implementation** [tools.py · inspect_language](../../code/campaign/tools.py#L339) · **Scored invocations** 15.

**Example and evidence** Compare the content language of caption, CTA and OCR to the separately retrieved audience locale.

**Related checks** [test_ocr_language_ignores_stray_glyphs_but_retains_supported_mixed_lines](../../code/tests/test_tool_first_capabilities.py#L206).

### inspect_language arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "ad_id": {
      "type": "string"
    },
    "scope_id": {
      "type": "string"
    },
    "include_on_screen": {
      "type": "boolean"
    },
    "include_audio": {
      "type": "boolean"
    },
    "frames_ms": {
      "type": "array",
      "items": {
        "type": "integer"
      }
    }
  },
  "required": [
    "ad_id",
    "scope_id",
    "include_on_screen",
    "include_audio",
    "frames_ms"
  ]
}
```

### inspect_language observed return shape

```json
{
  "audience": {
    "language_setting": "str",
    "source": "str",
    "country": "str"
  },
  "copy": [
    {
      "field": "str",
      "text": "str",
      "status": "str",
      "languages": [
        "str"
      ],
      "aggregate_candidate": {
        "language": "str",
        "score": "float",
        "margin": "float"
      },
      "passages": [
        {
          "text": "str",
          "language": "str",
          "score": "float",
          "margin": "float"
        }
      ],
      "method": "str",
      "uncertainty": "str",
      "compatibility": "str"
    }
  ],
  "screen_examined": "bool",
  "on_screen": [
    {
      "path": "str",
      "sha256": "str",
      "frame_seek_ms": "NoneType",
      "status": "str",
      "text": "str",
      "language": {
        "status": "str",
        "languages": [],
        "method": "str",
        "compatibility": "str"
      },
      "method": "str",
      "trained_languages": "str",
      "uncertainty": "str"
    }
  ],
  "spoken": {
    "status": "str",
    "assets": []
  }
}
```

## inspect_video_segments

Inspect footage for a delivery, distinguish the covered playback window from full source duration, and seek original-source timestamps only within evidence-backed ranges. Use frames_ms=[] to sample each reported segment. Request frames near the clause or cue you need to verify.

**Implementation** [tools.py · inspect_video_segments](../../code/campaign/tools.py#L380) · **Scored invocations** 48.

**Example and evidence** Investigate a frame inside the served interval using the source timestamp. A master’s last shot may never have aired.

**Related checks** [test_real_segment_frames_and_tampered_boundary](../../code/tests/test_official_capabilities.py#L115), [test_served_window_pair_and_out_of_window_seek](../../code/tests/test_tool_first_capabilities.py#L78), [test_peer_shared_click_window_and_incomplete_archive_are_distinct](../../code/tests/test_tool_first_capabilities.py#L146).

### inspect_video_segments arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "delivery_id": {
      "type": "string"
    },
    "include_images": {
      "type": "boolean"
    },
    "frames_ms": {
      "type": "array",
      "items": {
        "type": "integer"
      }
    }
  },
  "required": [
    "delivery_id",
    "include_images",
    "frames_ms"
  ]
}
```

### inspect_video_segments observed return shape

```json
{
  "segments": [
    {
      "segment_report_id": "str",
      "segment_start_ms": "int",
      "segment_end_ms": "int",
      "playbacks_at_start": "int",
      "playbacks_at_end": "int",
      "cta_clicks": "int",
      "reported_on": "str",
      "valid_original_video_window": "bool",
      "frames_ms": [
        "int"
      ]
    }
  ],
  "video_paths": [
    "str"
  ],
  "playback": {
    "observed_ranges_ms": [
      [
        "int"
      ]
    ],
    "status": "str",
    "source_duration_ms": "int",
    "segment_report_ids": [
      "str"
    ]
  },
  "frames_outside_reported_ranges_ms": [],
  "status": "str",
  "duration_ms": "int",
  "picture_duration_ms": "int",
  "sha256": "str"
}
```

## optimize_bookings

Choose whole fixed quotes or multi-market packages without prorating. Supply sourced projections, overlap exclusions, shared caps and pooled versus per-market guardrails. If funding these fixed bookings, submit the same problem in allocation.booking_plan.

**Implementation** [booking.py · optimize](../../code/campaign/booking.py#L45) · **Scored invocations** 23.

**Example and evidence** Enumerate discrete options under a joint cap and market rate ceilings. Search covers the options supplied by the model.

**Related checks** [test_contradiction_needs_a_verbatim_evidence_quote](../../code/tests/test_corrections.py#L139), [test_quote_pair_and_plan_assembly](../../code/tests/test_tool_first_capabilities.py#L101), [test_quote_arithmetic_rejects_fractional_cents_missing_counts_and_projection_basis](../../code/tests/test_tool_first_capabilities.py#L121).

### optimize_bookings arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "options": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "option_id",
          "source_id",
          "legs"
        ],
        "properties": {
          "option_id": {
            "type": "string"
          },
          "source_id": {
            "type": "string"
          },
          "legs": {
            "type": "array",
            "items": {
              "type": "object",
              "additionalProperties": false,
              "required": [
                "ad_id",
                "scope_id",
                "spend_usd",
                "outcomes",
                "secondary_numerator",
                "secondary_denominator",
                "unit_contribution_usd",
                "incentive_usd"
              ],
              "properties": {
                "ad_id": {
                  "type": "string"
                },
                "scope_id": {
                  "type": "string"
                },
                "spend_usd": {
                  "type": "number"
                },
                "outcomes": {
                  "type": "number"
                },
                "secondary_numerator": {
                  "type": [
                    "integer",
                    "null"
                  ]
                },
                "secondary_denominator": {
                  "type": [
                    "integer",
                    "null"
                  ]
                },
                "unit_contribution_usd": {
                  "type": [
                    "number",
                    "null"
                  ]
                },
                "incentive_usd": {
                  "type": [
                    "number",
                    "null"
                  ]
                }
              }
            }
          }
        }
      }
    },
    "exclusive_sets": {
      "type": "array",
      "items": {
        "type": "array",
        "items": {
          "type": "string"
        }
      },
      "description": "Each set permits at most one option. Use overlapping pairs when two standalone quotes may coexist but each conflicts with the bundle."
    },
    "shared_caps": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "scope_ids",
          "max_usd",
          "source"
        ],
        "properties": {
          "scope_ids": {
            "type": "array",
            "items": {
              "type": "string"
            }
          },
          "max_usd": {
            "type": "number"
          },
          "source": {
            "type": "string"
          }
        }
      }
    },
    "secondary_limits": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "scope_ids",
          "per_market",
          "limit_pct",
          "operator"
        ],
        "properties": {
          "scope_ids": {
            "type": "array",
            "items": {
              "type": "string"
            }
          },
          "per_market": {
            "type": "boolean"
          },
          "limit_pct": {
            "type": "number"
          },
          "operator": {
            "type": "string",
            "enum": [
              "<=",
              ">="
            ]
          }
        }
      },
      "description": "Empty scope_ids selects all markets. Set per_market=false to pool counts; add a separate per_market=true constraint if requested."
    },
    "objective": {
      "type": "string",
      "enum": [
        "maximize_outcomes",
        "maximize_net_contribution",
        "minimize_cost_per_outcome"
      ]
    }
  },
  "required": [
    "options",
    "exclusive_sets",
    "shared_caps",
    "secondary_limits",
    "objective"
  ]
}
```

### optimize_bookings observed return shape

```json
{
  "selected_option_ids": [
    "str"
  ],
  "allocations": [
    {
      "allocation_usd": "float",
      "projected_outcomes": "float",
      "secondary_numerator": "int",
      "secondary_denominator": "int",
      "limit_id": "str"
    }
  ],
  "all_cells": [
    {
      "allocation_usd": "float",
      "projected_outcomes": "float",
      "secondary_numerator": "int",
      "secondary_denominator": "int",
      "limit_id": "str"
    }
  ],
  "problems": [],
  "unallocated_budget_usd": "float",
  "quoted_rollout_usd": "float",
  "projected_outcomes": "float",
  "projected_net_contribution_usd": "float",
  "secondary_checks": [
    {
      "numerator": "int",
      "denominator": "int",
      "rate_pct": "float",
      "limit_pct": "float",
      "operator": "str",
      "per_market": "bool"
    }
  ],
  "evaluated_combinations": "int",
  "rejections_by_constraint": {
    "mutually_exclusive": "int"
  },
  "sources": [
    "str"
  ],
  "input_options": [
    {
      "option_id": "str",
      "source_id": "str",
      "legs": [
        {
          "spend_usd": "int",
          "outcomes": "int",
          "secondary_numerator": "int",
          "secondary_denominator": "int",
          "unit_contribution_usd": "int",
          "incentive_usd": "int"
        }
      ]
    }
  ],
  "limit_policy": "str"
}
```

## project_booking

Deterministic projection from historical spend and qualifying outcomes, optional floor rounding, signed contribution, incentives and incremental cost. Returns break-even sensitivity.

**Implementation** [booking.py · projection](../../code/campaign/booking.py#L23) · **Scored invocations** 133.

**Example and evidence** Project qualifying orders and contribution for one full signed package. Keep the quote scope and rounding explicit.

**Related checks** [test_contradiction_needs_a_verbatim_evidence_quote](../../code/tests/test_corrections.py#L139), [test_quote_pair_and_plan_assembly](../../code/tests/test_tool_first_capabilities.py#L101), [test_quote_arithmetic_rejects_fractional_cents_missing_counts_and_projection_basis](../../code/tests/test_tool_first_capabilities.py#L121).

### project_booking arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "historical_spend": {
      "type": "number"
    },
    "historical_outcomes": {
      "type": "number"
    },
    "booking_spend": {
      "type": "number"
    },
    "contribution_per_outcome": {
      "type": [
        "number",
        "null"
      ]
    },
    "incentive_per_outcome": {
      "type": "number"
    },
    "incremental_cost": {
      "type": "number"
    },
    "round_down": {
      "type": "boolean"
    }
  },
  "required": [
    "historical_spend",
    "historical_outcomes",
    "booking_spend",
    "contribution_per_outcome",
    "incentive_per_outcome",
    "incremental_cost",
    "round_down"
  ]
}
```

### project_booking observed return shape

```json
{
  "projected_outcomes": "float",
  "proportional_unrounded": "float",
  "net_contribution_usd": "NoneType",
  "outcome_cost_usd": "float",
  "outcomes_per_historical_dollar": "float",
  "break_even_outcomes": "NoneType",
  "required_contribution_per_outcome_usd": "float",
  "sensitivity_one_outcome_usd": "NoneType",
  "rounding": "str"
}
```

## resolve_placement_authority

Read the placement record in force at the deadline, earlier revisions, future clearance and exact request terms.

**Implementation** [creative_evidence.py · placement_authority](../../code/campaign/creative_evidence.py#L32) · **Scored invocations** 257.

**Example and evidence** Distinguish signed clearance currently effective from a provisional record and future authorization.

**Related checks** [test_approved_delivered_package_requires_clearance_for_changed_challenger](../../code/tests/test_tool_first_capabilities.py#L160).

### resolve_placement_authority arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "ad_id": {
      "type": "string"
    },
    "scope_id": {
      "type": "string"
    }
  },
  "required": [
    "ad_id",
    "scope_id"
  ]
}
```

### resolve_placement_authority observed return shape

```json
{
  "as_of": "str",
  "decision_deadline": "str",
  "current": {
    "limit_id": "str",
    "max_spend_usd": "float",
    "remaining_capacity": "NoneType",
    "effective_on": "str",
    "reported_on": "str",
    "reason": "str"
  },
  "approved_delivered_package": "bool",
  "signed_image_format": "NoneType",
  "earlier": [
    {
      "limit_id": "str",
      "max_spend_usd": "float",
      "remaining_capacity": "NoneType",
      "effective_on": "str",
      "reported_on": "str",
      "reason": "str"
    }
  ],
  "future": [],
  "request": {
    "source_id": "str",
    "question": "str"
  }
}
```

## submit_plan

Submit the final plan. Amounts, metric values and test costs are computed from your choices.

**Implementation** [plan.py · assemble](../../code/campaign/plan.py#L98) · **Scored invocations** 606.

**Example and evidence** Propose the scored fields after collecting decision-changing evidence. The agent returns errors or review findings when checks fail.

**Related checks** [test_different_choices_give_different_plans](../../code/tests/test_agent_offline.py#L267), [test_persistent_deficiency_repairs_then_escalates_and_keeps_a_verified_plan](../../code/tests/test_agent_offline.py#L313), [test_clean_plan_is_accepted_after_one_review](../../code/tests/test_agent_offline.py#L329).

### submit_plan arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "allocation": {
      "type": "object",
      "additionalProperties": false,
      "required": [
        "order",
        "shared_caps",
        "limit_policy",
        "booking_plan"
      ],
      "description": "Use allocate arguments for ordinary allocations. For a menu of fixed quoted alternatives, supply the same verified input as optimize_bookings in booking_plan and use empty order/shared_caps.",
      "properties": {
        "booking_plan": {
          "type": [
            "object",
            "null"
          ],
          "additionalProperties": false,
          "required": [
            "options",
            "exclusive_sets",
            "shared_caps",
            "secondary_limits",
            "objective"
          ],
          "properties": {
            "options": {
              "type": "array",
              "items": {
                "type": "object",
                "additionalProperties": false,
                "required": [
                  "option_id",
                  "source_id",
                  "legs"
                ],
                "properties": {
                  "option_id": {
                    "type": "string"
                  },
                  "source_id": {
                    "type": "string"
                  },
                  "legs": {
                    "type": "array",
                    "items": {
                      "type": "object",
                      "additionalProperties": false,
                      "required": [
                        "ad_id",
                        "scope_id",
                        "spend_usd",
                        "outcomes",
                        "secondary_numerator",
                        "secondary_denominator",
                        "unit_contribution_usd",
                        "incentive_usd"
                      ],
                      "properties": {
                        "ad_id": {
                          "type": "string"
                        },
                        "scope_id": {
                          "type": "string"
                        },
                        "spend_usd": {
                          "type": "number"
                        },
                        "outcomes": {
                          "type": "number"
                        },
                        "secondary_numerator": {
                          "type": [
                            "integer",
                            "null"
                          ]
                        },
                        "secondary_denominator": {
                          "type": [
                            "integer",
                            "null"
                          ]
                        },
                        "unit_contribution_usd": {
                          "type": [
                            "number",
                            "null"
                          ]
                        },
                        "incentive_usd": {
                          "type": [
                            "number",
                            "null"
                          ]
                        }
                      }
                    }
                  }
                }
              }
            },
            "exclusive_sets": {
              "type": "array",
              "items": {
                "type": "array",
                "items": {
                  "type": "string"
                }
              },
              "description": "Each set permits at most one option. Use overlapping pairs when two standalone quotes may coexist but each conflicts with the bundle."
            },
            "shared_caps": {
              "type": "array",
              "items": {
                "type": "object",
                "additionalProperties": false,
                "required": [
                  "scope_ids",
                  "max_usd",
                  "source"
                ],
                "properties": {
                  "scope_ids": {
                    "type": "array",
                    "items": {
                      "type": "string"
                    }
                  },
                  "max_usd": {
                    "type": "number"
                  },
                  "source": {
                    "type": "string"
                  }
                }
              }
            },
            "secondary_limits": {
              "type": "array",
              "items": {
                "type": "object",
                "additionalProperties": false,
                "required": [
                  "scope_ids",
                  "per_market",
                  "limit_pct",
                  "operator"
                ],
                "properties": {
                  "scope_ids": {
                    "type": "array",
                    "items": {
                      "type": "string"
                    }
                  },
                  "per_market": {
                    "type": "boolean"
                  },
                  "limit_pct": {
                    "type": "number"
                  },
                  "operator": {
                    "type": "string",
                    "enum": [
                      "<=",
                      ">="
                    ]
                  }
                }
              },
              "description": "Empty scope_ids selects all markets. Set per_market=false to pool counts; add a separate per_market=true constraint if requested."
            },
            "objective": {
              "type": "string",
              "enum": [
                "maximize_outcomes",
                "maximize_net_contribution",
                "minimize_cost_per_outcome"
              ]
            }
          }
        },
        "order": {
          "type": "array",
          "items": {
            "type": "object",
            "additionalProperties": false,
            "required": [
              "ad_id",
              "scope_id",
              "max_usd",
              "increment_usd",
              "reason"
            ],
            "properties": {
              "ad_id": {
                "type": "string"
              },
              "scope_id": {
                "type": "string"
              },
              "max_usd": {
                "type": [
                  "number",
                  "null"
                ]
              },
              "increment_usd": {
                "type": [
                  "number",
                  "null"
                ]
              },
              "reason": {
                "type": "string"
              }
            }
          }
        },
        "shared_caps": {
          "type": "array",
          "items": {
            "type": "object",
            "additionalProperties": false,
            "required": [
              "scope_ids",
              "max_usd",
              "source"
            ],
            "properties": {
              "scope_ids": {
                "type": "array",
                "items": {
                  "type": "string"
                }
              },
              "max_usd": {
                "type": "number"
              },
              "source": {
                "type": "string"
              }
            }
          }
        },
        "limit_policy": {
          "type": "string",
          "enum": [
            "in_force_at_deadline",
            "latest_visible",
            "strictest_visible"
          ]
        }
      }
    },
    "metric_cells": {
      "type": "array",
      "description": "Every ad x scope that affects the decision (funded and rejected).",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "ad_id",
          "scope_id",
          "value_per_outcome_usd",
          "outcome_report_ids",
          "primary_status_override",
          "secondary_status_override",
          "status_reason",
          "fixed_cohort_scenario"
        ],
        "properties": {
          "ad_id": {
            "type": "string"
          },
          "scope_id": {
            "type": "string"
          },
          "value_per_outcome_usd": {
            "type": [
              "number",
              "null"
            ]
          },
          "outcome_report_ids": {
            "type": "array",
            "items": {
              "type": "string"
            }
          },
          "primary_status_override": {
            "type": [
              "string",
              "null"
            ],
            "enum": [
              "confirmed",
              "pending",
              "unavailable",
              "partial_window",
              "projected",
              null
            ]
          },
          "secondary_status_override": {
            "type": [
              "string",
              "null"
            ],
            "enum": [
              "confirmed",
              "pending",
              "unavailable",
              "partial_window",
              "projected",
              null
            ]
          },
          "status_reason": {
            "type": [
              "string",
              "null"
            ]
          },
          "fixed_cohort_scenario": {
            "type": [
              "object",
              "null"
            ],
            "additionalProperties": false,
            "required": [
              "reviewed",
              "observed_events",
              "fixed_cohort",
              "source_id"
            ],
            "properties": {
              "reviewed": {
                "type": "integer"
              },
              "observed_events": {
                "type": "integer"
              },
              "fixed_cohort": {
                "type": "integer"
              },
              "source_id": {
                "type": "string"
              }
            }
          }
        }
      }
    },
    "creative_recommendations": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "ad_variant_id",
          "element",
          "proposed_change",
          "reference",
          "reason",
          "source_id",
          "production_brief"
        ],
        "properties": {
          "ad_variant_id": {
            "type": [
              "string",
              "null"
            ]
          },
          "element": {
            "type": "string"
          },
          "proposed_change": {
            "type": "string"
          },
          "reference": {
            "type": [
              "string",
              "null"
            ]
          },
          "reason": {
            "type": [
              "string",
              "null"
            ]
          },
          "source_id": {
            "type": [
              "string",
              "null"
            ]
          },
          "production_brief": {
            "type": [
              "object",
              "null"
            ],
            "additionalProperties": false,
            "required": [
              "scene",
              "copy",
              "cta",
              "performance_evidence"
            ],
            "properties": {
              "scene": {
                "type": [
                  "string",
                  "null"
                ]
              },
              "copy": {
                "type": [
                  "string",
                  "null"
                ]
              },
              "cta": {
                "type": [
                  "string",
                  "null"
                ]
              },
              "performance_evidence": {
                "type": "array",
                "items": {
                  "type": "string"
                }
              }
            }
          }
        }
      }
    },
    "comparisons": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "status",
          "comparison_id",
          "arms",
          "varied",
          "held_fixed",
          "finding",
          "decision_rule",
          "test_cost",
          "test_inventory"
        ],
        "properties": {
          "status": {
            "type": "string",
            "enum": [
              "analyzed",
              "proposed"
            ]
          },
          "comparison_id": {
            "type": [
              "string",
              "null"
            ]
          },
          "arms": {
            "type": "array",
            "items": {
              "type": "string"
            }
          },
          "varied": {
            "type": "array",
            "items": {
              "type": "string"
            }
          },
          "held_fixed": {
            "type": "array",
            "items": {
              "type": "string"
            }
          },
          "finding": {
            "type": [
              "string",
              "null"
            ]
          },
          "decision_rule": {
            "type": [
              "string",
              "null"
            ]
          },
          "test_inventory": {
            "type": [
              "object",
              "null"
            ],
            "additionalProperties": false,
            "required": [
              "arms",
              "one_time_fees_usd",
              "total_media_usd",
              "start_date",
              "review_days",
              "use_by_date"
            ],
            "properties": {
              "arms": {
                "type": "array",
                "items": {
                  "type": "object",
                  "additionalProperties": false,
                  "required": [
                    "participants",
                    "participants_per_day",
                    "available_participants",
                    "media_usd_per_participant",
                    "fixed_media_usd"
                  ],
                  "properties": {
                    "participants": {
                      "type": "integer"
                    },
                    "participants_per_day": {
                      "type": "integer"
                    },
                    "available_participants": {
                      "type": [
                        "integer",
                        "null"
                      ]
                    },
                    "media_usd_per_participant": {
                      "type": [
                        "number",
                        "null"
                      ]
                    },
                    "fixed_media_usd": {
                      "type": [
                        "number",
                        "null"
                      ]
                    }
                  }
                }
              },
              "one_time_fees_usd": {
                "type": "number"
              },
              "total_media_usd": {
                "type": [
                  "number",
                  "null"
                ]
              },
              "start_date": {
                "type": [
                  "string",
                  "null"
                ]
              },
              "review_days": {
                "type": [
                  "integer",
                  "null"
                ]
              },
              "use_by_date": {
                "type": [
                  "string",
                  "null"
                ]
              }
            }
          },
          "test_cost": {
            "type": [
              "object",
              "null"
            ],
            "additionalProperties": false,
            "required": [
              "arm_media_usd",
              "one_time_fees_usd",
              "start_date",
              "delivery_days",
              "review_days",
              "use_by_date"
            ],
            "properties": {
              "arm_media_usd": {
                "type": "array",
                "items": {
                  "type": "number"
                }
              },
              "one_time_fees_usd": {
                "type": "number"
              },
              "start_date": {
                "type": [
                  "string",
                  "null"
                ]
              },
              "delivery_days": {
                "type": [
                  "integer",
                  "null"
                ]
              },
              "review_days": {
                "type": [
                  "integer",
                  "null"
                ]
              },
              "use_by_date": {
                "type": [
                  "string",
                  "null"
                ]
              }
            }
          }
        }
      }
    },
    "evidence_refs": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "source_id",
          "detail"
        ],
        "properties": {
          "source_id": {
            "type": "string"
          },
          "detail": {
            "type": "string"
          }
        }
      }
    },
    "rationale": {
      "type": "string"
    },
    "requirements": {
      "type": "array",
      "description": "Checklist: EVERY explicit ask in the request (question, figure to report, thing to check, compare, decide or explain), each with your answer exactly as the submitted output states it.",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "ask",
          "answer",
          "where"
        ],
        "properties": {
          "ask": {
            "type": "string",
            "description": "the ask, in the request's own words"
          },
          "answer": {
            "type": "string",
            "description": "the answer, with its figures"
          },
          "where": {
            "type": "string",
            "enum": [
              "rationale",
              "allocation",
              "metric_cells",
              "comparisons",
              "creative_recommendations",
              "unallocated"
            ]
          }
        }
      }
    },
    "review_responses": {
      "type": "array",
      "description": "Only after a review: one entry per review finding.",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "finding",
          "action",
          "reason"
        ],
        "properties": {
          "finding": {
            "type": "string"
          },
          "action": {
            "type": "string",
            "enum": [
              "fixed",
              "dismissed"
            ]
          },
          "reason": {
            "type": "string"
          }
        }
      }
    }
  },
  "required": [
    "allocation",
    "metric_cells",
    "creative_recommendations",
    "comparisons",
    "evidence_refs",
    "rationale",
    "requirements",
    "review_responses"
  ]
}
```

### submit_plan observed return shape

```json
{"status": "accepted"}
```

## test_feasibility

Use for separate quoted arm prices. Supply a price for each of at least two arms. If the signed price is a single slot total, use test_inventory with total_media_usd.

**Implementation** [compute.py · test_feasibility](../../code/campaign/compute.py#L313) · **Scored invocations** 16.

**Example and evidence** Compare two arm quotes and fees with the residual budget. Include settlement timing when the request specifies it.

**Related checks** [test_strict_generation_preserves_blocker_without_publishing_fallback](../../code/tests/test_agent_offline.py#L91), [test_real_image_and_video_frames](../../code/tests/test_agent_offline.py#L169), [test_pending_is_not_zero_and_zero_is_confirmed](../../code/tests/test_agent_offline.py#L207).

### test_feasibility arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "arm_media_usd": {
      "type": "array",
      "items": {
        "type": "number"
      },
      "description": "One media price per arm; pass both arms."
    },
    "one_time_fees_usd": {
      "type": "number"
    },
    "start_date": {
      "type": [
        "string",
        "null"
      ]
    },
    "delivery_days": {
      "type": [
        "integer",
        "null"
      ]
    },
    "review_days": {
      "type": [
        "integer",
        "null"
      ]
    },
    "use_by_date": {
      "type": [
        "string",
        "null"
      ]
    }
  },
  "required": [
    "arm_media_usd",
    "one_time_fees_usd",
    "start_date",
    "delivery_days",
    "review_days",
    "use_by_date"
  ]
}
```

### test_feasibility observed return shape

```json
{
  "estimated_cost_usd": "int",
  "available_for_test_usd": "float",
  "fits_budget": "bool"
}
```

## test_inventory

Compute participants, media plus fees, and delivery and settlement for priced arms running in parallel. Uses the money left after allocate. Call for each inventory option you consider.

**Implementation** [compute.py · test_inventory](../../code/campaign/compute.py#L468) · **Scored invocations** 10.

**Example and evidence** Assess unique eligible participants, arm minima, throughput and time to report before proposing a launch.

**Related checks** [test_strict_generation_preserves_blocker_without_publishing_fallback](../../code/tests/test_agent_offline.py#L91), [test_real_image_and_video_frames](../../code/tests/test_agent_offline.py#L169), [test_pending_is_not_zero_and_zero_is_confirmed](../../code/tests/test_agent_offline.py#L207).

### test_inventory arguments

```json
{
  "type": "object",
  "additionalProperties": false,
  "properties": {
    "arms": {
      "type": "array",
      "items": {
        "type": "object",
        "additionalProperties": false,
        "required": [
          "participants",
          "participants_per_day",
          "available_participants",
          "media_usd_per_participant",
          "fixed_media_usd"
        ],
        "properties": {
          "participants": {
            "type": "integer"
          },
          "participants_per_day": {
            "type": "integer"
          },
          "available_participants": {
            "type": [
              "integer",
              "null"
            ]
          },
          "media_usd_per_participant": {
            "type": [
              "number",
              "null"
            ]
          },
          "fixed_media_usd": {
            "type": [
              "number",
              "null"
            ]
          }
        }
      }
    },
    "one_time_fees_usd": {
      "type": "number"
    },
    "total_media_usd": {
      "type": [
        "number",
        "null"
      ]
    },
    "start_date": {
      "type": [
        "string",
        "null"
      ]
    },
    "review_days": {
      "type": [
        "integer",
        "null"
      ]
    },
    "use_by_date": {
      "type": [
        "string",
        "null"
      ]
    }
  },
  "required": [
    "arms",
    "one_time_fees_usd",
    "total_media_usd",
    "start_date",
    "review_days",
    "use_by_date"
  ]
}
```

### test_inventory observed return shape

```json
{
  "estimated_cost_usd": "int",
  "available_for_test_usd": "float",
  "fits_budget": "bool",
  "fits_deadline": "bool",
  "result_ready_on": "str",
  "timing_basis": "str",
  "arms": [
    {
      "participants": "int",
      "participants_per_day": "int",
      "available_participants": "int",
      "media_usd_per_participant": "NoneType",
      "fixed_media_usd": "int",
      "media_usd": "int",
      "fits_participants": "bool"
    }
  ],
  "total_media_usd": "int",
  "fits_participants": "bool",
  "one_time_fees_usd": "int",
  "participants_total": "int",
  "start_date": "str",
  "review_days": "int",
  "use_by_date": "str"
}
```
