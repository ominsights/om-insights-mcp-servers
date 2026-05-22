"""Deterministic no-network MCP LLM client for local execution."""

from typing import Optional

from mcp_server.executor.llm.protocols import LLMClientProtocol

from .constants import logger


class LocalDeterministicLLMClient(LLMClientProtocol):
	"""Deterministic no-network LLM client for local MCP tool execution."""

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
		prompt_text=(prompt or "").strip()
		system_text=(system_prompt or "").strip()
		combined=f"{system_text}\n{prompt_text}".lower()
		if "draft" in combined or "notice" in combined or "letter" in combined:
			text=(
				"Draft:\n\n"
				"This local deterministic draft is based on the provided tool inputs. "
				"Review it against the uploaded record before use."
			)
		elif "summar" in combined:
			text="Local deterministic summary generated from the provided tool inputs."
		else:
			text="Local deterministic response generated from the provided tool inputs."
		tokens=max(1, (len(prompt_text) + len(system_text) + len(text)) // 4)
		logger.info("Local deterministic LLM invocation complete", model=model or "local-deterministic",
					tokens_used=tokens)
		return text[:max_tokens * 8 if max_tokens else len(text)], tokens

	async def close(self) -> None:
		return None
