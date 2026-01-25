"""
Core Tools Package
==================

Vertical-agnostic native tools that work for all users.

Tools:
- document_search: Semantic search across user's documents
"""

from mcp_server.tools.core.document_search import DocumentSearchTool

__all__ = [
    "DocumentSearchTool",
]
