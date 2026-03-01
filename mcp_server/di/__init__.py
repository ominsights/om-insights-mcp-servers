# mcp_server/di/__init__.py
"""
Dependency Injection for MCP Server
====================================

DI containers following Context Engine patterns.
Configuration loaded from mcp_server/config/mcp_server_config.yaml

Usage:
    from mcp_server.di import ExecutorContainer, load_config
    
    config = load_config()  # Loads from YAML with env var overrides
    
    container = ExecutorContainer()
    container.config.from_dict(config)
    container.db.override(providers.Object(db))
    
    executor = container.template_executor()
"""

from mcp_server.di.container_manager import ContainerManager
from mcp_server.di.executor_container import ExecutorContainer, load_config

__all__=["ExecutorContainer", "ContainerManager", "load_config"]