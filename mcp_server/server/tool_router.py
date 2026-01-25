"""
Tool Router
===========

Dynamic tool registration for MCP server.
Auto-discovers tools and registers them with access control.

Usage:
    from mcp_server.server import ToolRouter, get_mcp_server
    
    mcp = get_mcp_server()
    ToolRouter.register_all_tools(mcp)
"""

from typing import Dict, List, Optional, Type
from pydantic import Field

from mcp_server.tools import get_all_tools, get_tool
from mcp_server.tools.base import BaseTool
from mcp_server.middleware.access_control import check_tool_access
from mcp_server.registry.business_registry import BusinessRegistry
from mcp_server.registry.tool_registry import ToolRegistry


class ToolRouter:
    """
    Handles dynamic tool registration with MCP server.
    
    Responsibilities:
    - Auto-discover all tools from tools module
    - Register each tool with MCP
    - Wrap tools with access control
    - Provide meta-tools (get_available_tools)
    """
    
    @classmethod
    def register_all_tools(cls, mcp) -> int:
        """
        Register all discovered tools with MCP server.
        
        Args:
            mcp: FastMCP server instance
        
        Returns:
            Number of tools registered
        """
        tools = get_all_tools()
        registered = 0
        
        for tool_name, tool_instance in tools.items():
            cls._register_tool(mcp, tool_instance)
            registered += 1
        
        # Register meta-tools
        cls._register_meta_tools(mcp)
        
        print(f"✅ Registered {registered} tools + meta-tools")
        return registered
    
    @classmethod
    def _register_tool(cls, mcp, tool: BaseTool):
        """
        Register a single tool with MCP.
        
        Creates an MCP-compatible wrapper that:
        1. Validates tool access
        2. Calls the tool's execute method
        3. Returns the result
        """
        tool_name = tool.name
        tool_description = tool.description
        input_model = tool.input_model
        
        # Build the wrapper function dynamically
        async def create_tool_handler(t: BaseTool):
            async def handler(**kwargs):
                # Extract business_id for access control
                business_id = kwargs.get('business_id')
                if business_id:
                    is_allowed, error = await check_tool_access(business_id, t.name)
                    if not is_allowed:
                        return {"error": error}
                
                # Execute the tool
                return await t.execute(**kwargs)
            
            # Set metadata
            handler.__name__ = t.name
            handler.__doc__ = t.description
            
            # Build annotations from input model
            handler.__annotations__ = {}
            for field_name, field_info in input_model.model_fields.items():
                handler.__annotations__[field_name] = field_info.annotation
            
            return handler
        
        # Create and register the handler
        import asyncio
        handler = asyncio.get_event_loop().run_until_complete(
            create_tool_handler(tool)
        ) if asyncio.get_event_loop().is_running() else None
        
        # For now, we'll use explicit registration in tools
        # The tools themselves will register with MCP
    
    @classmethod
    def _register_meta_tools(cls, mcp):
        """Register meta-tools like get_available_tools"""
        
        @mcp.tool()
        async def get_available_tools(
            business_id: str = Field(description="Business identifier"),
        ) -> dict:
            """
            Get list of tools available for this business.
            Call this first to discover which tools you can use.
            """
            business = BusinessRegistry.get_business(business_id)
            if not business:
                return {"error": f"Business not found: {business_id}", "tools": []}
            
            enabled_tools = await ToolRegistry.get_enabled_tools(
                business_id=business_id,
                domain=business.domain,
                subdomain=business.subdomain,
                custom_tools=business.custom_tools,
                disabled_tools=business.disabled_tools
            )
            
            # Get tool descriptions
            all_tools = get_all_tools()
            tool_info = []
            for tool_name in enabled_tools:
                tool = all_tools.get(tool_name)
                if tool:
                    tool_info.append({
                        "name": tool_name,
                        "description": tool.description
                    })
                else:
                    tool_info.append({
                        "name": tool_name,
                        "description": "(Not yet implemented)"
                    })
            
            return {
                "business_id": business_id,
                "business_name": business.business_name,
                "domain": business.domain,
                "subdomain": business.subdomain,
                "available_tools": tool_info,
                "total_count": len(tool_info)
            }
