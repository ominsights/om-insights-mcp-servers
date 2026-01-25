"""
Pivot MCP Tool Wrappers
=======================

Dynamically registers tools from MongoDB with MCP server.

Key differences from old wrappers:
- Tools loaded from MongoDB, not hardcoded
- User-based access control (tier), not business-based
- Supports all 4 implementation types
- Uses new executor system

Usage:
    from mcp_server.tools.pivot_wrappers import register_pivot_tools
    
    mcp = create_mcp_server()
    count = await register_pivot_tools(mcp, db)
"""

import inspect
import logging
from typing import Any, Dict, List

from pydantic import Field

from mcp_server.models.tool import Tool
from mcp_server.registry.pivot.tool_registry import get_tool_registry
from mcp_server.executor.tool_executor import get_tool_executor

logger = logging.getLogger(__name__)


def _create_pivot_wrapper(tool: Tool):
    """
    Create an MCP-compatible wrapper for a pivot tool.
    
    The wrapper:
    1. Extracts user context from kwargs
    2. Validates tier access
    3. Delegates to tool executor
    4. Returns result
    """
    
    async def wrapper(**kwargs):
        """Dynamic tool wrapper."""
        # Extract user context (passed by Context Engine)
        user_id = kwargs.pop("_user_id", "anonymous")
        user_tier = kwargs.pop("_user_tier", "free")
        user_vertical = kwargs.pop("_user_vertical", "all")
        query_id = kwargs.pop("_query_id", None)
        session_id = kwargs.pop("_session_id", None)
        
        # Execute via tool executor
        try:
            executor = get_tool_executor()
            result = await executor.execute(
                tool_slug=tool.slug,
                user_id=user_id,
                input_data=kwargs,
                user_tier=user_tier,
                user_vertical=user_vertical,
                query_id=query_id,
                session_id=session_id
            )
            
            if result.success:
                return result.data
            else:
                return {"error": result.error}
                
        except Exception as e:
            logger.exception(f"Tool execution failed: {tool.slug}")
            return {"error": str(e)}
    
    # Set function metadata for MCP
    wrapper.__name__ = tool.slug
    wrapper.__doc__ = tool.description
    
    # Build annotations from input_schema
    annotations = {"return": dict}
    input_schema = tool.input_schema
    properties = input_schema.get("properties", {})
    required = input_schema.get("required", [])
    
    # Build parameters
    params = []
    for field_name, field_info in properties.items():
        field_type = _json_type_to_python(field_info.get("type", "string"))
        annotations[field_name] = field_type
        
        # Determine default
        if field_name in required:
            default = inspect.Parameter.empty
        else:
            default = field_info.get("default")
        
        # Create parameter
        param = inspect.Parameter(
            field_name,
            inspect.Parameter.KEYWORD_ONLY,
            default=Field(
                default=default if default != inspect.Parameter.empty else ...,
                description=field_info.get("description", "")
            ),
            annotation=field_type
        )
        params.append(param)
    
    # Add hidden user context parameters
    for hidden_param in ["_user_id", "_user_tier", "_user_vertical", "_query_id", "_session_id"]:
        params.append(inspect.Parameter(
            hidden_param,
            inspect.Parameter.KEYWORD_ONLY,
            default=None,
            annotation=str
        ))
    
    wrapper.__annotations__ = annotations
    wrapper.__signature__ = inspect.Signature(params)
    
    return wrapper


def _json_type_to_python(json_type: str) -> type:
    """Convert JSON Schema type to Python type."""
    type_map = {
        "string": str,
        "integer": int,
        "number": float,
        "boolean": bool,
        "array": list,
        "object": dict
    }
    return type_map.get(json_type, str)


async def register_pivot_tools(mcp, db) -> int:
    """
    Register all pivot tools with MCP server.
    
    Args:
        mcp: FastMCP server instance
        db: MongoDB database
    
    Returns:
        Number of tools registered
    """
    from mcp_server.registry.pivot.tool_registry import init_tool_registry
    
    # Initialize registry
    registry = init_tool_registry(db)
    
    # Get all enabled tools
    tools = await registry.get_all_tools(enabled_only=True)
    
    count = 0
    for tool in tools:
        try:
            wrapper = _create_pivot_wrapper(tool)
            mcp.tool()(wrapper)
            count += 1
            logger.info(f"Registered tool: {tool.slug} ({tool.implementation_type.value})")
        except Exception as e:
            logger.error(f"Failed to register tool {tool.slug}: {e}")
    
    # Register meta tools
    await _register_meta_tools(mcp, registry)
    count += 2  # get_available_tools and get_tool_info
    
    return count


async def _register_meta_tools(mcp, registry):
    """Register meta tools for tool discovery."""
    
    @mcp.tool()
    async def get_available_tools(
        _user_id: str = Field(default="anonymous", description="User ID"),
        _user_tier: str = Field(default="free", description="User tier"),
        _user_vertical: str = Field(default="all", description="User vertical"),
        category: str = Field(default=None, description="Filter by category")
    ) -> dict:
        """
        Get list of tools available for this user.
        Call this first to discover which tools you can use.
        """
        tools = await registry.get_tools_for_user(
            user_id=_user_id,
            vertical=_user_vertical,
            tier=_user_tier,
            category=category
        )
        
        return {
            "user_id": _user_id,
            "tier": _user_tier,
            "vertical": _user_vertical,
            "available_tools": [t.to_ui_dict() for t in tools],
            "total_count": len(tools)
        }
    
    @mcp.tool()
    async def get_tool_info(
        tool_slug: str = Field(description="Tool slug to get info for"),
        _user_id: str = Field(default="anonymous", description="User ID"),
        _user_tier: str = Field(default="free", description="User tier")
    ) -> dict:
        """
        Get detailed information about a specific tool.
        """
        tool = await registry.get_tool(tool_slug)
        
        if not tool:
            return {"error": f"Tool not found: {tool_slug}"}
        
        # Check access
        if not tool.is_available_for_tier(_user_tier):
            return {
                "error": f"Tool '{tool.name}' requires {tool.tier} tier",
                "upgrade_required": True,
                "required_tier": tool.tier
            }
        
        return {
            "tool_id": tool.tool_id,
            "name": tool.name,
            "slug": tool.slug,
            "description": tool.description,
            "category": tool.category,
            "tier": tool.tier,
            "vertical": tool.vertical,
            "input_schema": tool.input_schema,
            "tags": tool.tags,
            "is_featured": tool.is_featured
        }
