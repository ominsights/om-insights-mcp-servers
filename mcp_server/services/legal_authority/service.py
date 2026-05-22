"""Provider-neutral legal authority search orchestration."""

from __future__ import annotations

from mcp_server.services.legal_authority.models import LegalAuthorityProviderResponse, LegalAuthorityQuery
from mcp_server.services.legal_authority.protocols import (
	LegalAuthorityProviderProtocol,
	LegalAuthoritySearchServiceProtocol,
)


class LegalAuthoritySearchService(LegalAuthoritySearchServiceProtocol):
	"""MCP-facing legal authority capability that delegates to the configured provider."""

	def __init__(self, *, provider: LegalAuthorityProviderProtocol):
		self._provider = provider

	async def search(self, query: LegalAuthorityQuery, *, request_id: str) -> LegalAuthorityProviderResponse:
		return await self._provider.search(query, request_id=request_id)

