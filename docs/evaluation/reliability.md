# Reliability and trace completeness

![Reconstructed outputs, terminal evaluator verdicts and explicit response coverage.](../assets/trace-completeness.svg)

| Population | Verified |
|---|---:|
| Generated rows | 500/500 |
| Generation exchanges accounted for | 2,183/2,183 |
| Explicit final-run response records | 2,705/2,711 |
| Terminal evaluator verdicts | 500/500 |
| Incomplete evaluator attempts | 28/528 |
| Incomplete attempts without retained bodies | 6/528 |
| Earlier historical calls with unmatched response records | 731/4,582 |

All final judge gaps have ledger identities and completed retries. Historic response omissions describe a separate population. Provider-private reasoning is unavailable.

The original checkout passed 103 tests. The extracted package passed 102 portable tests plus 37 scripted generation and evaluation workflows. Provider quotas, cold model downloads and deployment concurrency have separate failure modes. [Observability](../engineering/observability.md)
