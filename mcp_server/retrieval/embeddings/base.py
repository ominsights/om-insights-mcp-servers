"""Shared lifecycle, retry, and observability for embedding providers."""

from __future__ import annotations

import asyncio
import random
import time
from abc import ABC, abstractmethod
from typing import List

from mcp_server.config.settings import EmbeddingSettings
from mcp_server.retrieval.embeddings.circuit_breaker import EmbeddingCircuitBreaker
from mcp_server.retrieval.embeddings.errors import EmbeddingProviderError, EmbeddingProviderUnavailable
from mcp_server.retrieval.embeddings.protocols import EmbeddingProviderProtocol
from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.retrieval.embeddings")


class ManagedEmbeddingProvider(EmbeddingProviderProtocol, ABC):
	"""Base class for managed embedding providers."""

	def __init__(self, settings: EmbeddingSettings) -> None:
		self._settings = settings
		self._circuit = EmbeddingCircuitBreaker(
			failure_threshold=settings.circuit_breaker_failure_threshold,
			reset_seconds=settings.circuit_breaker_reset_seconds,
		)

	@property
	def provider(self) -> str:
		return self._settings.provider

	@property
	def model(self) -> str:
		return self._settings.model

	@property
	def dimensions(self) -> int:
		return self._settings.resolved_dimensions

	def validate_runtime_contract(self) -> None:
		mismatches = []
		if self._settings.required_provider and self.provider != self._settings.required_provider:
			mismatches.append(f"provider required={self._settings.required_provider} actual={self.provider}")
		if self._settings.required_model and self.model != self._settings.required_model:
			mismatches.append(f"model required={self._settings.required_model} actual={self.model}")
		if self._settings.required_dimensions and self.dimensions != self._settings.required_dimensions:
			mismatches.append(f"dimensions required={self._settings.required_dimensions} actual={self.dimensions}")
		if mismatches:
			raise RuntimeError("MCP embedding runtime contract mismatch: " + "; ".join(mismatches))
		logger.info(
			"MCP embedding runtime contract validated",
			provider=self.provider,
			model=self.model,
			dimensions=self.dimensions,
		)

	async def probe(self) -> None:
		if not self._settings.startup_probe_enabled:
			return
		await self.embed_text("health check")

	async def embed_text(self, text: str) -> List[float]:
		if not self._circuit.allow_request():
			raise EmbeddingProviderUnavailable(
				"Embedding provider circuit is open",
				provider=self.provider,
				model=self.model,
				retryable=True,
			)

		start_time = time.monotonic()
		last_error: Exception | None = None
		for attempt in range(self._settings.max_retries + 1):
			try:
				vector = await self._embed_once(text)
				self._validate_dimensions(vector)
				self._circuit.record_success()
				latency_ms = int((time.monotonic() - start_time) * 1000)
				logger.info(
					"Embedding provider call complete",
					provider=self.provider,
					model=self.model,
					dimensions=len(vector),
					latency_ms=latency_ms,
					attempt=attempt + 1,
				)
				return vector
			except Exception as exc:
				last_error = exc
				retryable = self._is_retryable(exc)
				if attempt >= self._settings.max_retries or not retryable:
					self._circuit.record_failure()
					latency_ms = int((time.monotonic() - start_time) * 1000)
					logger.warning(
						"Embedding provider call failed",
						provider=self.provider,
						model=self.model,
						error=str(exc),
						error_type=type(exc).__name__,
						retryable=retryable,
						latency_ms=latency_ms,
						attempt=attempt + 1,
						circuit_open=self._circuit.is_open,
					)
					raise
				delay = self._retry_delay(attempt)
				logger.warning(
					"Embedding provider transient failure; retrying",
					provider=self.provider,
					model=self.model,
					error=str(exc),
					error_type=type(exc).__name__,
					attempt=attempt + 1,
					delay_seconds=delay,
				)
				await asyncio.sleep(delay)

		if last_error:
			raise last_error
		raise EmbeddingProviderError(
			"Embedding provider failed without returning an error",
			provider=self.provider,
			model=self.model,
			retryable=True,
		)

	async def close(self) -> None:
		return None

	@abstractmethod
	async def _embed_once(self, text: str) -> List[float]:
		"""Perform one provider call."""

	def _is_retryable(self, exc: Exception) -> bool:
		if isinstance(exc, EmbeddingProviderError):
			return exc.retryable
		return False

	def _validate_dimensions(self, vector: List[float]) -> None:
		if len(vector) != self.dimensions:
			raise EmbeddingProviderError(
				f"Embedding dimension mismatch: expected={self.dimensions} actual={len(vector)}",
				provider=self.provider,
				model=self.model,
				retryable=False,
			)

	def _retry_delay(self, attempt: int) -> float:
		base = self._settings.retry_base_delay_seconds * (2 ** attempt)
		jitter = random.uniform(0, self._settings.retry_jitter_seconds)
		return min(base + jitter, self._settings.retry_max_delay_seconds)
