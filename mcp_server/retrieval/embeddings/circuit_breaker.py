"""Small circuit breaker for retrieval provider calls."""

from __future__ import annotations

import time


class EmbeddingCircuitBreaker:
	"""Temporarily blocks provider calls after repeated failures."""

	def __init__(self, *, failure_threshold: int, reset_seconds: float) -> None:
		self._failure_threshold = failure_threshold
		self._reset_seconds = reset_seconds
		self._failure_count = 0
		self._opened_at: float | None = None

	def allow_request(self) -> bool:
		if self._opened_at is None:
			return True
		if time.monotonic() - self._opened_at >= self._reset_seconds:
			self._opened_at = None
			self._failure_count = 0
			return True
		return False

	def record_success(self) -> None:
		self._failure_count = 0
		self._opened_at = None

	def record_failure(self) -> None:
		self._failure_count += 1
		if self._failure_count >= self._failure_threshold:
			self._opened_at = time.monotonic()

	@property
	def is_open(self) -> bool:
		return not self.allow_request()

	@property
	def failure_count(self) -> int:
		return self._failure_count
