# Evaluation methodology

1. Independently grade CSV contract, citations, dates, arithmetic, eligibility and constraints.
2. Evaluate tools and evidence from the recorded trajectory.
3. Judge creative, causal and narrative claims using a bounded digest and sampled media.
4. Preserve original verdicts. Audit disagreements against source records.

![Internal verdict counts across 500 cases.](../assets/verdicts.svg)

| Targeted development metric | Trial A | Trial B |
|---|---:|---:|
| Required tools | 22/24 | 23/24 |
| Clean arguments | 23/24 | 24/24 |
| Evidence sufficient | 22/24 | 23/24 |
| Interpretation and final decision | 24/24 | 24/24 |
| Strict combined pass | 21/24 | 23/24 |
| Separate all-field audit | 21/24 | 22/24 |

Strict pass@1 was 21/24, pass@2 23/24, and success twice 21/24. Both trials together recorded 246 calls, 2,944,267 input tokens, 145,592 output tokens and $2.228379. First post-fix all-field completion was 23/24. The best verified result selected across attempts was 24/24. These populations are selected development cases.

Independent review checked an issue in every non-PASS result and three selected PASS results. This supports failure analysis. It does not provide a random estimate of final accuracy. [Benchmark](benchmark-results.md)
