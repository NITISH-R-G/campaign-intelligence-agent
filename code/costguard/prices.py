"""Price table and conservative cost arithmetic.

Prices are USD per 1M tokens for the Standard tier, read from developers.openai.com/api/docs/pricing
(retrieved 2026-12-12; see config/prices.toml). Rules used for *reservation* (upper bound):
  * every input token at max(input, cache_write) -- a cache write can cost more than plain input on
    GPT-5.6+ models, and a cache read discount is never assumed;
  * every allowed output token (visible + reasoning) at the output price;
  * an optional regional surcharge multiplier (data residency) applies to everything;
  * requests at or above the long-context threshold are refused, never priced.
Rules used for *settlement* (actual): input split into plain / cached / cache-write tokens as reported in
`usage.input_tokens_details`, each at its own price; output (including reasoning) at the output price.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ModelPrice:
    input: float
    cached_input: float
    cache_write: float
    output: float
    audio_input: float = 0.0
    audio_output: float = 0.0


@dataclass(frozen=True)
class PriceTable:
    models: dict[str, ModelPrice]
    source: str
    retrieved: str
    long_context_threshold: int
    surcharge: float = 1.0

    @classmethod
    def load(cls, path: Path) -> "PriceTable":
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        models = {name: ModelPrice(**vals) for name, vals in data["models"].items()}
        return cls(models=models, source=data["source"], retrieved=data["retrieved"],
                   long_context_threshold=int(data["long_context_threshold"]), surcharge=float(data.get("surcharge", 1.0)))

    def price(self, model: str) -> ModelPrice:
        if model not in self.models:
            raise KeyError(f"no price for model {model!r}; refusing to call an unpriced model")
        return self.models[model]

    def upper_bound(self, model: str, input_tokens: int, max_output_tokens: int) -> float:
        """Most a request can cost, given an input-token upper bound and the output cap."""
        if input_tokens >= self.long_context_threshold:
            raise ValueError(f"{input_tokens} input tokens reaches the long-context threshold; refused")
        p = self.price(model)
        worst_in = max(p.input, p.cache_write, p.cached_input, p.audio_input)
        return self.surcharge * (input_tokens * worst_in + max_output_tokens * max(p.output, p.audio_output)) / 1e6

    def actual(self, model: str, input_tokens: int, cached_tokens: int, cache_write_tokens: int, output_tokens: int,
               *, audio_input_tokens: int = 0, audio_output_tokens: int = 0) -> float:
        """Cost of a settled request from its reported usage. cached and cache-write tokens are subsets of input."""
        p = self.price(model)
        cached = max(0, cached_tokens or 0)
        written = max(0, cache_write_tokens or 0)
        audio_input = min(max(0, audio_input_tokens), input_tokens)
        audio_output = min(max(0, audio_output_tokens), output_tokens)
        plain = max(0, input_tokens - cached - written - audio_input)
        input_cost = plain * p.input + cached * p.cached_input + written * p.cache_write + audio_input * (p.audio_input or p.input)
        output_cost = (output_tokens - audio_output) * p.output + audio_output * (p.audio_output or p.output)
        cost = input_cost + output_cost
        if input_tokens >= self.long_context_threshold:   # should never happen (refused at reservation); price it anyway
            cost = 2 * input_cost + 1.5 * output_cost
        return self.surcharge * cost / 1e6
