"""
Access Control Middleware
=========================

Tool access validation for multi-tenant MCP server.
Provides decorator and utility functions for checking tool permissions.

Usage:
    from mcp_server.middleware import require_tool_access, check_tool_access
    
    # As decorator
    @require_tool_access
    async def my_tool(business_id: str, ...):
        ...
    
    # Manual check
    is_allowed, error = await check_tool_access(business_id, "tool_name")
"""

import functools
from typing import Optional, Tuple, Callable, Any

from mcp_server.registry.business_registry import BusinessRegistry
from mcp_server.registry.tool_registry import ToolRegistry


class AccessDeniedError(Exception):
    """Raised when tool access is denied"""

    def __init__(self, message: str, business_id: str, tool_name: str):
        self.message = message
        self.business_id = business_id
        self.tool_name = tool_name
        super().__init__(message)


async def check_tool_access(business_id: str, tool_name: str) -> Tuple[bool, Optional[str]]:
    """
    Check if a tool is enabled for a business.
    
    Args:
        business_id: Business identifier
        tool_name: Tool name to check
    
    Returns:
        (is_enabled, error_message)
    """
    # Get business config
    business = BusinessRegistry.get_business(business_id)
    if not business:
        return False, f"Business not found: {business_id}"

    if not business.is_active:
        return False, f"Business is inactive: {business_id}"

    # Get enabled tools for this business
    enabled_tools = await ToolRegistry.get_enabled_tools(business_id=business_id, domain=business.domain,
        subdomain=business.subdomain, custom_tools=business.custom_tools, disabled_tools=business.disabled_tools)

    if tool_name not in enabled_tools:
        return False, f"Tool '{tool_name}' is not enabled for this business"

    return True, None


def require_tool_access(func: Callable) -> Callable:
    """
    Decorator to enforce tool access control.
    
    The decorated function MUST have:
    - 'business_id' as first argument or keyword argument
    - Function name matching the tool name (or use tool_name attribute)
    
    Usage:
        @require_tool_access
        async def search_menu(business_id: str, category: str = None):
            ...
    """

    @functools.wraps(func)
    async def wrapper(*args, **kwargs) -> Any:
        # Extract business_id from args or kwargs
        business_id = kwargs.get('business_id')
        if business_id is None and args:
            business_id = args[0]

        if not business_id:
            return {"error": "business_id is required"}

        # Get tool name from function or attribute
        tool_name = getattr(func, 'tool_name', func.__name__)

        # Check access
        is_allowed, error = await check_tool_access(business_id, tool_name)

        if not is_allowed:
            return {"error": error, "tool": tool_name, "business_id": business_id}

        # Execute the actual function
        return await func(*args, **kwargs)

    return wrapper


def tool_access_response(error: str, tool_name: str, business_id: str) -> dict:
    """Create standardized access denied response"""
    return {"error": error, "tool": tool_name, "business_id": business_id,
        "hint": "Call get_available_tools to see which tools are enabled for this business"}
