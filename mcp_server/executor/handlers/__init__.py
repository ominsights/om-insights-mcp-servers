# mcp_server/executor/handlers/__init__.py
"""
Native Tool Handlers
====================

Handlers encode domain expertise as Python code.
Each handler implements NativeToolProtocol.

Usage:
    from mcp_server.executor.handlers import HandlerRegistry, BaseNativeHandler
    
    registry = HandlerRegistry()
    registry.register(DocumentSearchHandler(db=db))
"""

from mcp_server.executor.handlers.base import BaseNativeHandler
from mcp_server.executor.handlers.registry import HandlerRegistry

__all__=["BaseNativeHandler", "HandlerRegistry", ]