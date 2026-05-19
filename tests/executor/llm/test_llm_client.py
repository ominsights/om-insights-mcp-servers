"""Tests for MCP LLM client factory and local deterministic provider."""

import pytest

from mcp_server.executor.llm.factory import create_llm_client
from mcp_server.executor.llm.local_client import LocalDeterministicLLMClient
from mcp_server.executor.llm.openai_client import OpenAILLMClient
from mcp_server.executor.llm.routing_client import RoutingLLMClient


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
    client = create_llm_client({"llm": {"provider": "local"}, "server": {"environment": "local"}})

    assert isinstance(client, LocalDeterministicLLMClient)


def test_create_llm_client_rejects_local_provider_in_deployed_env() -> None:
    with pytest.raises(ValueError):
        create_llm_client({"llm": {"provider": "local"}, "server": {"environment": "production"}})


def test_create_llm_client_allows_local_provider_with_explicit_test_override() -> None:
    client = create_llm_client({
        "llm": {"provider": "local"},
        "server": {"environment": "production", "allow_local_llm_provider_for_tests": True},
    })

    assert isinstance(client, LocalDeterministicLLMClient)


def test_create_llm_client_passes_timeout_to_provider_clients() -> None:
    client = create_llm_client({
        "llm": {
            "provider": "openai",
            "openai_api_key": "test-key",
            "request_timeout_seconds": 12.5,
        }
    })

    assert isinstance(client, OpenAILLMClient)
    assert client._timeout_seconds == 12.5


@pytest.mark.asyncio
async def test_routing_llm_client_closes_provider_clients() -> None:
    openai_client = LocalDeterministicLLMClient()
    bedrock_client = LocalDeterministicLLMClient()
    router = RoutingLLMClient(openai_client=openai_client, bedrock_client=bedrock_client)

    await router.close()
