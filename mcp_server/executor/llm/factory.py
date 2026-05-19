"""Factory for MCP LLM clients."""

from mcp_server.executor.llm.protocols import LLMClientProtocol
from shared_layer.utils import is_local_environment

from .bedrock_client import BedrockLLMClient
from .constants import logger
from .local_client import LocalDeterministicLLMClient
from .openai_client import OpenAILLMClient
from .routing_client import RoutingLLMClient


def create_llm_client(config: dict) -> LLMClientProtocol:
	"""
	Factory function to create LLM client based on config.

	Args:
		config: Configuration dict with llm settings

	Returns:
		LLMClientProtocol implementation
	"""
	llm_config=config.get("llm", {})
	server_config=config.get("server", {})
	provider=llm_config.get("provider", "auto")
	default_provider=llm_config.get("default_provider", "openai")

	if provider=="local":
		environment=server_config.get("environment", "local")
		allow_test_override=bool(server_config.get("allow_local_llm_provider_for_tests", False))
		if not is_local_environment(environment) and not allow_test_override:
			raise ValueError(
				f"llm.provider=local is only allowed in local/dev/test environments (ENVIRONMENT={environment})"
			)
		logger.info("Using local deterministic LLM client")
		return LocalDeterministicLLMClient()

	openai_client = OpenAILLMClient(
		api_key=llm_config.get("openai_api_key"),
		default_model=llm_config.get("openai_model", "gpt-4o-mini"),
		max_retries=llm_config.get("max_retries", 3),
		timeout_seconds=llm_config.get("request_timeout_seconds", 60.0),
	)
	bedrock_client = BedrockLLMClient(
		region=llm_config.get("bedrock_region", "ap-south-1"),
		max_retries=llm_config.get("max_retries", 3),
		timeout_seconds=llm_config.get("request_timeout_seconds", 60.0),
	)

	if provider=="openai":
		logger.info("Using OpenAI LLM client", model=llm_config.get("openai_model", "gpt-4o-mini"))
		return openai_client

	elif provider=="bedrock":
		logger.info("Using Bedrock LLM client", region=llm_config.get("bedrock_region", "ap-south-1"))
		return bedrock_client

	elif provider in {"auto", "hybrid"}:
		logger.info(
			"Using auto-routed LLM client",
			default_provider=default_provider,
			openai_model=llm_config.get("openai_model", "gpt-4o-mini"),
			bedrock_model=llm_config.get("bedrock_model", "anthropic.claude-3-haiku-20240307-v1:0"),
		)
		return RoutingLLMClient(
			openai_client=openai_client,
			bedrock_client=bedrock_client,
			default_provider=default_provider,
		)

	else:
		raise ValueError(f"Unknown LLM provider: {provider}")
