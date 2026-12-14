# Production readiness

The freeze has measured benchmark behavior and supports local replay of solver actions and evaluator outcomes. It is a competition implementation. Deployment would require an authorization state machine, schema adapters for the intended datasets, separated credentials, cache durability, calibration on independently labelled records, cost/latency alerts and human signoff.

Suggested acceptance sequence:

1. Freeze policies, data versions and a held-out adversarial corpus.
2. Measure false authorization, missing evidence and scope-boundary failures.
3. Simulate aborts, retries, worker contention and stale revisions.
4. Review disputed decisions offline with independent labelers.
5. Observe read-only shadow traffic before enabling downstream action.

[Known limitations](known-limitations.md) · [Roadmap](roadmap.md)
