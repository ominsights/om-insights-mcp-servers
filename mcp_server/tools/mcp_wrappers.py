"""
MCP Tool Wrappers
=================

Dynamically registers tools from MongoDB with MCP server.

Key features:
- Tools loaded from MongoDB, not hardcoded
- Business-based access control (domain + tier)
- Supports all 4 implementation types
- Passes business context to executors

Usage:
    from mcp_server.tools.mcp_wrappers import register_tools
    
    mcp = create_mcp_server()
    count = await register_tools(mcp, db)
"""

import inspect
import logging

from pydantic import Field

from mcp_server.executor.tool_executor import get_tool_executor
from mcp_server.models.tool import Tool

logger=logging.getLogger(__name__)


def _create_tool_wrapper(tool: Tool):
	"""
	Create an MCP-compatible wrapper for a tool.
	
	The wrapper:
	1. Extracts business context from kwargs
	2. Validates tier/domain access
	3. Delegates to tool executor
	4. Returns result
	"""
	
	async def wrapper(**kwargs):
		"""Dynamic tool wrapper."""
		# Extract business context (passed by Context Engine)
		business_id=kwargs.pop("_business_id", None)
		business_domain=kwargs.pop("_business_domain", "all")
		business_tier=kwargs.pop("_business_tier", "free")
		
		# Legacy user context (for backward compatibility)
		user_id=kwargs.pop("_user_id", "anonymous")
		user_tier=kwargs.pop("_user_tier", None)
		user_vertical=kwargs.pop("_user_vertical", None)
		
		# Use business context if available, fall back to user context
		effective_domain=business_domain or user_vertical or "all"
		effective_tier=business_tier or user_tier or "free"
		
		# Query context
		query_id=kwargs.pop("_query_id", None)
		session_id=kwargs.pop("_session_id", None)
		
		# Execute via tool executor
		try:
			executor=get_tool_executor()
			result=await executor.execute(tool_slug=tool.slug, business_id=business_id, user_id=user_id,
										  input_data=kwargs, business_domain=effective_domain,
										  business_tier=effective_tier, query_id=query_id, session_id=session_id)
			
			if result.success:
				return result.data
			else:
				return {"error": result.error}
		
		except Exception as e:
			logger.exception(f"Tool execution failed: {tool.slug}")
			return {"error": str(e)}
	
	# Set function metadata for MCP
	wrapper.__name__=tool.slug
	wrapper.__doc__=tool.description
	
	# Build annotations from input_schema
	annotations={"return": dict}
	input_schema=tool.input_schema
	properties=input_schema.get("properties", {})
	required=input_schema.get("required", [])
	
	# Build parameters
	params=[]
	for field_name, field_info in properties.items():
		field_type=_json_type_to_python(field_info.get("type", "string"))
		annotations[field_name]=field_type
		
		# Determine default
		if field_name in required:
			default=inspect.Parameter.empty
		else:
			default=field_info.get("default")
		
		# Create parameter
		param=inspect.Parameter(field_name, inspect.Parameter.KEYWORD_ONLY,
								default=Field(default=default if default!=inspect.Parameter.empty else ...,
											  description=field_info.get("description", "")), annotation=field_type)
		params.append(param)
	
	# Add hidden context parameters (business context)
	context_params=["_business_id", "_business_domain", "_business_tier", "_user_id", "_user_tier", "_user_vertical",
					"_query_id", "_session_id"]
	for hidden_param in context_params:
		params.append(inspect.Parameter(hidden_param, inspect.Parameter.KEYWORD_ONLY, default=None, annotation=str))
	
	wrapper.__annotations__=annotations
	wrapper.__signature__=inspect.Signature(params)
	
	return wrapper


def _json_type_to_python(json_type: str) -> type:
	"""Convert JSON Schema type to Python type."""
	type_map={"string": str, "integer": int, "number": float, "boolean": bool, "array": list, "object": dict}
	return type_map.get(json_type, str)


async def register_tools(mcp, db) -> int:
	"""
	Register all tools with MCP server.
	
	Args:
		mcp: FastMCP server instance
		db: MongoDB database
	
	Returns:
		Number of tools registered
	"""
	from mcp_server.registry.tool_registry import init_tool_registry
	
	# Initialize registry
	registry=init_tool_registry(db)
	
	# Get all enabled tools
	tools=await registry.get_all_tools(enabled_only=True)
	
	count=0
	for tool in tools:
		try:
			wrapper=_create_tool_wrapper(tool)
			mcp.tool()(wrapper)
			count+=1
			logger.info(f"Registered tool: {tool.slug} ({tool.implementation_type.value})")
		except Exception as e:
			logger.error(f"Failed to register tool {tool.slug}: {e}")
	
	# Register meta tools
	await _register_meta_tools(mcp, registry)
	count+=2  # get_available_tools and get_tool_info
	
	logger.info(f"Registered {count} tools with MCP server")
	return count


async def _register_meta_tools(mcp, registry):
	"""Register meta tools for tool discovery."""
	
	@mcp.tool()
	async def get_available_tools(_business_id: str = Field(default=None, description="Business ID"),
								  _business_domain: str = Field(default="all",
																description="Business domain (legal, ca)"),
								  _business_tier: str = Field(default="free",
															  description="Business tier (free, pro, enterprise)"),
								  category: str = Field(default=None, description="Filter by category")) -> dict:
		"""
		Get list of tools available for this business.
		Call this first to discover which tools you can use.
		"""
		tools=await registry.get_tools_for_business(business_id=_business_id or "anonymous", domain=_business_domain,
													tier=_business_tier, category=category)
		
		return {"business_id": _business_id, "domain": _business_domain, "tier": _business_tier,
				"available_tools": [t.to_ui_dict() for t in tools], "total_count": len(tools),
				"categories": list(set(t.category for t in tools))}
	
	@mcp.tool()
	async def get_tool_info(tool_slug: str = Field(description="Tool slug to get info for"),
							_business_id: str = Field(default=None, description="Business ID"),
							_business_domain: str = Field(default="all", description="Business domain"),
							_business_tier: str = Field(default="free", description="Business tier")) -> dict:
		"""
		Get detailed information about a specific tool.
		"""
		tool=await registry.get_tool(tool_slug)
		
		if not tool:
			return {"error": f"Tool not found: {tool_slug}"}
		
		# Check tier access
		if not tool.is_available_for_tier(_business_tier):
			return {"error": f"Tool '{tool.name}' requires {tool.tier} tier", "upgrade_required": True,
					"required_tier": tool.tier, "current_tier": _business_tier}
		
		# Check domain access
		if not tool.is_available_for_vertical(_business_domain):
			return {"error": f"Tool '{tool.name}' is not available for {_business_domain} domain",
					"tool_vertical": tool.vertical, "business_domain": _business_domain}
		
		return {"tool_id": tool.tool_id, "name": tool.name, "slug": tool.slug, "description": tool.description,
				"short_description": tool.short_description, "category": tool.category, "tier": tool.tier,
				"vertical": tool.vertical, "input_schema": tool.input_schema, "tags": tool.tags,
				"is_featured": tool.is_featured, "icon": tool.icon}