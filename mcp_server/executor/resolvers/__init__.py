# mcp_server/executor/resolvers/__init__.py
"""
Input Resolvers Package
=======================

Resolvers transform input references into actual content:
- document_id → document_text

Usage:
    from mcp_server.executor.resolvers import ResolverRegistry, DocumentResolver
    
    registry = ResolverRegistry()
    registry.register(DocumentResolver(db))
    
    enriched_input = await registry.resolve_all(input_data, context)
"""

from mcp_server.exceptions import ResolverError
from mcp_server.executor.resolvers.base import BaseResolver, ResolverRegistry
from mcp_server.executor.resolvers.client_resolver import ClientResolver
from mcp_server.executor.resolvers.document_resolver import DocumentResolver

__all__=["BaseResolver", "ResolverRegistry", "ResolverError", "DocumentResolver", "ClientResolver", ]
