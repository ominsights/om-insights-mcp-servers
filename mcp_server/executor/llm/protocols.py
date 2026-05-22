"""LLM client contract for MCP template tools."""

from typing import Optional, Protocol, runtime_checkable


@runtime_checkable
class LLMClientProtocol(Protocol):
	"""Provider-agnostic LLM invocation contract."""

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
		"""Invoke an LLM and return response text plus token count."""
		...

	async def close(self) -> None:
		"""Close provider-owned SDK clients or pooled transports."""
		...
