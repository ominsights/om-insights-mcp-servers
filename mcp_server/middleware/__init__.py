"""
Middleware Layer
================

Request processing middleware for MCP server.
"""

from mcp_server.middleware.access_control import (
    check_tool_access,
    require_tool_access,
    AccessDeniedError,
)

__all__ = [
    "check_tool_access",
    "require_tool_access",
    "AccessDeniedError",
]
