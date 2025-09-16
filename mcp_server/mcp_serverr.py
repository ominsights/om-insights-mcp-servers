# mcp_server.py
from fastmcp import FastMCP
from fastapi import FastAPI
import uvicorn
from mcp_server.core.server_builder import build_mcp_server
from mcp_server.core.tool_loader import load_tool_routers

# Create FastAPI app
app = FastAPI(title="OmniInsights MCP Server")
load_tool_routers(app)

# Convert FastAPI -> MCP
mcp = FastMCP.from_fastapi(app, name="OmniInsights MCP")

if __name__ == "__main__":
    import os
    mode = os.getenv("MCP_MODE", "http")

    if mode == "stdio":
        # Run as MCP server over stdio (for editor/agent clients)
        mcp.run()
    else:
        # Run normal FastAPI + expose HTTP MCP at /mcp
        http_app = mcp.http_app(path="/mcp")
        app.mount("/mcp", http_app)

        uvicorn.run("mcp_server:app", host="0.0.0.0", port=8002, reload=True)
