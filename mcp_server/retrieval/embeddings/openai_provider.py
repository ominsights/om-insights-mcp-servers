"""OpenAI embedding provider."""

from __future__ import annotations

from typing import Any, Callable, List

import httpx

from mcp_server.config.settings import EmbeddingSettings
from mcp_server.retrieval.embeddings.base import ManagedEmbeddingProvider
from mcp_server.retrieval.embeddings.errors import EmbeddingProviderError


class OpenAIEmbeddingProvider(ManagedEmbeddingProvider):
	"""Managed OpenAI embedding client."""

	_RETRYABLE_STATUS_CODES = {408, 409, 429, 500, 502, 503, 504}

	def __init__(
		self,
		settings: EmbeddingSettings,
		*,
		api_key: str,
		client_factory: Callable[..., httpx.AsyncClient] = httpx.AsyncClient,
	) -> None:
		super().__init__(settings)
		self._api_key = api_key
		self._client_factory = client_factory
		self._client: httpx.AsyncClient | None = None
		self._base_url = "https://api.openai.com/v1/embeddings"

	async def _embed_once(self, text: str) -> List[float]:
		if not self._api_key:
			raise EmbeddingProviderError(
				"OPENAI_API_KEY is required when retrieval.embedding.provider=openai",
				provider=self.provider,
				model=self.model,
				retryable=False,
			)
		client = self._get_client()
		response = await client.post(
			self._base_url,
			json={"model": self.model, "input": text},
			headers={"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"},
		)
		if response.status_code != 200:
			raise EmbeddingProviderError(
				self._openai_error_message(response),
				provider=self.provider,
				model=self.model,
				retryable=response.status_code in self._RETRYABLE_STATUS_CODES,
			)
		payload = response.json()
		try:
			return payload["data"][0]["embedding"]
		except (KeyError, IndexError, TypeError) as exc:
			raise EmbeddingProviderError(
				"OpenAI embedding response did not include data[0].embedding",
				provider=self.provider,
				model=self.model,
				retryable=False,
			) from exc

	async def close(self) -> None:
		if self._client is not None:
			await self._client.aclose()
			self._client = None

	def _get_client(self) -> httpx.AsyncClient:
		if self._client is None:
			timeout = httpx.Timeout(self._settings.timeout_seconds)
			self._client = self._client_factory(timeout=timeout)
		return self._client

	def _is_retryable(self, exc: Exception) -> bool:
		if isinstance(exc, (httpx.TimeoutException, httpx.NetworkError)):
			return True
		return super()._is_retryable(exc)

	@staticmethod
	def _openai_error_message(response: Any) -> str:
		try:
			payload = response.json()
			message = payload.get("error", {}).get("message")
			if message:
				return f"OpenAI embeddings API error: {message}"
		except Exception:
			pass
		return f"OpenAI embeddings API error: HTTP {response.status_code}"
