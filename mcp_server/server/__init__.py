"""
MCP Server Module
=================

Server setup and configuration.
"""

from mcp_server.server.mcp_server import create_mcp_server, get_mcp_server
from mcp_server.server.tool_router import ToolRouter

__all__ = [
    "create_mcp_server",
    "get_mcp_server",
    "ToolRouter",
]
