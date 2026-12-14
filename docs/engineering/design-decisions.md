# Design decisions

| Decision | Reason and cost |
|---|---|
| Delegate investigation to a model | Flexible evidence gathering for varied questions. Tool calls still need grounded inputs and interpretation. |
| Keep allocation arithmetic local | Easier review, stable rounding and explicit limits. Models still choose goals, priorities and what constraints to supply. |
| Use read-only SQLite data paths | Case-scoped joins and repeatable cutoff queries. The adapters are benchmark-specific. |
| Separate verification from evaluator | Independent checks reduce leaked assumptions. Shared data and model family leave correlated blind spots. |
| Reserve cost before a call | Bound exposure within the configured envelope. Final usage still depends on provider accounting and cache. |
| Store factual asset observations separately | Saves repeat model observations. Cache validation and concurrent writes need production hardening. |
| Freeze outputs before public release | The submitted CSV, verdicts and producing executable bytes remain linked. Follow-up experiments use separate checkpoints and artifacts. |

[Model choice evidence](../evaluation/model-comparison.md) · [Source and rights inventory](../competition/submission-provenance.md)
