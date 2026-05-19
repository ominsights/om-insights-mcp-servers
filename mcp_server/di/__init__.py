# mcp_server/di/__init__.py
"""Dependency injection composition roots for MCP Server."""

from mcp_server.config.loader import load_config
from mcp_server.config.settings import load_settings
from mcp_server.di.executor_container import ExecutorContainer

__all__ = ["ExecutorContainer", "load_config", "load_settings"]
