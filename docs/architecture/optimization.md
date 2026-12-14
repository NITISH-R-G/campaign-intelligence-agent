# Budget allocation and booking optimization

![Budget allocation and booking optimization. The text below describes the same evidence.](../assets/optimization.svg)

`compute.allocate` applies the requested cell ordering against eligible scopes, dated ad limits, increments, cell caps and applicable shared caps. Choice of order is an agent judgment. `booking.projection` maps a full option to projected qualifying counts and contribution, with rounding and supplied assumptions. `booking.optimize` enumerates subsets of up to 16 provided options. Its search grows exponentially with option count, and each tested subset checks group exclusivity, cost caps and scoped secondary rules. A missing option can change the winner.

Portfolio rates aggregate numerator and denominator across the relevant scopes. Per-market constraints are applied to each applicable funded group. The forecast and unresolved-secondary tools serve different purposes. One extrapolates a historical rate under assumptions, while the other bounds all possible outcomes of a fixed unresolved cohort. Compare [293 / 442 and 642 / 643](../evaluation/counterfactual-testing.md).
