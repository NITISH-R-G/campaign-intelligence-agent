# Structured output

| Column | Semantics |
|---|---|
| `case_id` | One row per request |
| `allocations_json` | Funded ad/scope cells and amounts |
| `unallocated_budget_usd` | Request budget less funded spend |
| `decision_metrics_json` | Primary and secondary metrics, statuses, counts and projections |
| `creative_recommendations_json` | Evidence-bearing creative guidance |
| `comparisons_json` | Reconstructed arms or proposed tests with decision rules |
| `evidence_refs_json` | Source IDs and supporting detail |
| `rationale` | Explanation and what could change the decision |

The writer uses UTF-8, LF and compact JSON. Pending stays null. Confirmed zero is numeric. [Plan verification](../../code/campaign/plan.py) · [Independent grader](../../code/evaluation/graders.py) · [Official field guide](https://github.com/interviewstreet/hackerrank-orchestrate-december26/blob/main/dataset/output_json.md)
