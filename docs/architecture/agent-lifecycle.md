# Agent execution lifecycle

![Agent execution lifecycle. The text below describes the same evidence.](../assets/lifecycle.svg)

1. `main.main` reads requests, chooses the budget and starts the ledger. An empty credential or a locked envelope stops live execution.
2. `campaign.tools.case_packet` assembles visible data. `agent.run_case` supplies the developer prompt and tool registry and receives function calls and model responses.
3. `Toolbox.dispatch` validates the operation and returns JSON plus optional content items. The runtime records arguments, response links and attachment digests. `submit_plan` is a proposal channel.
4. `plan.assemble` and `plan.verify` build and check contract fields. A rejected proposal returns specific feedback. Verified proposals enter the review and selection loop.
5. `main.py` writes successful per-case checkpoints. Reuse the same run ID and parameters to resume. Strict completion blocks CSV publication when required cases remain unresolved.

All 500 cases used automated investigation. One first submission was rejected for an invalid arm reference. See [observability](../engineering/observability.md) for reconstruction coverage.
