# mcp_server/executor/handlers/core/__init__.py
"""
Core Handlers
=============

Handlers available to all verticals.
"""

from mcp_server.executor.handlers.core.document_search import DocumentSearchHandler

__all__ = ["DocumentSearchHandler"]
