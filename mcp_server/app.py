# mcp_server/app.py

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager

from mcp_server.core.server_builder import build_mcp_server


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

# Local Dev Runner
if __name__ == "__main__":
    import os
    import uvicorn

    print("🚀 Starting local dev server (single run mode)")
    uvicorn.run("mcp_server.app:app", host="0.0.0.0", port=8888, reload=False)