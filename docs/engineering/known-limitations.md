# Known limitations

- The schema and supplied input assumptions are specific to HackerRank’s marketing workload. No arbitrary ad-platform integration has been implemented.
- Placement and creative claims can need semantic and visual interpretation. Unresolved eligibility can survive as in case 595.
- Some financial and peer claims escaped independent deterministic checks. Structured creative coverage fell relative to v2.
- Shared model assumptions and sparse witnesses can affect solver and judge outputs. A fully independently labelled human calibration set was not available.
- Reviewer revisions changed presentation and evidence fields while leaving the first verified allocations unchanged in this run.
- English OCR was used for the scored run. Mixed-language OCR validation was separate. The two audited Red Bull tracks support English singing over music with independent dialogue uncertain.
- Caching and prompt trust boundaries need additional controls. Some historical response payloads were unavailable.

[Detailed root causes](failure-analysis.md) · [Evaluator limits](../evaluation/evaluator-limitations.md)
