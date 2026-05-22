"""Provider-backed legal authority search capability."""

from mcp_server.legal_authority.handler import LegalAuthoritySearchHandler
from mcp_server.legal_authority.indian_kanoon import IndianKanoonAuthorityProvider

__all__ = ["IndianKanoonAuthorityProvider", "LegalAuthoritySearchHandler"]
