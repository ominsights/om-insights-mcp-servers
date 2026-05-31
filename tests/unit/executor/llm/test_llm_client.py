"""Tests for MCP LLM client factory and local deterministic provider."""

import pytest

from mcp_server.exceptions import LLMInvocationError
from mcp_server.executor.llm.factory import create_llm_client
from mcp_server.executor.llm.local_client import LocalDeterministicLLMClient
from mcp_server.executor.llm.openai_client import OpenAILLMClient
from mcp_server.executor.llm.routing_client import RoutingLLMClient


class RecordingLLMClient:
	def __init__(self, name):
		self.name = name
		self.calls = []
		self.closed = False

	async def invoke(self, prompt, *, system_prompt=None, model, max_tokens, temperature, response_format=None):
		self.calls.append({
			"prompt": prompt,
			"system_prompt": system_prompt,
			"model": model,
			"max_tokens": max_tokens,
			"temperature": temperature,
			"response_format": response_format,
		})
		return f"{self.name}:{model}", 3

	async def close(self):
		self.closed = True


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


@pytest.mark.asyncio
async def test_routing_llm_client_routes_by_model_family_and_preserves_invocation_args() -> None:
	openai_client = RecordingLLMClient("openai")
	bedrock_client = RecordingLLMClient("bedrock")
	router = RoutingLLMClient(openai_client=openai_client, bedrock_client=bedrock_client)

	openai_text, openai_tokens = await router.invoke(
		"Return JSON",
		system_prompt="System",
		model="gpt-4.1-mini",
		max_tokens=256,
		temperature=0.2,
		response_format="json_object",
	)
	bedrock_text, bedrock_tokens = await router.invoke(
		"Draft summary",
		system_prompt=None,
		model="anthropic.claude-3-haiku-20240307-v1:0",
		max_tokens=128,
		temperature=0.0,
	)

	assert (openai_text, openai_tokens) == ("openai:gpt-4.1-mini", 3)
	assert (bedrock_text, bedrock_tokens) == ("bedrock:anthropic.claude-3-haiku-20240307-v1:0", 3)
	assert openai_client.calls == [
		{
			"prompt": "Return JSON",
			"system_prompt": "System",
			"model": "gpt-4.1-mini",
			"max_tokens": 256,
			"temperature": 0.2,
			"response_format": "json_object",
		}
	]
	assert bedrock_client.calls[0]["model"] == "anthropic.claude-3-haiku-20240307-v1:0"


@pytest.mark.asyncio
async def test_routing_llm_client_uses_valid_default_provider_for_unknown_model() -> None:
	bedrock_client = RecordingLLMClient("bedrock")
	router = RoutingLLMClient(bedrock_client=bedrock_client, default_provider="bedrock")

	text, tokens = await router.invoke(
		"Unknown model family should use configured default.",
		model="internal-research-model",
		max_tokens=64,
		temperature=0.1,
	)

	assert (text, tokens) == ("bedrock:internal-research-model", 3)
	assert bedrock_client.calls[0]["model"] == "internal-research-model"


@pytest.mark.asyncio
async def test_routing_llm_client_invalid_default_falls_back_to_openai_and_fails_typed_when_missing() -> None:
	router = RoutingLLMClient(default_provider="invalid-provider")

	with pytest.raises(LLMInvocationError) as exc_info:
		await router.invoke(
			"Use default provider",
			model="unclassified-model",
			max_tokens=64,
			temperature=0.1,
		)

	assert exc_info.value.error_code == "MISSING_OPENAI_CLIENT"
	assert exc_info.value.model == "unclassified-model"


@pytest.mark.asyncio
async def test_routing_llm_client_raises_typed_error_when_bedrock_model_has_no_bedrock_client() -> None:
	router = RoutingLLMClient(openai_client=RecordingLLMClient("openai"))

	with pytest.raises(LLMInvocationError) as exc_info:
		await router.invoke(
			"Use Bedrock",
			model="anthropic.claude-3-sonnet",
			max_tokens=64,
			temperature=0.1,
		)

	assert exc_info.value.error_code == "MISSING_BEDROCK_CLIENT"
	assert exc_info.value.model == "anthropic.claude-3-sonnet"
