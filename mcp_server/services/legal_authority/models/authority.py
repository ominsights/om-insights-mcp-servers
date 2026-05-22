"""Provider-neutral legal authority search models."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class LegalAuthorityQuery:
	"""Structured search query produced by upstream legal research planning."""

	primary_query: str
	alternative_queries: list[str] = field(default_factory=list)
	jurisdiction: str = "india"
	court_level: str = "all"
	acts_sections: list[str] = field(default_factory=list)
	legal_issues: list[str] = field(default_factory=list)
	result_limit: int | None = None


@dataclass(frozen=True)
class LegalAuthorityProviderResponse:
	"""Provider-normalized authority search response."""

	status: str
	results: list[dict[str, Any]]
	warnings: list[dict[str, Any]] = field(default_factory=list)
	provider_metadata: dict[str, Any] = field(default_factory=dict)


class LegalAuthorityProviderError(Exception):
	"""Safe provider error without secret-bearing payloads."""

	def __init__(self, code: str, message: str, *, retryable: bool = False):
		super().__init__(message)
		self.code = code
		self.message = message
		self.retryable = retryable
