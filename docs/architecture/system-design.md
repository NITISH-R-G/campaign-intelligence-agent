# System design

![System design. The text below describes the same evidence.](../assets/architecture.svg)

The unit of work is a request with its own budget, objective, scopes and as-of date. `code/main.py` opens the dataset and ledger, builds one case packet, starts the workers and writes a CSV only under the configured completion policy. `campaign/data.py` handles the source relationships. `campaign/agent.py` runs the Responses API protocol. The model chooses queries, evidence, rankings and candidate plan content. Local code calculates metrics and feasible amounts, verifies citations and assembles fields.

The generation pipeline is request → case packet → model and tools → candidate → verification → reviewer and possible repair → selected checkpoint. Evaluation reads the answer and trace with independent SQL checks and a separate semantic call. Administration is represented by ledger reservations and observable traces. [Agent lifecycle](agent-lifecycle.md) · [Evaluator](evaluation-architecture.md) · [Signatures](../reference/functions.md)
