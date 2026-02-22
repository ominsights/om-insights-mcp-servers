# mcp_server/di/__init__.py
"""
Dependency Injection for MCP Server
====================================

DI containers following Context Engine patterns.

Usage:
    from mcp_server.di import ExecutorContainer, DEFAULT_CONFIG
    
    container = ExecutorContainer()
    container.config.from_dict(DEFAULT_CONFIG)
    container.db.override(providers.Object(db))
    
    executor = container.template_executor()
"""

from mcp_server.di.container_manager import ContainerManager
from mcp_server.di.executor_container import ExecutorContainer, DEFAULT_CONFIG

__all__=["ExecutorContainer", "ContainerManager", "DEFAULT_CONFIG", ]