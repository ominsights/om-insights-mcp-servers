"""
MCP Server Factory
==================

Creates and configures the MCP server instance.
Handles lifespan management and dependency initialization.

Usage:
    from mcp_server.server import create_mcp_server
    
    mcp = create_mcp_server()
    mcp.run(transport="sse")
"""

from contextlib import asynccontextmanager
from typing import Optional

from mcp.server.fastmcp import FastMCP

from mcp_server.infrastructure.database import MongoDB
from mcp_server.registry.tool_registry import ToolRegistry

# Singleton MCP instance
_mcp_instance: Optional[FastMCP] = None


@asynccontextmanager
async def server_lifespan(server: FastMCP):
    """
    Manage server startup and shutdown.
    
    Initializes:
    - MongoDB connection
    - Tool registry (MongoDB provider with file fallback)
    - Redis cache (if configured)
    """
    print("🚀 MCP Server Starting...")

    # Initialize database
    db = MongoDB.get_db()
    print("✅ Database connected")

    # Initialize tool registry with MongoDB provider
    # This uses the tool_layers collection we set up
    await ToolRegistry.initialize(
        mongodb_db=db,  # Use MongoDB for tool layers
        redis_client=None,  # Add Redis client here for caching in production
        logger=None
    )
    print(f"✅ Tool registry initialized (provider: {ToolRegistry.get_provider_type()})")

    try:
        yield {"db": db}
    finally:
        print("👋 MCP Server Shutting Down...")
        MongoDB.close()


def create_mcp_server(name: str = "Context Engine MCP Server", version: str = "3.2.0") -> FastMCP:
    """
    Create and configure the MCP server.
    
    Args:
        name: Server name
        version: Server version
    
    Returns:
        Configured FastMCP instance
    """
    global _mcp_instance

    if _mcp_instance is not None:
        return _mcp_instance

    _mcp_instance = FastMCP(name=name, version=version, lifespan=server_lifespan, json_response=True, )

    return _mcp_instance


def get_mcp_server() -> FastMCP:
    """
    Get the MCP server instance.
    
    Raises:
        RuntimeError: If server not created yet
    """
    if _mcp_instance is None:
        raise RuntimeError("MCP server not created. Call create_mcp_server() first.")
    return _mcp_instance
