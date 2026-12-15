"""Provider neutral LLM interface. Swap vendors by implementing ``LLMClient``."""

from __future__ import annotations

from typing import Any, Protocol


class LLMClient(Protocol):
    model: str

    def structured(
        self,
        *,
        system: str,
        user: str,
        tool_name: str,
        tool_description: str,
        schema: dict[str, Any],
    ) -> dict[str, Any]:
        """Return a JSON object conforming to ``schema``."""
        ...

    def text(self, *, system: str, user: str, max_tokens: int | None = None) -> str:
        """Return free text (used by the RAG answerer)."""
        ...
