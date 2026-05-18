"""Tests for MCP LLM client factory and local deterministic provider."""

import pytest

from mcp_server.executor.llm.factory import create_llm_client
from mcp_server.executor.llm.local_client import LocalDeterministicLLMClient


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


def test_create_llm_client_supports_local_provider(monkeypatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "local")
    monkeypatch.delenv("ALLOW_LOCAL_LLM_PROVIDER_FOR_TESTS", raising=False)

    client = create_llm_client({"llm": {"provider": "local"}})

    assert isinstance(client, LocalDeterministicLLMClient)


def test_create_llm_client_rejects_local_provider_in_deployed_env(monkeypatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("ALLOW_LOCAL_LLM_PROVIDER_FOR_TESTS", raising=False)

    with pytest.raises(ValueError):
        create_llm_client({"llm": {"provider": "local"}})


def test_create_llm_client_allows_local_provider_with_explicit_test_override(monkeypatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("ALLOW_LOCAL_LLM_PROVIDER_FOR_TESTS", "true")

    client = create_llm_client({"llm": {"provider": "local"}})

    assert isinstance(client, LocalDeterministicLLMClient)
