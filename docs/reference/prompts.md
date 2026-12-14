# Prompts and decision boundaries

| Stage | Exact source | Purpose |
|---|---|---|
| Agent | [agent.md](../../code/campaign/prompts/agent.md) | Objective, evidence and tool-use instructions |
| Critic | [review.py](../../code/campaign/review.py) | Evidence digest and structured review |
| Repair and candidate choice | [agent.py](../../code/campaign/agent.py) | Follow-up feedback in the same protocol and candidate ordering |
| Visual observer | [media.py](../../code/campaign/media.py) | Factual observation prompt and schema |
| Semantic evaluator | [semantic.py](../../code/evaluation/semantic.py) | Independent criteria and bounded digest |

Prompts retain their scored bytes. [Source functions](functions.md) · [Tool contracts](tools.md)
