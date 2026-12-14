# Cost, tokens and latency

![Generation and evaluator metered costs.](../assets/cost.svg)
![Scored input, cached input and output token counts.](../assets/tokens.svg)
![Per-case generation p50, p95 and maximum.](../assets/latency.svg)

The scored ledger contains 2,711 settled calls and 28,376,018 input-plus-output tokens. 13,731,387 input tokens were cached (51.09%). Cache reads and writes are recorded separately by the provider. Estimated costs depend on the recorded pricing schedule and usage. Local media processing is outside the API-call totals.

| Metering window | Calls | Input | Cached input | Cache writes | Output | Reasoning | Estimated USD | Call p95 seconds |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| gpt-6.1-terra | 2,710 | 26,852,825 | 13,731,387 | 13,113,314 | 1,498,033 | 333,351 | 24.57650085 | 22.09 |
| gpt-6.2-sol | 1 | 23,499 | 0 | 23,496 | 1,661 | 25 | 0.07535600 | 19.82 |
| Generation | 2,183 | 21,506,036 | 13,396,426 | 8,103,061 | 1,071,500 | 119,167 | 16.20037455 | 22.24 |
| Evaluation | 528 | 5,370,288 | 334,961 | 5,033,749 | 428,194 | 214,209 | 8.45148230 | 21.92 |
| All | 2,711 | 26,876,324 | 13,731,387 | 13,136,810 | 1,499,694 | 333,376 | 24.65185685 | 22.09 |
| agent | 1,470 | 15,060,776 | 11,753,537 | 3,302,829 | 873,934 | 103,639 | 9.09029310 | 22.26 |
| critic | 605 | 4,785,864 | 202,928 | 4,581,121 | 23,523 | 10,888 | 5.85597765 | 3.82 |
| escalation | 1 | 23,499 | 0 | 23,496 | 1,661 | 25 | 0.07535600 | 19.82 |
| evaluator | 528 | 5,370,288 | 334,961 | 5,033,749 | 428,194 | 214,209 | 8.45148230 | 21.92 |
| repair | 107 | 1,635,897 | 1,439,961 | 195,615 | 172,382 | 4,615 | 1.17874780 | 29.00 |

The model and role groupings overlap. Generation averages 4.366 API calls and $0.03240075 per request. Evaluation averages 1.056 calls and $0.01690296. Combined average is $0.04930371 per request. Evaluation represents 34.28% of cost. The complete historical ledger estimated $56.76534855 across recorded work, including this selected run.

| Population | p50 | p90 | p95 | p99 | Maximum |
| --- | --- | --- | --- | --- | --- |
| Generation case seconds | 24.75 | 52.13 | 64.35 | 101.313 | 113.9 |
| Combined case USD | 0.0433143 | 0.07720281 | 0.088810942 | 0.12488455 | 0.2101255 |
| API reservation-to-settlement seconds | 4.681 | 17.769 | 22.086 | 28.763 | 35.465 |

Percentiles interpolate between observed positions. The historical report used an exclusive quantile and gave 65.25 seconds at generation p95 from the same observations. API elapsed time includes client and ledger overhead. Scored ledger activity spanned 2552.62 seconds (about 42.54 minutes). Across that shared window, 500 cases give about 11.75 cases per minute. Generation used eight workers and evaluation ten. Per-function isolated latency is unavailable. Trace timestamps capture event order and may include other work or a batch of function calls.

There were 791 asset mentions with cached observations and 76 unique provider observation IDs in creative-tool results. No paid asset-role call occurred in the selected run. Fresh runs can spend more when the asset cache is cold. [Observability](../engineering/observability.md)
