# mcp_server/executor/llm_client.py
"""
LLM Client
==========

Async Bedrock LLM client implementing LLMClientProtocol.

Features:
- Fully async with aioboto3
- Retry with exponential backoff
- Proper error handling
- Support for Claude, Titan models
"""

import json
import os
from typing import Optional

import aioboto3
from botocore.exceptions import ClientError
from tenacity import (retry, stop_after_attempt, wait_exponential, retry_if_exception_type, )

from mcp_server.exceptions import LLMInvocationError
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.llm-client")

# Retryable Bedrock errors
RETRYABLE_ERRORS=["ThrottlingException", "ServiceUnavailableException", "ModelStreamErrorException", ]


def is_retryable_error(exception: Exception) -> bool:
	"""Check if exception is retryable."""
	if isinstance(exception, ClientError):
		error_code=exception.response.get("Error", {}).get("Code", "")
		return error_code in RETRYABLE_ERRORS
	return False


class BedrockLLMClient:
	"""
	Async AWS Bedrock LLM client.
	
	Features:
	- Fully async (non-blocking)
	- Retry with exponential backoff for transient errors
	- Proper error handling with typed exceptions
	"""
	
	def __init__(self, region: Optional[str] = None, max_retries: int = 3, ):
		"""
		Initialize Bedrock client.
		
		Args:
			region: AWS region (defaults to AWS_REGION env var)
			max_retries: Maximum retry attempts for transient errors
		"""
		self._region=region or os.getenv("AWS_REGION", "us-east-1")
		self._session=aioboto3.Session()
		self._max_retries=max_retries
	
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
		return await self._invoke_with_retry(prompt=prompt, system_prompt=system_prompt, model=model,
			max_tokens=max_tokens, temperature=temperature)
	
	@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=1, max=10),
		retry=retry_if_exception_type((ClientError,)),
		before_sleep=lambda retry_state: logger.warning("Retrying LLM invocation", attempt=retry_state.attempt_number,
			wait=retry_state.next_action.sleep))
	async def _invoke_with_retry(self, prompt: str, system_prompt: Optional[str], model: str, max_tokens: int,
			temperature: float) -> tuple[str, int]:
		"""Invoke with retry logic."""
		try:
			async with self._session.client("bedrock-runtime", region_name=self._region) as client:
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
				
				logger.debug("LLM invocation complete", model=model, tokens_used=tokens_used, response_length=len(text))
				
				return text, tokens_used
		
		except ClientError as e:
			error_code=e.response.get("Error", {}).get("Code", "Unknown")
			error_msg=e.response.get("Error", {}).get("Message", str(e))
			
			# Don't retry non-retryable errors
			if error_code not in RETRYABLE_ERRORS:
				logger.error("Bedrock invocation failed", model=model, error_code=error_code, error=error_msg)
				raise LLMInvocationError(message=f"Bedrock error: {error_msg}", model=model,
					error_code=f"BEDROCK_{error_code}")
			raise  # Let retry handle it
		
		except Exception as e:
			logger.error("LLM invocation failed unexpectedly", model=model, error=str(e))
			raise LLMInvocationError(message=f"LLM invocation failed: {e}", model=model, cause=e)
	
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
			# Generic format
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


class MockLLMClient:
	"""
	Mock LLM client for testing.
	
	Returns predictable responses without calling Bedrock.
	"""
	
	async def invoke(self, prompt: str, *, system_prompt: Optional[str] = None, model: str, max_tokens: int,
			temperature: float) -> tuple[str, int]:
		"""Return mock response based on prompt content."""
		prompt_lower=prompt.lower()
		
		if "summarize" in prompt_lower:
			response=("This is a mock summary of the document. "
					  "Key points include: 1) Main topic, 2) Important details, 3) Conclusions.")
		elif "search" in prompt_lower or "find" in prompt_lower:
			response="Found relevant information in the documents."
		elif "analyze" in prompt_lower:
			response=("Analysis complete. The document contains several key sections "
					  "with important information relevant to your query.")
		elif "draft" in prompt_lower or "write" in prompt_lower:
			response=("Here is a draft based on your requirements:\n\n"
					  "[Draft content would appear here based on the template and inputs]")
		else:
			response=f"Mock response for: {prompt[:100]}..."
		
		# Mock token count (roughly 1 token per 4 chars)
		mock_tokens=(len(prompt) + len(response)) // 4
		
		return response, mock_tokens