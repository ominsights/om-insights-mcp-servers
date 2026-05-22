"""Legal authority service/provider protocols."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from mcp_server.services.legal_authority.models import LegalAuthorityProviderResponse, LegalAuthorityQuery


@runtime_checkable
class LegalAuthorityProviderProtocol(Protocol):
	"""Provider-neutral authority search contract."""

	@property
	def provider_name(self) -> str:
		"""Stable provider identifier."""
		...

	async def search(self, query: LegalAuthorityQuery, *, request_id: str) -> LegalAuthorityProviderResponse:
		"""Search authorities using provider-specific APIs and return normalized results."""
		...


@runtime_checkable
class LegalAuthoritySearchServiceProtocol(Protocol):
	"""MCP-facing legal authority search capability."""

	async def search(self, query: LegalAuthorityQuery, *, request_id: str) -> LegalAuthorityProviderResponse:
		"""Search legal authority sources and return normalized provider results."""
		...
