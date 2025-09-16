# mcp_server/server_builder.py

from fastapi import FastAPI
from fastapi_mcp import FastApiMCP
from fastapi.routing import APIRoute
from fastmcp import FastMCP

from mcp_server.core.tool_loader import load_tool_routers
from mcp_server.core.tool_registry import TOOL_TAGS


# This builds the MCP layer and mounts all tools
def build_mcp_server(app: FastAPI) -> None:
    """
    Builds the MCP tool server on top of the provided FastAPI app.
    Loads and registers all tool routers with FastApiMCP for LangChain compatibility.
    """
    #TODO: Only expose required tools
    # TODO: Add Auth for Mcp

    #Load all routers (only once)
    app = load_tool_routers(app)


    #  Initialize FastApiMCP
    # mcp = FastApiMCP(
    #     fastapi=app,
    #     description="OmniInsights Tool Server",
    #     describe_all_responses=True,
    #     describe_full_response_schema=True,
    #     include_tags=list(TOOL_TAGS.keys())
    # )
    #
    # # Mount all routers and register their tools with MCP
    # mcp.mount(app)

    # Optionally log tool info
    print("🔧 MCP Tools Registered:")

    print("🔧 MCP Tools Registered (from FastAPI routes):")
    for route in app.routes:
        if isinstance(route, APIRoute):
            # operation_id becomes the MCP tool name
            print(f"✅ {route.operation_id} -> {route.path} [{','.join(route.tags or [])}]")