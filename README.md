# Campaign Intelligence Agent

![Campaign Intelligence Agent, an evidence-driven multimodal AI agent for marketing decisions.](docs/assets/hero.svg)
**World Rank #7 · Gold Medal · Top 1%** in **HackerRank Orchestrate December 2026**. HackerRank announced the final results on December 15, 2026.

![HackerRank Orchestrate December 2026. World Rank 7, Gold Medal, Top 1%, and official final score of 84.9 out of 100.](docs/assets/achievement.svg)
![Competition score breakdown. Code quality 26.1 of 30, agent output 24.3 of 30, AI interview 25.5 of 30, and chat transcript 9 of 10.](docs/assets/achievement-scores.svg)

**84.9/100 official score.** Code quality 26.1/30 · Agent output 24.3/30 · AI interview 25.5/30 · Chat transcript 9/10.

### Official evidence

<p>
  <a href="docs/assets/evidence/hackerrank-orchestrate-december26.gif"><img src="docs/assets/evidence/hackerrank-orchestrate-december26.gif" width="440" alt="Animated HackerRank Orchestrate December 2026 certificate for Nitish R.G., showing final rank 7 out of 4,459 participants"></a>
  <a href="docs/assets/evidence/final-leaderboard.png"><img src="docs/assets/evidence/final-leaderboard-highlight.png" width="154" alt="Final HackerRank leaderboard screenshot with a red callout marking Nitish R.G.’s seventh-place result and its score breakdown"></a>
</p>

The certificate displays **4,459 participants**. The leaderboard displays **4,448 entries**. Open the certificate to view its original GIF or the leaderboard preview to view the full desktop capture. [Original annotated capture](docs/assets/evidence/final-leaderboard-highlight.png).

