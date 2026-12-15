# Visual system and asset inventory

Original, self-contained SVGs use dark surfaces (#050505 and #101010), green accents and data (#22C55E and #16A34A), and white or muted-white type (#FFFFFF and #D4D4D4). Black is the dominant canvas, green marks data and progression, and white carries text. The approximate 70/20/10 palette guides the asset set. Individual charts vary according to data density.

Each asset has an accessible title, SVG description, responsive viewBox and a companion explanation below. Files use no scripts, external fonts, web dependencies or embedded source media. The social preview is 1280×640 and uses the same graphic language.

| Asset | Text alternative |
| --- | --- |
| [achievement](achievement.svg) | World Rank #7, Gold Medal, Top 1%, and official 84.9/100. Results announced December 15, 2026. |
| [achievement-scores](achievement-scores.svg) | Code quality 26.1/30, agent output 24.3/30, AI interview 25.5/30, chat transcript 9/10. |
| [architecture](architecture.svg) | Request and policy: Campaign, budget, objective and cutoff · Evidence packet: SQLite records, brief and scoped media · Autonomous agent: Responses API selects tools and submits plan · Local computation: Metrics, eligibility and constrained spend · Review and checkpoint: Critic, repair and selected candidate · Independent evaluation: SQL replay, trajectory and semantic verdict |
| [cost](cost.svg) | Generation: $16.20  · Evaluation: $8.45  · Combined: $24.65  |
| [dashboard](dashboard.svg) | 500 plans, 17 investigation tools, 416 semantic passes and $24.65 total API cost. |
| [data-model](data-model.svg) | Requests → scopes: Budget, objective, audience and placement · Ads → deliveries: Ad identity, media and scoped spend · Reports → deliveries: Outcomes, secondary rates and video · Limits and comparisons: Authority by ad/scope · arms by delivery |
| [evaluator](evaluator.svg) | Contract and SQL: Recompute amounts, cutoffs and source links · Replay the trajectory: Check what the agent actually investigated · Semantic judge: Review claims and selected media witnesses · Record verdict: PASS, FAIL, PARTIAL or UNKNOWN |
| [hero](hero.svg) | A frozen multimodal agent for campaign evidence, experiments and budget allocation. |
| [latency](latency.svg) | p50: 24.75 s  · p95: 64.35 s  · Maximum: 113.9 s  |
| [lifecycle](lifecycle.svg) | Load the request: Resolve the campaign and scope · Gather evidence: Select tools and inspect results · Propose a plan: Assemble evidence and metrics · Verify constraints: Check caps, scope and contract · Repair as needed: Bound further turns and escalation · Persist the decision: Checkpoint and write the selected row |
| [limitations](limitations.svg) | Creative authorization: Modelled fit can miss a signed conflict · Financial authority: Check historical and future terms separately · Evaluator calibration: Independent labels for objective controls · Operational checks: Verify cache provenance and trace completeness |
| [multimodal](multimodal.svg) | Read copy and CTA: Independent text and audience language · Decode media: Gallery order, frames and bounded audio · Inspect a region: Original pixels, OCR and crop geometry · Resolve delivered view: Signed placement and exact playback window |
| [optimization](optimization.svg) | Candidate options: Actual quote, fixed blocks and scope · Balanced constraints: Budget, eligibility, caps and exclusivity · Projected results: Whole qualifying outcomes and economics · Choose a feasible plan: Compare market and portfolio limits |
| [rank-badge](rank-badge.svg) | HackerRank Orchestrate December 2026. Final World Rank #7, Gold, Top 1%. |
| [reliability](reliability.svg) | 103 / 102 unit tests: Checkout and portable suites · 37 scripted samples: Offline harness exercises · 180 malformed calls: Controlled errors on every probe · 4 of 8 mutations: Detected by deterministic checks |
| [reviewer](reviewer.svg) | Verify proposal: Deterministic checks flag structural issues · Review evidence: Critic distinguishes backed and advisory · Bounded repair: Gather more evidence or escalate once · Choose a supported plan: Deficiencies, advisory notes and recency |
| [temporal](temporal.svg) | Visibility: Report must exist by the evidence cutoff · Revision: Use the relevant visible authoritative record · Effectivity: Permission must cover the planned action · Applicability: Future quotes do not establish past value |
| [timeline](timeline.svg) | Contract and baseline: Profile data, source joins and budget guard · Diagnostics: Compare models and target failure families · December 13 scored run: Freeze source, generate 500 and evaluate · December 15 final results: World Rank #7, Gold, 84.9/100 |
| [tokens](tokens.svg) | Input: 26.88M  · Cached input: 13.73M  · Output: 1.50M  |
| [tool-frequency](tool-frequency.svg) | inspect_creative: 746  · get_records: 586  · compute_cell_metrics: 542  · allocate: 483  · resolve_placement_authority: 257  · project_booking: 133  · compare_peer_context: 101  · analyze_comparison: 96  · inspect_video_segments: 48  · bound_unresolved_secondary: 39  · inspect_image_region: 30  · inspect_audio: 29  · optimize_bookings: 23  · test_feasibility: 16  · inspect_language: 15  · test_inventory: 10  · forecast_cell: 1  |
| [tool-selection](tool-selection.svg) | Evidence: Records, placement, media and language · Measurement: Cells, comparisons, forecasts and bounds · Decisions: Bookings, allocations and experiment fit · Submission: Structured proposal for local verification |
| [trace-completeness](trace-completeness.svg) | 500 / 500 rows: Reconstructed from saved proposals · 2,183 / 2,183: Generation exchanges accounted for · 2,705 / 2,711: Explicit provider response records · 500 / 500 verdicts: Terminal judge results after retries |
| [verdicts](verdicts.svg) | PASS: 416  · FAIL: 49  · PARTIAL: 12  · UNKNOWN: 23  |
| [version-comparison](version-comparison.svg) | v2 deterministic PASS: 493  · Final deterministic PASS: 500  · v2 original semantic PASS: 427  · Final original semantic PASS: 416  |

[Social preview PNG](social-preview.png). The artwork identifies Campaign Intelligence Agent and the final December World Rank #7, Gold Medal, Top 1%, and official score of 84.9/100.

## Official achievement evidence

- [Animated HackerRank certificate](evidence/hackerrank-orchestrate-december26.gif). Original 720 × 490 GIF with 48 frames and continuous looping.
- [Full desktop leaderboard screenshot](evidence/final-leaderboard.png) and [annotated leaderboard screenshot](evidence/final-leaderboard-highlight.png). Both are the supplied PNGs. The annotated capture is the gallery preview and opens the full desktop capture. See the [official leaderboard](https://www.hackerrank.com/contests/hackerrank-orchestrate-december26/challenges/are-the-campaigns-working/leaderboard) for the readable score table.

All three files are preserved byte for byte. The certificate and leaderboard imagery retain their original attribution and are outside the repository’s Apache-2.0 license for contributor-owned work.
