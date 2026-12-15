# Frequently asked questions

**How did it place in HackerRank Orchestrate?** World Rank #7, Gold Medal, Top 1%, with an official score of 84.9/100 in December 2026. The internal semantic PASS rate was 83.2% (416/500). [Final results and category scores](competition/achievement.md)

**What does the agent do?** It investigates campaign records and ad media and recommends how to allocate or hold a remaining budget under explicit outcome and safety constraints.

**How does it make decisions?** The model selects tools and proposes a plan. Local code verifies constraints and performs calculations. A reviewer can request revisions. [Architecture](architecture/system-design.md)

**How is it evaluated?** Separate SQL, contract and trajectory checks are combined with a semantic judge and independent source adjudication. [Methodology](evaluation/methodology.md)

**Which models did it use?** The selected scored run used `gpt-6.1-terra` and one `gpt-6.2-sol` escalation. Audio and OCR also use local components. [Configuration](reference/configuration.md)

**What tools are available?** Seventeen investigation and calculation tools plus a plan submission interface. [Tool reference](reference/tools.md)

**How much did the run cost?** The 500-request generation and evaluation totaled an estimated $24.65185685, or $0.0493 per request. [Cost and latency](evaluation/cost-and-latency.md)

**How can I reproduce the benchmark?** Obtain the authorized official input pack and follow the offline or live [reproduction guide](guides/reproducibility.md). Historical outputs depend on the recorded model and cache state.

**Can the design be adapted?** Yes. The separation of evidence, deterministic checks and model decisions is reusable. New domains need their own adapters, authorization policies, data model and evaluation.

**What are the limits?** Creative authority, historical economics, peer compatibility, test logic and evaluator calibration remain areas of risk. [Limitations](engineering/known-limitations.md)

**How can I contribute?** Use a minimal synthetic case and agree on acceptance evidence before evaluating changes. [Contributing](../CONTRIBUTING.md)
