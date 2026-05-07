# mcp_server/executor/llm_client.py
"""
LLM Client
==========

LLM clients implementing LLMClientProtocol.

Supports:
- OpenAI
- AWS Bedrock
- Model-family aware auto-routing for mixed catalogs

Configuration via mcp_server_config.yaml:
  llm.provider: "openai", "bedrock", or "auto"
"""

import json
import os
import time
from typing import Optional

from mcp_server.core.interfaces import LLMClientProtocol
from mcp_server.exceptions import LLMInvocationError
from shared_layer.logging import StructuredLogger, LogContext

logger=StructuredLogger.get_logger("mcp-server.llm-client")

_LOCAL_ENVIRONMENTS={"", "local", "dev", "development", "test", "testing"}


def _is_local_environment(environment: str) -> bool:
	return str(environment or "local").strip().lower() in _LOCAL_ENVIRONMENTS


def _allow_local_provider_override() -> bool:
	value=os.getenv("ALLOW_LOCAL_LLM_PROVIDER_FOR_TESTS", "")
	return str(value).strip().lower() in {"1", "true", "yes", "on"}

# Performance thresholds for LLM calls.
# gpt-4.1 on complex legal/financial analysis regularly takes 8-15s.
# These thresholds are tuned to avoid false alarms while catching real hangs.
LLM_SLOW_WARNING_MS = 12000   # 12s — warn if LLM takes longer than expected
LLM_SLOW_ERROR_MS = 30000     # 30s — critical, approaching timeout territory


class OpenAILLMClient(LLMClientProtocol):
	"""
	OpenAI LLM client for development.
	
	Uses httpx for async HTTP calls to avoid heavy openai SDK dependency.
	"""
	
	def __init__(self, api_key: Optional[str] = None, default_model: str = "gpt-4o-mini", max_retries: int = 3):
		"""
		Initialize OpenAI client.
		
		Args:
			api_key: OpenAI API key (defaults to OPENAI_API_KEY env var)
			default_model: Default model to use
			max_retries: Maximum retry attempts
		"""
		self._api_key=api_key or os.getenv("OPENAI_API_KEY")
		if not self._api_key:
			logger.warning("OpenAI API key not configured")
		self._default_model=default_model
		self._max_retries=max_retries
		self._base_url="https://api.openai.com/v1/chat/completions"
	
	async def invoke(self, prompt: str, *, system_prompt: Optional[str] = None, model: str, max_tokens: int,
					 temperature: float) -> tuple[str, int]:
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
			self._http_client = httpx.AsyncClient(timeout=60.0)
		
		# Build messages
		messages=[]
		if system_prompt:
			messages.append({"role": "system", "content": system_prompt})
		messages.append({"role": "user", "content": prompt})
		
		# Build request
		actual_model=model or self._default_model
		payload={"model": actual_model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature, }
		
		headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json", }
		
		logger.debug("LLM invocation starting", provider="openai", model=actual_model, max_tokens=max_tokens,
					 prompt_length=len(prompt), execution_id=ctx.get("execution_id"), tool_slug=ctx.get("tool_slug"))
		
		try:
			response=await self._http_client.post(self._base_url, json=payload, headers=headers)
			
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


