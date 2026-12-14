# Counterfactual testing

The audit reconciled 171 identical-question pairs against distinct request IDs and source records. All had different selected ad/scope/amount tuples. A different scope alone changes the tuple.

| Pair | Decision-changing variable |
|---|---|
| 388 / 455 | Same image and CTA, different body copy language and placement |
| 640 / 641 | Language-only change versus language and CTA |
| 638 / 639 | Permitted versus prohibited crop, with multi-delivery treatment |
| 642 / 643 | Worst-case secondary rate crosses the cutoff |
| 249 / 394 | Different delivered intervals from a shared video master |
| 293 / 442 | Portfolio versus per-market limits with exclusive options |

The checked code tests actual pixel comparisons, intervals, cohorts and discrete bookings. [Tool capability tests](../../code/tests/test_tool_first_capabilities.py) · [Official capability controls](../../code/tests/test_official_capabilities.py)
