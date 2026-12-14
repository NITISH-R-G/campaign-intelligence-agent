# Terra and Sol model comparison

The diagnostic used the same 12 cases, a shared factual vision cache and Terra judging. Costs exclude judge and asset-observation calls. Latency is mean generation time with four workers. Exact allocation saturated on this selected set.

| Measure | Terra v1 | Sol v1 | Terra v2 | Sol v2 |
|---|---:|---:|---:|---:|
| Exact allocation / 12 | 12 | 12 | 12 | 12 |
| Internal evaluator PASS | 12 | 10 | 11 | 11 |
| Generation cost | $0.225 | $0.410 | $0.191 | $0.355 |
| Mean latency, seconds | 32.1 | 22.8 | 21.0 | 20.1 |
| Tool calls | 102 | 65 | 61 | 54 |
| Repair turns | 6 | 6 | 2 | 3 |

Source audit traced two early Sol failures to judge coverage. Lower Terra cost motivated `gpt-6.1-terra` as primary and `gpt-6.2-sol` for exceptional escalation. The small diagnostic leaves general model equivalence unresolved. [Scored configuration](../reference/configuration.md)
