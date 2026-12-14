# Contributing

1. Discuss evidence-sensitive changes in an issue. Describe the case family, expected invariant and how to verify it.
2. Follow the [offline quickstart](docs/guides/quickstart.md). Use synthetic data or authorized inputs stored outside version control. Never attach credentials, raw provider traces, ads or private interviews.
3. Keep changes small and preserve old benchmark outputs. Run the [portable regression workflow](docs/guides/reproducibility.md). For a new evaluation, report its run ID, model configuration, denominator, observed timings, costs and known limitations.
4. Open a PR with a test or an independent reproduction note. Explain how the change affects evidence provenance and fallback behavior.

The first public tag preserves the scored implementation. Future changes should be evaluated in a new run and recorded in the changelog. [Good first issues](docs/engineering/roadmap.md) · [Code of conduct](CODE_OF_CONDUCT.md)
