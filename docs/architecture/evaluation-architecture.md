# Independent evaluator architecture

![Independent evaluator architecture. The text below describes the same evidence.](../assets/evaluator.svg)

`evaluation/main.py` orchestrates separate SQL replay, contract checking, trajectory checking and optional semantic evaluation. `graders.Evidence` reads independently of the campaign tool layer. `tool_first_checks.py` and `capability_checks.py` inspect what was gathered and checked. `semantic.py` constructs a bounded digest and may add original media witnesses. The model judges evidence-dependent narrative quality that static checks cannot fully establish.

| Layer | Evidence | Example failure |
|---|---|---|
| Deterministic | CSV, scoping, arithmetic, authority | Excess spend or a fabricated reference |
| Trajectory | Tool use, arguments, links and decisions | Claim with missing observed evidence |
| Semantic | Digests, candidate row and selected witnesses | Unsupported attribution or creative interpretation |

An incomplete judge response can retry with more output capacity. The full run produced 500 terminal verdicts. [Methodology](../evaluation/methodology.md) · [Evaluator limitations](../evaluation/evaluator-limitations.md)
