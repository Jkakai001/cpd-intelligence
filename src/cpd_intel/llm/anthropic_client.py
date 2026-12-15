"""Anthropic implementation of ``LLMClient``.

Structured output uses the API's JSON schema output format (``output_config.format``), so the
reply is guaranteed to parse against our schema. Forced tool use is not an option: current
models reject ``tool_choice`` of type "tool" or "any".
Transient errors (429, 5xx, timeouts) are retried by the SDK with backoff.
Sampling parameters are not sent: current models fix them server side, and determinism
comes from the response cache instead.
"""

from __future__ import annotations

import json
from typing import Any

import anthropic
from anthropic.types import TextBlock

from cpd_intel.exceptions import LLMError


class AnthropicClient:
    def __init__(
        self,
        api_key: str,
        model: str,
        max_tokens: int = 1024,
        max_retries: int = 4,
        timeout: float = 120.0,
    ) -> None:
        self._client = anthropic.Anthropic(
            api_key=api_key, max_retries=max_retries, timeout=timeout
        )
        self.model = model
        self.max_tokens = max_tokens

    def structured(
        self,
        *,
        system: str,
        user: str,
        tool_name: str,
        tool_description: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        # tool_name and tool_description are kept for the LLMClient interface; the schema alone
        # constrains the output.
        try:
            msg = self._client.messages.create(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                output_config={
                    "effort": "low",
                    "format": {"type": "json_schema", "schema": schema},
                },
                messages=[{"role": "user", "content": user}],
            )
        except anthropic.APIError as exc:
            raise LLMError(f"Anthropic API error: {exc}") from exc
        if msg.stop_reason in ("max_tokens", "refusal"):
            raise LLMError(f"Model stopped early ({msg.stop_reason})")
        text = "".join(b.text for b in msg.content if isinstance(b, TextBlock))
        try:
            out = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LLMError("Model did not return valid JSON") from exc
        if not isinstance(out, dict):
            raise LLMError("Model did not return a JSON object")
        return out

    def text(self, *, system: str, user: str, max_tokens: int | None = None) -> str:
        try:
            msg = self._client.messages.create(
                model=self.model,
                max_tokens=max_tokens or self.max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
            )
        except anthropic.APIError as exc:
            raise LLMError(f"Anthropic API error: {exc}") from exc
        text = "".join(b.text for b in msg.content if isinstance(b, TextBlock)).strip()
        if msg.stop_reason == "max_tokens":
            text += "\n\n[Answer cut off at the length limit.]"
        return text