[Official final leaderboard](https://www.hackerrank.com/contests/hackerrank-orchestrate-december26/challenges/are-the-campaigns-working/leaderboard) · [Achievement and score breakdown](docs/competition/achievement.md)

An evidence-driven multimodal AI agent for campaign analysis, experiment evaluation and constrained budget allocation. It uses LLM tool calling to decide what evidence to inspect, Python and SQLite to compute and verify the results, and a separate evaluator to check the resulting plans. The implementation is the unchanged December competition entry.

![Scored run dashboard showing 500 plans, 17 tools, 416 internal semantic passes and $24.65 metered cost.](docs/assets/dashboard.svg)

| Scored requests | Investigation tools | Internal semantic verdicts | Generation + evaluation |
|---:|---:|---|---:|
| 500 | 17 | 416 PASS · 49 FAIL · 12 PARTIAL · 23 UNKNOWN | $24.65185685 |

## What it solves

Given a campaign objective, available budget, evidence cutoff and safety constraints, the agent recommends which ad variants to fund and which spend to hold. It cites the supporting source records and assesses whether experiment assignments and observed results support the comparison.

## Core capabilities

- **Campaign analytics** combines dated deliveries, outcomes, secondary metrics and campaign briefs.
- **Multimodal evidence** separates copy, CTA, audience language, image text, audio and delivered video.
- **Experiment evaluation** reconstructs comparison arms and flags overlap, confounding and unresolved results.
- **Constrained optimization** handles indivisible bookings, mutual exclusions, shared caps and market rules.
- **Agent evaluation and observability** retain observable inputs, evidence, checks, usage and selection history for local audits.

## Architecture

![Generation and independent evaluation lanes, from campaign request to checked plans and verdicts.](docs/assets/architecture.svg)

The Responses API proposes investigations and decisions. Local tools query SQLite, inspect media, calculate metrics and check feasibility. A reviewer can request repairs. A separate evaluation path independently recomputes evidence and adds semantic verdicts. [System design](docs/architecture/system-design.md)

## How the agent works

1. Build a case packet from the request, brief and dated records.
2. Let the model select investigation and computation tools.
3. Assemble and verify a candidate plan, then allow bounded repair or escalation.
4. Checkpoint the selected candidate and evaluate the completed row independently.

<details>
<summary>Agent lifecycle and reviewer behavior</summary>

![Case packet, autonomous tool loop, proposal, verification, repair and checkpoint.](docs/assets/lifecycle.svg)
![Candidate review ranks supported plans using backed deficiencies and advisory observations.](docs/assets/reviewer.svg)

[Agent lifecycle](docs/architecture/agent-lifecycle.md) · [Reviewer and repair](docs/architecture/reviewer-and-repair.md)

</details>

## Technical stack

Python 3.14.3 · SQLite · OpenAI Responses API · Pillow · PyAV · FFmpeg · Tesseract · faster-whisper · Lingua · MediaPipe · pytest. The scored path used `gpt-6.1-terra` with one `gpt-6.2-sol` escalation. [Exact configuration](docs/reference/configuration.md)

## Quickstart

Start with a key-free CLI check from the repository root.

```powershell
py -3.14 -m venv .venv
$python = (Resolve-Path .venv/Scripts/python.exe).Path
& $python -m pip install -r code/requirements-scored.txt
& $python code/main.py --help
& $python code/evaluation/main.py --help
```

For offline sample generation and tests, use an authorized copy of the official input pack. [Quickstart](docs/guides/quickstart.md) · [Dataset setup](docs/guides/dataset-setup.md) · [Advanced reproduction](docs/guides/reproducibility.md)

## Tool ecosystem

![Tools grouped into evidence retrieval, measurement and constrained decisions.](docs/assets/tool-selection.svg)

The [tool reference](docs/reference/tools.md) covers 17 investigation tools and the separate `submit_plan` interface, with exact schemas, return shapes and regression anchors.

## Evaluation and benchmark highlights

![Internal semantic verdict distribution. PASS 416, FAIL 49, PARTIAL 12, UNKNOWN 23.](docs/assets/verdicts.svg)

- **500/500** rows passed deterministic checks. **416/500 (83.2%)** received internal semantic PASS. HackerRank’s official result was **84.9/100** across four competition categories.
- **103** checkout regression tests passed. The extracted package passed **102** portable tests and processed all **37** scripted sample requests.
- **180/180** malformed calls returned controlled errors. Deterministic grading caught **4/8** selected adversarial answer mutations.
- The earlier strict targeted trials passed **21/24** on the first attempt, **23/24** within two attempts and **21/24** on both attempts.

[Full benchmark](docs/evaluation/benchmark-results.md) · [Methodology](docs/evaluation/methodology.md) · [Counterfactuals](docs/evaluation/counterfactual-testing.md)

## Cost and latency

Generation cost **$16.20037455**, evaluation **$8.45148230**. Mean combined cost was **$0.0493 per request**. Per-case generation latency was **24.75 s p50**, **64.35 s p95**, and **113.9 s max** under the scored worker and cache configuration. [Cost and latency methods](docs/evaluation/cost-and-latency.md)

## Reliability and security

The runtime reserves budget before calls and checkpoints completed cases. All 500 rows reconstructed from saved choices. The audit exposed weaknesses in retrieved-content trust, creative authorization, cache provenance and judge evidence. The agent recommends allocations for human review. [Reliability](docs/evaluation/reliability.md) · [Security](docs/engineering/security-and-safety.md)

## Example decisions

| Case | What the audit established |
|---|---|
| 293 / 442 | The same booking menu yields different allocations when funded markets have individual safety caps. |
| 638 / 639 | A crop can remove conflicting visual text only when current placement authority permits it. |
| 642 / 643 | An unresolved count in a fixed cohort can move the worst-case rate over the authorization threshold. |
| 470 | A future-only rate can support a booking forecast while leaving historical net value unsupported. |
| 595 | The model committed $150 while storefront eligibility was unresolved. It motivates a fail-closed authorization gate. |

## Repository structure

| Path | Contents |
|---|---|
| `code/campaign/` | Agent loop, prompts, tools, media, planning and optimization |
| `code/costguard/` | Budget reservations, usage ledger and reporting |
| `code/evaluation/` | Independent contract, evidence, trajectory and semantic checks |
| `code/tests/` | Existing regression tests |
| `docs/` | Architecture, source reference, evaluation and release history |
| `.github/` | Contribution and issue templates |

## Documentation

[Documentation index](docs/README.md) · [FAQ](docs/faq.md) · [Function reference](docs/reference/functions.md) · [Visual inventory](docs/assets/README.md) · [Public release manifest](docs/competition/submission-provenance.md)

## Limitations

The adapters target the December challenge data model. The scored OCR used English trained data. Creative ambiguity, temporal financial authority and correlated solver/judge errors remain material. [Known limitations](docs/engineering/known-limitations.md)

## Roadmap

Priorities are a fail-closed placement gate, held-out adversarial cases, independent calibration and financial authority checks. [Roadmap](docs/engineering/roadmap.md)

## Contributing

Start with a terminology correction, evidence pointer, synthetic counterfactual or test proposal. [Contribution guide](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md) · [Security reporting](SECURITY.md)

## License

Apache-2.0 applies to the contributor-owned code, documentation and graphics included here. The official challenge inputs and third-party assets are held separately. [License](LICENSE) · [NOTICE](NOTICE)

## Credits and competition provenance

Created by Nitish R G for HackerRank Orchestrate December 2026. The implementation comes from freeze `freeze-20261213T093307Z` and run `scored-final-20261213`. This release adds documentation and graphics. [Event](https://www.hackerrank.com/hackerrank-orchestrate-december26) · [Official starter repository](https://github.com/interviewstreet/hackerrank-orchestrate-december26/tree/44cc3a7d4938176de59dc28420d9ce95839f380a) · [Provenance](docs/competition/submission-provenance.md)
