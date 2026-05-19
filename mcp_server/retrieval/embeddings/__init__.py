"""Managed embedding providers for MCP retrieval."""

from mcp_server.retrieval.embeddings.factory import create_embedding_provider
from mcp_server.retrieval.embeddings.protocols import EmbeddingProviderProtocol

__all__ = [
	"EmbeddingProviderProtocol",
	"create_embedding_provider",
]
