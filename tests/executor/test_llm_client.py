"""Tests for MCP LLM client factory and local deterministic provider."""

import pytest

from mcp_server.executor.llm_client import LocalDeterministicLLMClient, create_llm_client


@pytest.mark.asyncio
async def test_local_deterministic_llm_client_returns_response() -> None:
    client = LocalDeterministicLLMClient()

    text, tokens = await client.invoke(
        "Draft a notice using the supplied details.",
        system_prompt="You draft professional text.",
        model="local-deterministic",
        max_tokens=100,
        temperature=0.0,
    )

    assert "Draft:" in text
    assert tokens > 0


def test_create_llm_client_supports_local_provider() -> None:
    client = create_llm_client({"llm": {"provider": "local"}})

    assert isinstance(client, LocalDeterministicLLMClient)