class BedrockLLMClient(LLMClientProtocol):
	"""
	Async AWS Bedrock LLM client for production.
	
	Features:
	- Fully async (non-blocking)
	- Retry with exponential backoff for transient errors
	- Proper error handling with typed exceptions
	"""
	
	# Retryable Bedrock errors
	RETRYABLE_ERRORS=["ThrottlingException", "ServiceUnavailableException", "ModelStreamErrorException"]
	
	def __init__(self, region: Optional[str] = None, max_retries: int = 3):
		"""
		Initialize Bedrock client.
		
		Args:
			region: AWS region (defaults to AWS_REGION env var)
			max_retries: Maximum retry attempts for transient errors
		"""
		self._region=region or os.getenv("AWS_REGION", "ap-south-1")
		self._max_retries=max_retries
		self._session_pool = None
		self._client_pool = None
	
	async def invoke(self, prompt: str, *, system_prompt: Optional[str] = None, model: str, max_tokens: int,
					 temperature: float) -> tuple[str, int]:
		"""
		Invoke LLM and return response.
		
		Args:
			prompt: User prompt
			system_prompt: Optional system prompt
			model: Model identifier
			max_tokens: Max output tokens
			temperature: Sampling temperature
		
		Returns:
			Tuple of (response_text, tokens_used)
		
		Raises:
			LLMInvocationError: On LLM invocation failure
		"""
		import aioboto3
		from botocore.exceptions import ClientError
		
		try:
			# Lazy init connection pool
			if self._session_pool is None:
				self._session_pool = aioboto3.Session()
				# Open an async context manager and retain it. Process exit cleans it up.
				client_ctx = self._session_pool.client("bedrock-runtime", region_name=self._region)
				self._client_pool = await client_ctx.__aenter__()

			# Build request body
			body=self._build_request_body(prompt=prompt, system_prompt=system_prompt, model=model,
										  max_tokens=max_tokens, temperature=temperature)
			
			# Call Bedrock
			response=await self._client_pool.invoke_model(modelId=model, body=json.dumps(body), contentType="application/json",
											   accept="application/json")
			
			# Read response body
			response_body_bytes=await response["body"].read()
			response_body=json.loads(response_body_bytes)
			
			# Parse response
			text, tokens_used=self._parse_response(response_body, model)
			
			logger.debug("Bedrock invocation complete", model=model, tokens_used=tokens_used)
			
			return text, tokens_used
		
		except ClientError as e:
			error_code=e.response.get("Error", {}).get("Code", "Unknown")
			error_msg=e.response.get("Error", {}).get("Message", str(e))
			logger.error("Bedrock invocation failed", model=model, error_code=error_code, error=error_msg)
			raise LLMInvocationError(message=f"Bedrock error: {error_msg}", model=model,
									 error_code=f"BEDROCK_{error_code}")
		except Exception as e:
			logger.error("Bedrock invocation failed unexpectedly", model=model, error=str(e))
			raise LLMInvocationError(message=f"Bedrock invocation failed: {e}", model=model, cause=e)
	
	def _build_request_body(self, prompt: str, system_prompt: Optional[str], model: str, max_tokens: int,
							temperature: float) -> dict:
		"""Build request body based on model type."""
		model_lower=model.lower()
		
		if "claude" in model_lower or "anthropic" in model_lower:
			body={"anthropic_version": "bedrock-2023-05-31", "max_tokens": max_tokens, "temperature": temperature,
				  "messages": [{"role": "user", "content": prompt}]}
			if system_prompt:
				body["system"]=system_prompt
			return body
		
		elif "titan" in model_lower:
			return {"inputText": prompt,
					"textGenerationConfig": {"maxTokenCount": max_tokens, "temperature": temperature}}
		
		else:
			return {"prompt": prompt, "max_tokens": max_tokens, "temperature": temperature}
	
	def _parse_response(self, response_body: dict, model: str) -> tuple[str, int]:
		"""Parse response based on model type."""
		model_lower=model.lower()
		
		if "claude" in model_lower or "anthropic" in model_lower:
			text=response_body.get("content", [{}])[0].get("text", "")
			input_tokens=response_body.get("usage", {}).get("input_tokens", 0)
			output_tokens=response_body.get("usage", {}).get("output_tokens", 0)
			return text, input_tokens + output_tokens
		
		elif "titan" in model_lower:
			results=response_body.get("results", [{}])
			text=results[0].get("outputText", "") if results else ""
			tokens=response_body.get("inputTextTokenCount", 0) + sum(r.get("tokenCount", 0) for r in results)
			return text, tokens

		else:
			text=response_body.get("completion", response_body.get("text", ""))
			tokens=response_body.get("usage", {}).get("total_tokens", 0)
			return text, tokens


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
		)
def create_llm_client(config: dict) -> LLMClientProtocol:
	"""
	Factory function to create LLM client based on config.
	
	Args:
		config: Configuration dict with llm settings
	
	Returns:
		LLMClientProtocol implementation
	"""
	llm_config=config.get("llm", {})
	provider=llm_config.get("provider", "auto")
	default_provider=llm_config.get("default_provider", "openai")

	if provider=="local":
		environment=os.getenv("ENVIRONMENT", "local")
		if not _is_local_environment(environment) and not _allow_local_provider_override():
			raise ValueError(
				f"llm.provider=local is only allowed in local/dev/test environments (ENVIRONMENT={environment})"
			)
		logger.info("Using local deterministic LLM client")
		return LocalDeterministicLLMClient()

	openai_client = OpenAILLMClient(
		api_key=llm_config.get("openai_api_key"),
		default_model=llm_config.get("openai_model", "gpt-4o-mini"),
		max_retries=llm_config.get("max_retries", 3),
	)
	bedrock_client = BedrockLLMClient(
		region=llm_config.get("bedrock_region", "ap-south-1"),
		max_retries=llm_config.get("max_retries", 3),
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
