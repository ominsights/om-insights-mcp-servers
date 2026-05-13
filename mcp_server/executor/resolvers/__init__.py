# mcp_server/executor/resolvers/__init__.py
"""
Input Resolvers Package
=======================

Resolvers transform input references into actual content:
- query → document_id (auto-resolution when document_id is missing)
- document_id → document_text
- document_ids → document_texts

Usage:
    from mcp_server.executor.resolvers import ResolverRegistry, AutoDocumentResolver, DocumentResolver, MultiDocumentResolver
    
    registry = ResolverRegistry()
    registry.register(AutoDocumentResolver(db))  # runs first: injects document_id
    registry.register(DocumentResolver(db))       # runs second: resolves content
    registry.register(MultiDocumentResolver(db))  # resolves explicit scoped document lists
    
    enriched_input = await registry.resolve_all(input_data, context)
"""

from mcp_server.exceptions import ResolverError
from mcp_server.executor.resolvers.base import BaseResolver, ResolverRegistry
from mcp_server.executor.resolvers.auto_document_resolver import AutoDocumentResolver
from mcp_server.executor.resolvers.client_resolver import ClientResolver
from mcp_server.executor.resolvers.document_resolver import DocumentResolver, MultiDocumentResolver

__all__=[
	"BaseResolver",
	"ResolverRegistry",
	"ResolverError",
	"AutoDocumentResolver",
	"DocumentResolver",
	"MultiDocumentResolver",
	"ClientResolver",
]
