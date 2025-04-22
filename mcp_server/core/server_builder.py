# mcp_server/server_builder.py

from fastapi import FastAPI
from fastapi_mcp import FastApiMCP

from mcp_server.core.tool_loader import load_tool_routers


# This builds the MCP layer and mounts all tools
def build_mcp_server(app: FastAPI) -> None:
    """
    Builds the MCP tool server on top of the provided FastAPI app.
    Loads and registers all tool routers with FastApiMCP for LangChain compatibility.
    """
    # Initialize FastApiMCP wrapper
    mcp = FastApiMCP(
        fastapi=app,
        base_url="http://localhost:8888",   # Replace with env var in real prod
        include_tags=["tools"],             # Only expose tool-tagged routes
        describe_all_responses=True,
        describe_full_response_schema=True
    )

    # Load all routers dynamically from tools/ folder
    routers = load_tool_routers()

    # Mount all routers and register their tools with MCP
    for router in routers:
        mcp.mount(router)

    # Optionally log tool info
    print("🔧 MCP Tools Registered:")
    for tool in mcp.tools:
        print(f"✅ {tool.name} -> {tool.endpoint}")

    return