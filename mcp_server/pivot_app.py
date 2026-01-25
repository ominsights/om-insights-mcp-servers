"""
Pivot MCP Server Entry Point
============================

Entry point for the pivoted MCP server.
Uses MongoDB-based tool registry and new executor system.

For local development:
    python -m mcp_server.pivot_app --transport sse --port 8001

For ECS deployment:
    python -m mcp_server.pivot_app --transport sse

Environment variables:
    MCP_TRANSPORT: sse, stdio, or streamable-http (default: sse)
    MCP_PORT: Port number (default: 8001)
    MONGODB_URI: MongoDB connection string
    MONGODB_DATABASE: Database name (default: ominsights)
"""

import argparse
import asyncio
import logging
import os
from contextlib import asynccontextmanager

from mcp.server.fastmcp import FastMCP
from motor.motor_asyncio import AsyncIOMotorClient

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Global instances
_mcp_instance = None
_db_client = None
_db = None


def get_mongodb_uri() -> str:
    """Get MongoDB URI from environment."""
    return os.getenv(
        "MONGODB_URI",
        "mongodb://localhost:27017"
    )


def get_database_name() -> str:
    """Get database name from environment."""
    return os.getenv("MONGODB_DATABASE", "ominsights")


@asynccontextmanager
async def server_lifespan(server: FastMCP):
    """
    Manage server startup and shutdown.
    
    Initializes:
    - MongoDB connection (async)
    - Tool registry (from MongoDB)
    - Tool executor with all executors
    """
    global _db_client, _db
    
    logger.info("🚀 Pivot MCP Server Starting...")
    
    # 1. Connect to MongoDB
    mongodb_uri = get_mongodb_uri()
    database_name = get_database_name()
    
    logger.info(f"Connecting to MongoDB: {mongodb_uri}")
    _db_client = AsyncIOMotorClient(mongodb_uri)
    _db = _db_client[database_name]
    
    # Test connection
    try:
        await _db_client.admin.command("ping")
        logger.info("✅ MongoDB connected")
    except Exception as e:
        logger.error(f"❌ MongoDB connection failed: {e}")
        raise
    
    # 2. Initialize tool registry
    from mcp_server.registry.pivot.tool_registry import init_tool_registry
    registry = init_tool_registry(_db)
    logger.info("✅ Tool registry initialized")
    
    # 3. Initialize executors
    from mcp_server.executor.tool_executor import init_tool_executor
    from mcp_server.executor.template_executor import TemplateExecutor
    from mcp_server.executor.native_executor import NativeExecutor
    
    template_executor = TemplateExecutor()
    native_executor = NativeExecutor(db=_db)
    
    executor = init_tool_executor(
        db=_db,
        native_executor=native_executor,
        template_executor=template_executor
    )
    logger.info("✅ Tool executor initialized")
    
    # 4. Register tools with MCP
    from mcp_server.tools.pivot_wrappers import register_pivot_tools
    tool_count = await register_pivot_tools(server, _db)
    logger.info(f"✅ Registered {tool_count} tools")
    
    try:
        yield {"db": _db, "registry": registry, "executor": executor}
    finally:
        logger.info("👋 Pivot MCP Server Shutting Down...")
        if _db_client:
            _db_client.close()


def create_pivot_mcp_server(
    name: str = "OmInsights MCP Server",
    version: str = "2.0.0"
) -> FastMCP:
    """
    Create and configure the pivot MCP server.
    
    Args:
        name: Server name
        version: Server version
    
    Returns:
        Configured FastMCP instance
    """
    global _mcp_instance
    
    if _mcp_instance is not None:
        return _mcp_instance
    
    _mcp_instance = FastMCP(
        name=name,
        version=version,
        lifespan=server_lifespan,
        json_response=True
    )
    
    return _mcp_instance


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description="OmInsights Pivot MCP Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse", "streamable-http"],
        default=os.getenv("MCP_TRANSPORT", "sse"),
        help="Transport type (default: sse)"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.getenv("MCP_PORT", "8001")),
        help="Port number (default: 8001)"
    )
    
    args = parser.parse_args()
    
    # Create server
    mcp = create_pivot_mcp_server()
    
    # Print startup info
    print(f"\n{'=' * 60}")
    print(f"  OmInsights MCP Server v2.0.0 (Pivot)")
    print(f"  Transport: {args.transport}")
    print(f"  Port: {args.port}")
    print(f"  Database: {get_database_name()}")
    if args.transport == "sse":
        print(f"  MCP URL: http://0.0.0.0:{args.port}/sse")
    elif args.transport == "streamable-http":
        print(f"  MCP URL: http://0.0.0.0:{args.port}/mcp")
    print(f"{'=' * 60}\n")
    
    # Run server
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
