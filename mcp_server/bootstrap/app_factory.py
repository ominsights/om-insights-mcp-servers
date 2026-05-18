"""FastMCP app construction and route registration."""

from mcp.server.fastmcp import FastMCP

from mcp_server.bootstrap.lifespan import server_lifespan
from mcp_server.bootstrap.state import runtime_state


def create_mcp_server(name: str = "OmInsights MCP Server", port: int = 8001, host: str = "0.0.0.0") -> FastMCP:
	"""Create and configure the MCP server."""
	if runtime_state.mcp_instance is not None:
		return runtime_state.mcp_instance

	runtime_state.mcp_instance = FastMCP(
		name=name,
		host=host,
		port=port,
		lifespan=server_lifespan,
		json_response=True,
	)

	from mcp_server.api.internal_routes import invalidate_tool_catalog_cache, health_check, ping

	runtime_state.mcp_instance.custom_route("/internal/cache/invalidate-tools", methods=["POST"])(
		invalidate_tool_catalog_cache
	)
	runtime_state.mcp_instance.custom_route("/health", methods=["GET"])(health_check)
	runtime_state.mcp_instance.custom_route("/ping", methods=["GET"])(ping)
	return runtime_state.mcp_instance
