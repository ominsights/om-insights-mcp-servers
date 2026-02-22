# mcp_server/tools/__init__.py
"""
Tools Module
============

Tool gateway for MCP server.

The gateway exposes exactly TWO tools to MCP clients:
1. get_available_tools - Tool discovery with business filtering
2. execute_tool - Universal tool executor with access control

All tool definitions are stored in MongoDB (tools collection).
Tool execution is handled by the executor module.
"""

from mcp_server.tools.tool_gateway import register_tool_gateway

__all__ = ["register_tool_gateway"]
