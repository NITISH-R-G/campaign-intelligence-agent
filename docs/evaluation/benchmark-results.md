# Engineering benchmark

Selected run **scored-final-20261213**, selected freeze **freeze-20261213T093307Z**. Every quantity below is scoped to the original run or to an explicitly identified control. The raw scored data, outputs, private audit files and traces remain with the maintainer. The aggregate tables describe the observed run and cannot establish a competition score.

![Regression, sample, shape-mutation and scenario-specific reliability results.](../assets/reliability.svg)

## Evidence and execution populations

| Measure | Result | Method and population |
| --- | --- | --- |
| Request population | 500 scored, 37 official samples, 30 campaign briefs | Pack and case manifests |
| Data sources | 8 databases with 11,975 rows, including 221 ad variants | Read-only SQLite inventory |
| Media scale | 88 assets, 84 hashes, 60 images, 28 videos, 15,457 frames, 594 segment windows | Decoded original assets and checked window boundaries |
| Identical-question pairs | 171 | Exact text join on separate request IDs |
| Recorded proposals | 606, with 605 review and 605 selection events | Counts by trace event |
| Function calls | 3,761 linked and schema-valid, including 3,155 investigation calls | Protocol and schema replay |
| Selection | 499 first proposals verified, 401 first raw proposals selected, 402 first verified proposals retained, 98 later verified choices | Verified-proposal ordinal in case_done |
| Citations | 7,540 references checked | Parse references, resolve ID and validate cutoffs |
| Runtime reconstruction | 1,578 solver input contexts, 1,501 image/frame attachments and 27 region attachments | Observable hashes and private source media |
| Plan fields | 583 allocation entries, 495 funded cases and 5 fully unallocated cases | Original CSV and checkpoints |
| Decision support | 1,489 metric cells, 96 completed comparisons and 155 proposed tests | Parsed structured outputs |
| Regression and controls | 103 checkout tests, 102 portable tests, 37 scripted sample cases | Local tests; scripted policy exercises plumbing |
| Issue review | 38 supported, 29 partial, 20 defective among 87 issue-level reviews | All 84 non-PASS verdicts and 3 risk-selected PASS cases |
| Financial replay | 40 signed alternatives, 22 selections reconciled, 18 confirmed cells without historical authority | 20 signed-quote requests plus 2 fixed menus |
| Compliance inventory | 96 checks across the original requirements | 37 verified, 42 partial, 9 defective, 1 unavailable, 7 not applicable |
| Scored OCR | 43 local observations, including 25 regions and 18 language checks | English trained data; no API charges |

## Official competition result

HackerRank awarded **World Rank #7 · Gold Medal · Top 1%** and **84.9/100** across four categories on December 15, 2026. The official total and the project’s internal **83.2% semantic PASS rate (416/500)** measure different outcomes. [Official scoring breakdown](../competition/achievement.md)

## Original verdicts and comparison

![Selected run and v2 deterministic and semantic verdict counts.](../assets/version-comparison.svg)

| Measure | v2 | Final |
|---|---:|---:|
| Same deterministic grader PASS | 493 | 500 |
| Original semantic PASS | 427 | 416 |
| Original semantic FAIL | 45 | 49 |
| Original semantic PARTIAL | 3 | 12 |
| Original semantic UNKNOWN | 25 | 23 |
| Rows with creative recommendations | 210 | 154 |
| Rows with comparisons | 194 | 197 |
| Historical applicability defects in audited population | 10 | 9 |
| API calls | 3,051 | 2,711 |
| Metered USD | 19.63328530 | 24.65185685 |

Each run has 500 cases. Final semantic PASS is **83.2%** of cases. Semantic judge versions differed across releases. A common deterministic rerun checks structural and constraint invariants. Four aggregation errors, two omitted safety audits and one confirmed-null status account for the gap. Two cases changed spend and two changed array order only. Calls fell 11.14%, estimated costs rose 25.56%, and populated creative arrays fell 26.67%.

## Overlapping request-family screens

The audit grouped original verdicts using source flags and objective names. Screens overlap, including cells with multiple simultaneous conditions. No subgroup result is a human-graded accuracy estimate.

