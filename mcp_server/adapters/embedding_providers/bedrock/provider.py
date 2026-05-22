"""AWS Bedrock embedding provider."""

from __future__ import annotations

import asyncio
import json
from typing import Any, Callable, List

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError, ConnectionClosedError, ConnectTimeoutError, EndpointConnectionError, ReadTimeoutError

from mcp_server.config.settings import EmbeddingSettings
from mcp_server.retrieval.embeddings.base import ManagedEmbeddingProvider
from mcp_server.retrieval.embeddings.errors import EmbeddingProviderError


class BedrockEmbeddingProvider(ManagedEmbeddingProvider):
	"""Managed Bedrock embedding client."""

	_RETRYABLE_ERROR_CODES = {
		"ThrottlingException",
		"TooManyRequestsException",
		"ServiceUnavailableException",
		"InternalServerException",
		"ModelTimeoutException",
	}

	def __init__(
		self,
		settings: EmbeddingSettings,
		*,
		region: str,
		client_factory: Callable[..., Any] = boto3.client,
	) -> None:
		super().__init__(settings)
		self._region = region
		self._client_factory = client_factory
		self._client: Any | None = None

	async def _embed_once(self, text: str) -> List[float]:
		try:
			return await asyncio.wait_for(
				asyncio.to_thread(self._invoke_bedrock, text),
				timeout=self._settings.timeout_seconds,
			)
		except asyncio.TimeoutError as exc:
			raise EmbeddingProviderError(
				"Bedrock embedding request timed out",
				provider=self.provider,
				model=self.model,
				retryable=True,
			) from exc

	async def close(self) -> None:
		if self._client is not None and hasattr(self._client, "close"):
			await asyncio.to_thread(self._client.close)
		self._client = None

	def _invoke_bedrock(self, text: str) -> List[float]:
		response = self._get_client().invoke_model(
			modelId=self.model,
			body=json.dumps({"inputText": text}),
			contentType="application/json",
			accept="application/json",
		)
		payload = json.loads(response["body"].read())
		embedding = payload.get("embedding") or payload.get("vector")
		if not embedding:
			raise EmbeddingProviderError(
				"Bedrock embedding response did not include an embedding vector",
				provider=self.provider,
				model=self.model,
				retryable=False,
			)
		return embedding

	def _get_client(self) -> Any:
		if self._client is None:
			config = Config(
				connect_timeout=self._settings.timeout_seconds,
				read_timeout=self._settings.timeout_seconds,
				retries={"max_attempts": 1},
			)
			self._client = self._client_factory(
				"bedrock-runtime",
				region_name=self._region,
				config=config,
			)
		return self._client

	def _is_retryable(self, exc: Exception) -> bool:
		if isinstance(exc, (ConnectionClosedError, ConnectTimeoutError, EndpointConnectionError, ReadTimeoutError)):
			return True
		if isinstance(exc, ClientError):
			code = exc.response.get("Error", {}).get("Code", "")
			return code in self._RETRYABLE_ERROR_CODES
		return super()._is_retryable(exc)
