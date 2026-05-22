"""Legal authority provider protocols."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from mcp_server.legal_authority.models import LegalAuthorityProviderResponse, LegalAuthorityQuery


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