| Request family | Cases | PASS | FAIL | PARTIAL | UNKNOWN | First verified retained |
| --- | --- | --- | --- | --- | --- | --- |
| Objective / cost per outcome | 418 | 352 | 33 | 12 | 21 | 345 |
| Objective / max confirmed outcomes | 30 | 26 | 3 | 0 | 1 | 14 |
| Objective / net value | 52 | 38 | 13 | 0 | 1 | 43 |
| audio screen | 1 | 1 | 0 | 0 | 0 | 1 |
| booking block screen | 50 | 33 | 3 | 0 | 14 | 18 |
| carousel multiline media path | 18 | 14 | 4 | 0 | 0 | 16 |
| cohort overlap screen | 44 | 27 | 3 | 0 | 14 | 20 |
| completed test records | 96 | 67 | 15 | 0 | 14 | 59 |
| crop screen | 6 | 5 | 0 | 0 | 1 | 3 |
| eligible null scope cap | 73 | 65 | 3 | 4 | 1 | 62 |
| forecast screen | 73 | 60 | 12 | 0 | 1 | 51 |
| future report | 133 | 90 | 21 | 5 | 17 | 86 |
| ineligible scope | 332 | 258 | 42 | 10 | 22 | 265 |
| language screen | 8 | 8 | 0 | 0 | 0 | 3 |
| minimum rate operator | 10 | 8 | 0 | 0 | 2 | 9 |
| multi delivery arm | 14 | 13 | 0 | 0 | 1 | 10 |
| multiline copy | 98 | 72 | 15 | 4 | 7 | 74 |
| multiple constraint screen | 5 | 2 | 0 | 1 | 2 | 3 |
| multiple deliveries same ad scope | 10 | 9 | 0 | 0 | 1 | 7 |
| multiple secondary metrics | 10 | 8 | 0 | 0 | 2 | 9 |
| no asset text only | 32 | 27 | 2 | 3 | 0 | 22 |
| non cost objective | 82 | 64 | 16 | 0 | 2 | 57 |
| non english or unknown audience language | 6 | 6 | 0 | 0 | 0 | 2 |
| non null remaining capacity | 17 | 17 | 0 | 0 | 0 | 16 |
| null copy or cta | 48 | 37 | 8 | 2 | 1 | 41 |
| outcome definition prose | 210 | 173 | 15 | 6 | 16 | 173 |
| paired exact question | 342 | 301 | 20 | 5 | 16 | 281 |
| partial window screen | 22 | 21 | 0 | 1 | 0 | 18 |
| peer screen | 57 | 46 | 7 | 2 | 2 | 55 |
| placement note screen | 230 | 185 | 16 | 9 | 20 | 166 |
| qualifying outcome null | 61 | 57 | 0 | 4 | 0 | 56 |
| qualifying outcome revision | 84 | 64 | 5 | 1 | 14 | 55 |
| qualifying outcome zero | 10 | 9 | 0 | 1 | 0 | 10 |
| same asset different variants | 151 | 104 | 28 | 2 | 17 | 103 |
| scope zero cap | 20 | 20 | 0 | 0 | 0 | 18 |
| secondary null | 12 | 4 | 8 | 0 | 0 | 10 |
| secondary revision | 5 | 5 | 0 | 0 | 0 | 5 |
| secondary zero numerator | 14 | 9 | 1 | 1 | 3 | 13 |
| test ineligible historical delivery | 4 | 4 | 0 | 0 | 0 | 3 |
| test logistics screen | 31 | 28 | 2 | 1 | 0 | 14 |
| uncertainty screen | 2 | 2 | 0 | 0 | 0 | 0 |
| video asset | 236 | 191 | 24 | 5 | 16 | 193 |
| video segments | 26 | 11 | 3 | 1 | 11 | 13 |
| video window screen | 23 | 8 | 3 | 1 | 11 | 11 |
| visible future effective limit | 68 | 63 | 3 | 1 | 1 | 61 |
| visible limit revisions | 142 | 115 | 9 | 3 | 15 | 88 |

[Costs and timings](cost-and-latency.md) · [Earlier model benchmark](model-comparison.md) · [Repeat trials](methodology.md) · [Evaluation limits](evaluator-limitations.md)
