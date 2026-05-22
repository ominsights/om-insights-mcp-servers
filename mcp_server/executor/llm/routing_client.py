"""Model-family router for MCP LLM clients."""

from typing import Optional

from mcp_server.executor.llm.protocols import LLMClientProtocol
from mcp_server.exceptions import LLMInvocationError

from .constants import logger


class RoutingLLMClient(LLMClientProtocol):
	"""
	Route LLM invocations to the correct provider based on model family.

	This lets the tool catalog stay model-centric (for example `gpt-4.1`,
	`gpt-4.1-mini`, `anthropic.claude-*`) instead of forcing one global
	provider switch for every template tool.
	"""

	def __init__(
		self,
		*,
		openai_client: Optional[LLMClientProtocol] = None,
		bedrock_client: Optional[LLMClientProtocol] = None,
		default_provider: str = "openai",
	):
		self._openai_client = openai_client
		self._bedrock_client = bedrock_client
		self._default_provider = default_provider if default_provider in {"openai", "bedrock"} else "openai"

	def _select_provider(self, model: str) -> str:
		model_lower = (model or "").lower()

		openai_markers = ("gpt-", "o1", "o3", "o4", "text-", "chatgpt")
		bedrock_markers = ("claude", "anthropic", "titan", "amazon.", "nova", "llama", "mistral")

		if any(marker in model_lower for marker in openai_markers):
			return "openai"
		if any(marker in model_lower for marker in bedrock_markers):
			return "bedrock"
		return self._default_provider

	async def invoke(
		self,
		prompt: str,
		*,
		system_prompt: Optional[str] = None,
		model: str,
		max_tokens: int,
		temperature: float,
		response_format: Optional[str] = None,
	) -> tuple[str, int]:
		provider = self._select_provider(model)

		if provider == "openai":
			if self._openai_client is None:
				raise LLMInvocationError(
					message="OpenAI client not configured for model-routed invocation",
					model=model,
					error_code="MISSING_OPENAI_CLIENT",
				)
			logger.info("Routing LLM invocation", provider="openai", model=model)
			return await self._openai_client.invoke(
				prompt=prompt,
				system_prompt=system_prompt,
				model=model,
				max_tokens=max_tokens,
				temperature=temperature,
				response_format=response_format,
			)

		if self._bedrock_client is None:
			raise LLMInvocationError(
				message="Bedrock client not configured for model-routed invocation",
				model=model,
				error_code="MISSING_BEDROCK_CLIENT",
			)
		logger.info("Routing LLM invocation", provider="bedrock", model=model)
		return await self._bedrock_client.invoke(
			prompt=prompt,
			system_prompt=system_prompt,
			model=model,
			max_tokens=max_tokens,
			temperature=temperature,
			response_format=response_format,
		)

	async def close(self) -> None:
		if self._openai_client is not None:
			await self._openai_client.close()
		if self._bedrock_client is not None:
			await self._bedrock_client.close()
