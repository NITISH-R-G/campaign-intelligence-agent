"""Offline, deliberately pessimistic input-token estimate for a Responses API request.

Used for the reservation when the free input-token-count endpoint is not used. Over-estimating only
reserves more money; under-estimating could let a call cost more than reserved, so every rule errs high:
  * text: ceil(UTF-8 bytes / 3) (English averages ~4 characters per token), plus 8 tokens per item;
  * images: 32x32-pixel patches over the full image, times a 1.5 multiplier (the docs list 1.2 for the
    models they cover; gpt-6 multipliers are not published), or 2,500 tokens when size is unknown;
  * tool schemas and instructions are counted as JSON text.
"""
from __future__ import annotations

import base64
import io
import json
import math

PATCH = 32
IMAGE_MULTIPLIER = 1.5
UNKNOWN_IMAGE_TOKENS = 2500


def text_tokens(s: str) -> int:
    return math.ceil(len(s.encode("utf-8")) / 3)


def image_tokens(image_url: str | None) -> int:
    if not image_url or not image_url.startswith("data:"):
        return UNKNOWN_IMAGE_TOKENS
    try:
        from PIL import Image
        raw = base64.b64decode(image_url.split(",", 1)[1])
        with Image.open(io.BytesIO(raw)) as im:
            w, h = im.size
    except Exception:
        return UNKNOWN_IMAGE_TOKENS
    return math.ceil(math.ceil(w / PATCH) * math.ceil(h / PATCH) * IMAGE_MULTIPLIER)


def _content_tokens(content) -> int:
    if content is None:
        return 0
    if isinstance(content, str):
        return text_tokens(content)
    total = 0
    for part in content:
        if isinstance(part, dict) and part.get("type") == "input_image":
            total += image_tokens(part.get("image_url"))
        elif isinstance(part, dict) and part.get("type") in ("input_file",):
            raise ValueError("file inputs are not estimated; convert to text or images first")
        else:
            total += text_tokens(json.dumps(part, ensure_ascii=False, default=str)) + 4
    return total


def estimate_request(input_items, instructions: str | None = None, tools: list | None = None, text_format: dict | None = None) -> int:
    total = 16
    if instructions:
        total += text_tokens(instructions)
    if tools:
        total += text_tokens(json.dumps(tools, ensure_ascii=False))
    if text_format:
        total += text_tokens(json.dumps(text_format, ensure_ascii=False))
    if isinstance(input_items, str):
        return total + text_tokens(input_items)
    for item in input_items:
        if not isinstance(item, dict):
            item = item.model_dump(exclude_none=True) if hasattr(item, "model_dump") else json.loads(json.dumps(item, default=str))
        total += 8
        if "content" in item:
            total += _content_tokens(item["content"])
        elif item.get("type") == "function_call_output":
            total += _content_tokens(item.get("output"))
        else:
            total += text_tokens(json.dumps(item, ensure_ascii=False, default=str))
    return total
