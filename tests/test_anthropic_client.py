"""Request shape and response parsing of the Anthropic client, without network calls."""

from types import SimpleNamespace

import pytest
from anthropic.types import TextBlock

from cpd_intel.exceptions import LLMError
from cpd_intel.llm.anthropic_client import AnthropicClient


class FakeMessages:
    def __init__(self, content, stop_reason="end_turn"):
        self.content = content
        self.stop_reason = stop_reason
        self.kwargs: dict = {}

    def create(self, **kwargs):
        self.kwargs = kwargs
        return SimpleNamespace(content=self.content, stop_reason=self.stop_reason)


def client_with(content, stop_reason="end_turn") -> tuple[AnthropicClient, FakeMessages]:
    client = AnthropicClient(api_key="sk-test", model="claude-sonnet-5-5", max_tokens=256)
    fake = FakeMessages(content, stop_reason)
    client._client = SimpleNamespace(messages=fake)  # type: ignore[assignment]
    return client, fake


def test_structured_requests_json_schema_and_parses_text():
    client, fake = client_with([TextBlock(text='{"level": "ACTIVITY"}', type="text")])
    out = client.structured(
        system="s", user="u", tool_name="record", tool_description="d", schema={"type": "object"}
    )
    assert out == {"level": "ACTIVITY"}
    assert fake.kwargs["output_config"]["format"] == {
        "type": "json_schema",
        "schema": {"type": "object"},
    }
    assert "tool_choice" not in fake.kwargs
    assert "temperature" not in fake.kwargs


def test_structured_with_invalid_json_raises():
    client, _ = client_with([TextBlock(text="not json", type="text")])
    with pytest.raises(LLMError):
        client.structured(system="s", user="u", tool_name="record", tool_description="d", schema={})


def test_structured_truncated_reply_raises():
    client, _ = client_with([TextBlock(text='{"level": "AC', type="text")], "max_tokens")
    with pytest.raises(LLMError):
        client.structured(system="s", user="u", tool_name="record", tool_description="d", schema={})


def test_text_joins_text_blocks():
    client, _ = client_with(
        [TextBlock(text="Answer ", type="text"), TextBlock(text="[cite]", type="text")]
    )
    assert client.text(system="s", user="u") == "Answer [cite]"
