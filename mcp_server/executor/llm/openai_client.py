"""OpenAI-backed MCP LLM client."""

import asyncio
import time
from typing import Optional

from mcp_server.executor.llm.protocols import LLMClientProtocol
from mcp_server.exceptions import LLMInvocationError
from shared_layer.logging import LogContext

from .constants import LLM_SLOW_ERROR_MS, LLM_SLOW_WARNING_MS, logger


class OpenAILLMClient(LLMClientProtocol):
	"""
	OpenAI LLM client for development.

	Uses httpx for async HTTP calls to avoid heavy openai SDK dependency.
	"""

	_RETRYABLE_STATUS_CODES = {408, 409, 429, 500, 502, 503, 504}

	def __init__(
		self,
		api_key: Optional[str] = None,
		default_model: str = "gpt-4o-mini",
		max_retries: int = 3,
		timeout_seconds: float = 60.0,
	):
		"""
		Initialize OpenAI client.

		Args:
			api_key: OpenAI API key supplied by typed config
			default_model: Default model to use
			max_retries: Maximum retry attempts
		"""
		self._api_key=api_key or ""
		if not self._api_key:
			logger.warning("OpenAI API key not configured")
		self._default_model=default_model
		self._max_retries=max_retries
		self._timeout_seconds=timeout_seconds
		self._base_url="https://api.openai.com/v1/chat/completions"

	async def invoke(self, prompt: str, *, system_prompt: Optional[str] = None, model: str, max_tokens: int,
					 temperature: float, response_format: Optional[str] = None) -> tuple[str, int]:
		"""
		Invoke OpenAI and return response.

		Args:
			prompt: User prompt
			system_prompt: Optional system prompt
			model: Model identifier (e.g., gpt-4o-mini)
			max_tokens: Max output tokens
			temperature: Sampling temperature

		Returns:
			Tuple of (response_text, tokens_used)

		Raises:
			LLMInvocationError: On invocation failure
		"""
		import httpx

		start_time=time.time()
		ctx=LogContext.get_dict()

		if not self._api_key:
			raise LLMInvocationError(message="OpenAI API key not configured", model=model, error_code="MISSING_API_KEY")

		# Lazy init HTTP client for connection pooling
		if not hasattr(self, "_http_client") or self._http_client is None:
			self._http_client = httpx.AsyncClient(timeout=self._timeout_seconds)

		# Build messages
		messages=[]
		if system_prompt:
			messages.append({"role": "system", "content": system_prompt})
		messages.append({"role": "user", "content": prompt})

		# Build request
		actual_model=model or self._default_model
		payload={"model": actual_model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature, }
		if response_format == "json_object":
			payload["response_format"] = {"type": "json_object"}

		headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json", }

		logger.debug("LLM invocation starting", provider="openai", model=actual_model, max_tokens=max_tokens,
					 prompt_length=len(prompt), execution_id=ctx.get("execution_id"), tool_slug=ctx.get("tool_slug"))

		try:
			response = None
			for attempt in range(self._max_retries + 1):
				try:
					response=await self._http_client.post(self._base_url, json=payload, headers=headers)
				except httpx.RequestError:
					if attempt >= self._max_retries:
						raise
					await asyncio.sleep(min(0.25 * (2 ** attempt), 2.0))
					continue
				if response.status_code not in self._RETRYABLE_STATUS_CODES or attempt >= self._max_retries:
					break
				await asyncio.sleep(min(0.25 * (2 ** attempt), 2.0))
			if response is None:
				raise LLMInvocationError(message="OpenAI request did not return a response", model=model)

			latency_ms=int((time.time() - start_time) * 1000)

			if response.status_code!=200:
				error_body=response.json() if response.content else {}
				error_msg=error_body.get("error", {}).get("message", response.text)
				logger.error("OpenAI API error", provider="openai", model=actual_model,
							 status_code=response.status_code, error=error_msg, latency_ms=latency_ms,
							 execution_id=ctx.get("execution_id"), tool_slug=ctx.get("tool_slug"))
				raise LLMInvocationError(message=f"OpenAI API error: {error_msg}", model=model,
										 error_code=f"OPENAI_{response.status_code}")

			result=response.json()

			# Extract response
			text=result["choices"][0]["message"]["content"]
			usage=result.get("usage", {})
			tokens_used=usage.get("total_tokens", 0)
			input_tokens=usage.get("prompt_tokens", 0)
			output_tokens=usage.get("completion_tokens", 0)

			# Log with performance alerting
			log_data={"provider": "openai", "model": actual_model, "tokens_used": tokens_used,
					  "input_tokens": input_tokens, "output_tokens": output_tokens, "latency_ms": latency_ms,
					  "execution_id": ctx.get("execution_id"), "tool_slug": ctx.get("tool_slug")}

			if latency_ms >= LLM_SLOW_ERROR_MS:
				logger.error("LLM SLOW - Critical", alert_type="llm_slow_critical", **log_data)
			elif latency_ms >= LLM_SLOW_WARNING_MS:
				logger.warning("LLM SLOW - Warning", alert_type="llm_slow_warning", **log_data)
			else:
				logger.info("LLM invocation complete", **log_data)

			return text, tokens_used

		except httpx.RequestError as e:
			latency_ms=int((time.time() - start_time) * 1000)
			logger.error("OpenAI request failed", provider="openai", model=actual_model, error=str(e),
						 error_type=type(e).__name__, latency_ms=latency_ms, execution_id=ctx.get("execution_id"),
						 tool_slug=ctx.get("tool_slug"))
			raise LLMInvocationError(message=f"OpenAI request failed: {e}", model=model, cause=e)
		except LLMInvocationError:
			raise
		except Exception as e:
			latency_ms=int((time.time() - start_time) * 1000)
			logger.error("OpenAI invocation failed unexpectedly", provider="openai", model=actual_model, error=str(e),
						 error_type=type(e).__name__, latency_ms=latency_ms, execution_id=ctx.get("execution_id"),
						 tool_slug=ctx.get("tool_slug"))
			raise LLMInvocationError(message=f"OpenAI invocation failed: {e}", model=model, cause=e)

	async def close(self) -> None:
		if hasattr(self, "_http_client") and self._http_client is not None:
			await self._http_client.aclose()
			self._http_client = None
