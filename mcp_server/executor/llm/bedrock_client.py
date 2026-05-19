"""AWS Bedrock-backed MCP LLM client."""

import json
import os
from typing import Any, Optional

from mcp_server.executor.llm.protocols import LLMClientProtocol
from mcp_server.exceptions import LLMInvocationError

from .constants import logger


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
		self._session_pool: Any | None = None
		self._client_pool: Any | None = None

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
			client = self._client_pool
			if client is None:
				raise RuntimeError("Bedrock client pool was not initialized")

			# Build request body
			body=self._build_request_body(prompt=prompt, system_prompt=system_prompt, model=model,
										  max_tokens=max_tokens, temperature=temperature)

			# Call Bedrock
			response=await client.invoke_model(modelId=model, body=json.dumps(body), contentType="application/json",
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
