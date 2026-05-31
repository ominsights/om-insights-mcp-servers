# mcp_server/tools/tool_gateway.py
"""
Tool Gateway
============

MCP gateway for tool discovery and execution.

This module exposes exactly TWO tools to MCP clients:
1. get_available_tools - Returns filtered tool catalog based on business context
2. execute_tool - Executes any tool with access control validation

Design Principles:
- Single source of truth: All filtering logic lives here, not in clients
- Business-centric: Filters by domain (vertical) and subscription tier
- Clean protocol: Clients only need to know these two tools
- Access control: Tier and domain checks happen HERE (single point)

Usage:
    from mcp_server.tools.tool_gateway import register_tool_gateway
    
    mcp = create_mcp_server()
    count = await register_tool_gateway(mcp, db)
"""

from typing import Any, Dict, Optional

from pydantic import Field

from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.tool-gateway")

# Guard: only register tools once (FastMCP rejects duplicate meta-tools on repeated lifespan cycles)
_gateway_registered=False


async def register_tool_gateway(mcp, db) -> int:
	"""
	Register the tool gateway with MCP server.
	
	Registers two meta-tools:
	1. get_available_tools - Tool discovery with business filtering
	2. execute_tool - Universal tool executor with access control
	
		IMPORTANT: Only registers on the FIRST call. Subsequent calls (from lifespan
		re-running on transport reconnects) are no-ops. The tool functions use
	runtime registry getters so they always
	reference the CURRENT singleton instances, not stale closure captures.
	
	Args:
		mcp: FastMCP server instance
		db: MongoDB database
	
	Returns:
		Number of tools registered (2 on first call, 0 on subsequent)
	"""
	global _gateway_registered
	
	if _gateway_registered:
		logger.info("Tool gateway already registered, skipping")
		return 0
	
	@mcp.tool()
	async def get_available_tools(domain: str = Field(default="all",
													  description="Business domain: legal, ca, consulting, healthcare, or all"),
								  tier: str = Field(default="free",
													description="Subscription tier: free, pro, or enterprise"),
								  category: Optional[str] = Field(default=None,
																  description="Filter by category: search, analysis, generation, lookup"),
								  business_id: Optional[str] = Field(default=None,
																	 description="Business identifier for analytics")) -> \
			Dict[str, Any]:
		"""
		Get available tools for a business based on domain and subscription tier.
		
		Returns tool definitions with input schemas for LLM tool binding.
		Call this first to discover which tools the business can use.
		
		Example:
			get_available_tools(domain="legal", tier="pro")
			→ Returns 7 tools: document_search, precedent_finder, etc.
		"""
		# FastMCP registers this closure once; resolve current runtime services at call time.
		from mcp_server.bootstrap.runtime_registry import get_tool_catalog
		catalog=get_tool_catalog()
		
		tools=await catalog.get_tools_for_business(business_id=business_id or "anonymous", domain=domain, tier=tier,
												  category=category)
		
		# Build tool definitions for LLM binding (include selection guidance)
		tool_definitions=[{"name": tool.slug, "description": tool.description, "input_schema": tool.input_schema,
			"category": tool.category, "tier": tool.tier, "vertical": tool.vertical, "tags": tool.tags,
			"implementation_type": tool.implementation_type.value,
			"output_schema": tool.output_schema, "input_contract": tool.input_contract,
			"provides": tool.provides, "requires": tool.requires, "output_artifacts": tool.output_artifacts,
			"timeout_class": tool.timeout_class, "side_effect": tool.side_effect,
			"contract_role": getattr(tool, "contract_role", "producer"),
			"selection_visibility": getattr(tool, "selection_visibility", "auto_selectable"),
			# LLM selection guidance (if available)
			**({"usage_examples": tool.usage_examples} if getattr(tool, 'usage_examples', None) else {}),
			**({"selection_hint": tool.selection_hint} if getattr(tool, 'selection_hint', None) else {}),
			**({"similar_tools_note": tool.similar_tools_note} if getattr(tool, 'similar_tools_note', None) else {}),
			**({"output_format_hint": tool.output_format_hint} if getattr(tool, 'output_format_hint', None) and tool.output_format_hint != "auto" else {}),
			**({"success_criteria": tool.success_criteria} if getattr(tool, 'success_criteria', None) else {}), }
			for tool in tools]
		
		logger.info("Tool discovery complete", business_id=business_id, domain=domain, tier=tier,
					tool_count=len(tool_definitions), tool_names=[t["name"] for t in tool_definitions])
		
		return {"tools": tool_definitions, "count": len(tool_definitions),
				"context": {"domain": domain, "tier": tier, "category": category}}
	
	@mcp.tool()
	async def execute_tool(tool_name: str = Field(description="Tool name (slug) to execute"),
						   arguments: Dict[str, Any] = Field(default_factory=dict,
															 description="Tool arguments as key-value pairs"),
						   domain: str = Field(default="all", description="Business domain for access control"),
						   tier: str = Field(default="free", description="Subscription tier for access control"),
						   business_id: Optional[str] = Field(default=None, description="Business identifier"),
						   session_id: Optional[str] = Field(default=None,
															 description="Session identifier for context"),
						   query_id: Optional[str] = Field(default=None, description="Query identifier for tracing"),
						   trace_id: Optional[str] = Field(default=None,
														   description="Trace ID for cross-service log correlation"),
						   idempotency_key: Optional[str] = Field(default=None,
																  description="Client-generated retry correlation key")) -> \
			Dict[str, Any]:
		"""
		Execute a tool with access control validation.
		
		All tool executions go through this gateway. Access is validated
		against the business's domain and subscription tier.
		
		Example:
			execute_tool(
				tool_name="document_search",
				arguments={"query": "limitation period", "max_results": 5},
				domain="legal",
				tier="pro",
				business_id="kumar_law_001"
			)
		"""
		# FastMCP registers this closure once; resolve current runtime services at call time.
		from mcp_server.bootstrap.runtime_registry import get_tool_catalog, get_tool_executor
		catalog=get_tool_catalog()

		# Get tool definition for access control
		tool=await catalog.get_tool(tool_name, business_id=business_id)

		if not tool:
			logger.warning("Tool not found", tool_name=tool_name, business_id=business_id)
			return {"success": False, "error": f"Tool not found: {tool_name}", "error_code": "TOOL_NOT_FOUND"}
		
		if not tool.enabled:
			logger.warning("Tool disabled", tool_name=tool_name, business_id=business_id)
			return {"success": False, "error": f"Tool is currently disabled: {tool_name}",
					"error_code": "TOOL_DISABLED"}
		
		# Access control: tier check (SINGLE POINT)
		if not tool.is_available_for_tier(tier):
			logger.info("Tool access denied - tier", tool_name=tool_name, required_tier=tool.tier, business_tier=tier,
						business_id=business_id)
			return {"success": False, "error": f"Tool '{tool.name}' requires {tool.tier} subscription",
					"error_code": "UPGRADE_REQUIRED", "required_tier": tool.tier, "current_tier": tier}
		
		# Access control: domain check (SINGLE POINT)
		if not tool.is_available_for_vertical(domain):
			logger.info("Tool access denied - domain", tool_name=tool_name, tool_domain=tool.vertical,
						business_domain=domain, business_id=business_id)
			return {"success": False, "error": f"Tool '{tool.name}' is not available for {domain} domain",
					"error_code": "DOMAIN_MISMATCH", "tool_domain": tool.vertical, "business_domain": domain}
		
		# Execute tool (no access control in executor - already validated)
		try:
			executor=get_tool_executor()
			result=await executor.execute(tool_slug=tool_name, business_id=business_id, input_data=arguments,
										  query_id=query_id, session_id=session_id, domain=domain,
										  trace_id=trace_id, idempotency_key=idempotency_key)
			
			payload = {"success": result.success, "data": result.data if result.success else None,
					   "error": result.error if not result.success else None,
					   "error_code": result.error_code if not result.success else None, "latency_ms": result.latency_ms,
					   "tokens_used": result.tokens_used}
			if not result.success and result.error_details:
				payload["error_details"] = result.error_details
			return payload
		
		except Exception as e:
			logger.error("Tool execution error", tool_name=tool_name, business_id=business_id, error=str(e))
			return {"success": False, "error": str(e), "error_code": "EXECUTION_ERROR"}
	
	_gateway_registered=True
	logger.info("Tool gateway registered", tools=["get_available_tools", "execute_tool"])
	return 2
