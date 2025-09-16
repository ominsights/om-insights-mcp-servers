# mcp_server/app.py

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from fastapi.responses import HTMLResponse
from fastmcp import FastMCP


from mcp_server.core.server_builder import build_mcp_server
from tool_registry_ui import tool_registry_html

#TODO :
# Define lifespan context manager (replaces on_event)
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup logic
    print("🚀 MCP Server Started. All tools registered successfully.")
    yield
    # Shutdown logic (if needed)

# Initialize FastAPI app with lifespan
app = FastAPI(
    title="OmniInsights MCP Server",
    description="MCP Tool Server for Sales Intelligence, exposed via FastApiMCP",
    version="1.0.0",
    lifespan=lifespan
)


#TODO : Check security config and authentication
#TODO : Create Docker Image

# Enable CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Replace with specific domain in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register tools and routers via builder (only once!)
build_mcp_server(app)
mcp = FastMCP.from_fastapi(app=app)
@app.get("/tool_registry", response_class=HTMLResponse, tags=["internal"])
def tool_registry(request: Request):
    return tool_registry_html(request)



# Local Dev Runner
if __name__ == "__main__":
    import os
    import uvicorn

    print("🚀 Starting local dev server (single run mode)")
    #uvicorn.run("mcp_server.app:app", host="0.0.0.0", port=8002, reload=True)
    #mcp.run()
    mcp.run(transport="http", host="0.0.0.0", port=8002)
