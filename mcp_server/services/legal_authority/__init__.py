"""Provider-neutral legal authority search service."""

from mcp_server.services.legal_authority.handler import LegalAuthoritySearchHandler
from mcp_server.services.legal_authority.service import LegalAuthoritySearchService

__all__ = ["LegalAuthoritySearchHandler", "LegalAuthoritySearchService"]

