"""The only way the solution calls a model: reserve -> send -> settle, under a concurrency gate.

GuardedResponses wraps an OpenAI client. It refuses to run unless the client has SDK retries disabled
(hidden retries would be unreserved spend), always sends `service_tier="default"`, `store=False` and an
explicit `max_output_tokens`, and records every attempt, including failures and evaluator calls.
"""
from __future__ import annotations

import threading
from typing import Any, Callable

from .estimate import estimate_request
from .ledger import BudgetError, Ledger

# HTTP statuses the API returns without processing the request (not billed). Everything else,
# including timeouts, connection drops and 5xx, is treated as possibly billed.
UNBILLED_STATUS = {400, 401, 403, 404, 413, 422, 429}
FORBIDDEN_KWARGS = {"service_tier", "store", "stream", "background", "max_output_tokens", "model", "input"}


def _usage_dict(usage: Any) -> dict:
    if usage is None:
        return {}
    get = (lambda o, k: o.get(k)) if isinstance(usage, dict) else getattr
    itd = get(usage, "input_tokens_details") or {}
    otd = get(usage, "output_tokens_details") or {}
    g2 = (lambda o, k: o.get(k)) if isinstance(itd, dict) else getattr
    g3 = (lambda o, k: o.get(k)) if isinstance(otd, dict) else getattr
    return {"input_tokens": get(usage, "input_tokens") or 0, "output_tokens": get(usage, "output_tokens") or 0,
            "cached_tokens": g2(itd, "cached_tokens") or 0, "cache_write_tokens": g2(itd, "cache_write_tokens") or 0,
            "reasoning_tokens": g3(otd, "reasoning_tokens") or 0}


class GuardedResponses:
    def __init__(self, client, ledger: Ledger, run_id: str, max_concurrency: int = 4,
                 count_fn: Callable[..., int] | None = None):
        if getattr(client, "max_retries", None) != 0:
            raise BudgetError("construct the OpenAI client with max_retries=0; retries must go through the ledger")
        self.client = client
        self.ledger = ledger
        self.run_id = run_id
        self.gate = threading.BoundedSemaphore(max_concurrency)
        self.count_fn = count_fn
        self.last_ratelimit: dict = {}

    def create(self, *, case_id: str | None, role: str, step: str, model: str, input, max_output_tokens: int,
               instructions: str | None = None, tools: list | None = None, keep_back_usd: float = 0.0, **kwargs):
        bad = FORBIDDEN_KWARGS & set(kwargs)
        if bad:
            raise BudgetError(f"these parameters are fixed by the guard: {sorted(bad)}")
        if self.count_fn is not None:
            est = int(self.count_fn(model=model, input=input, instructions=instructions, tools=tools))
        else:
            est = estimate_request(input, instructions, tools, (kwargs.get("text") or {}).get("format"))
        res = self.ledger.reserve(self.run_id, case_id, role, step, model, est, max_output_tokens, keep_back_usd)
        params = dict(model=model, input=input, max_output_tokens=max_output_tokens, service_tier="default", store=False, **kwargs)
        if instructions is not None:
            params["instructions"] = instructions
        if tools:
            params["tools"] = tools
        with self.gate:
            try:
                raw = self.client.responses.with_raw_response.create(**params)
                resp = raw.parse()
                headers = getattr(raw, "headers", {}) or {}
            except Exception as e:  # noqa: BLE001 - every failure is recorded, then re-raised
                status = getattr(e, "status_code", None)
                self.ledger.fail(res, possibly_billed=status not in UNBILLED_STATUS, error=f"{type(e).__name__}: {e}")
                raise
        rl = {k: headers.get(k) for k in ("x-ratelimit-remaining-requests", "x-ratelimit-remaining-tokens",
                                          "x-ratelimit-limit-requests", "x-ratelimit-limit-tokens") if headers.get(k) is not None}
        self.last_ratelimit = rl
        self.ledger.settle(res, _usage_dict(getattr(resp, "usage", None)), getattr(resp, "model", None),
                           getattr(resp, "service_tier", None), getattr(resp, "id", None), getattr(resp, "status", None), rl)
        return resp
