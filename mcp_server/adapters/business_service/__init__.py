"""Business Service read adapters used by MCP execution."""

from mcp_server.adapters.business_service.document_corpus import BusinessServiceDocumentCorpus
from mcp_server.adapters.business_service.protocols import DocumentCorpusProtocol

__all__ = ["BusinessServiceDocumentCorpus", "DocumentCorpusProtocol"]
