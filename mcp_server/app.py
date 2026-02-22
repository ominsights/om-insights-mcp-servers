# mcp_server/app.py
"""
OmInsights MCP Server Entry Point
=================================

Production-ready MCP server with DI container integration.

For local development:
    python -m mcp_server.app --transport sse --port 8001

For ECS deployment:
    python -m mcp_server.app --transport sse

Environment variables:
    MCP_TRANSPORT: sse, stdio, or streamable-http (default: sse)
    MCP_PORT: Port number (default: 8001)
    MONGODB_URI: MongoDB connection string
    MONGODB_DATABASE: Database name (default: ominsights)
    AWS_REGION: AWS region for Bedrock (default: us-east-1)
"""

import argparse
import os
from contextlib import asynccontextmanager

from dependency_injector import providers
from mcp.server.fastmcp import FastMCP
from motor.motor_asyncio import AsyncIOMotorClient

from mcp_server.di import ExecutorContainer, DEFAULT_CONFIG
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.app")

# Global instances
_mcp_instance=None
_db_client=None
_db=None
_container=None


def get_mongodb_uri() -> str:
	"""Get MongoDB URI from environment."""
	return os.getenv("MONGODB_URI", "mongodb://localhost:27017")


def get_database_name() -> str:
	"""Get database name from environment."""
	return os.getenv("MONGODB_DATABASE", "ominsights")


def get_aws_region() -> str:
	"""Get AWS region from environment."""
	return os.getenv("AWS_REGION", "us-east-1")


@asynccontextmanager
async def server_lifespan(server: FastMCP):
	"""
	Manage server startup and shutdown.
	
	Initializes:
	- MongoDB connection (async)
	- DI Container with all executors
	- Tool registry (from MongoDB)
	- Tool gateway
	"""
	global _db_client, _db, _container
	
	logger.info("MCP Server starting")
	
	# ═══════════════════════════════════════════════════════════════════════════
	# 1. Connect to MongoDB
	# ═══════════════════════════════════════════════════════════════════════════
	mongodb_uri=get_mongodb_uri()
	database_name=get_database_name()
	
	logger.info("Connecting to MongoDB", uri=mongodb_uri[:30] + "...")
	_db_client=AsyncIOMotorClient(mongodb_uri)
	_db=_db_client[database_name]
	
	try:
		await _db_client.admin.command("ping")
		logger.info("MongoDB connected", database=database_name)
	except Exception as e:
		logger.error("MongoDB connection failed", error=str(e))
		raise
	
	# ═══════════════════════════════════════════════════════════════════════════
	# 2. Initialize DI Container
	# ═══════════════════════════════════════════════════════════════════════════
	_container=ExecutorContainer()
	
	# Configure from environment + defaults
	config={**DEFAULT_CONFIG, "aws_region": get_aws_region(), }
	_container.config.from_dict(config)
	
	# Inject database dependency
	_container.db.override(providers.Object(_db))
	
	# Note: vector_store will be None until we integrate it
	# Handlers will use mock search until then
	
	logger.info("DI Container initialized", config_keys=list(config.keys()))
	
	# ═══════════════════════════════════════════════════════════════════════════
	# 3. Initialize Tool Registry
	# ═══════════════════════════════════════════════════════════════════════════
	from mcp_server.registry.tool_registry import init_tool_registry
	registry=init_tool_registry(_db)
	logger.info("Tool registry initialized")
	
	# ═══════════════════════════════════════════════════════════════════════════
	# 4. Initialize Tool Executor with DI-provided executors
	# ═══════════════════════════════════════════════════════════════════════════
	from mcp_server.executor.tool_executor import init_tool_executor
	
	# Get executors from DI container
	template_executor=_container.template_executor()
	native_executor=_container.native_executor()
	
	executor=init_tool_executor(db=_db, native_executor=native_executor, template_executor=template_executor)
	
	logger.info("Tool executor initialized", executors=["template", "native"])
	
	# ═══════════════════════════════════════════════════════════════════════════
	# 5. Register Tool Gateway
	# ═══════════════════════════════════════════════════════════════════════════
	from mcp_server.tools.tool_gateway import register_tool_gateway
	tool_count=await register_tool_gateway(server, _db)
	logger.info("Tool gateway registered", meta_tools=tool_count)
	
	# ═══════════════════════════════════════════════════════════════════════════
	# Server Ready
	# ═══════════════════════════════════════════════════════════════════════════
	logger.info("MCP Server ready")
	
	try:
		yield {"db": _db, "registry": registry, "executor": executor, "container": _container}
	finally:
		logger.info("MCP Server shutting down")
		if _db_client:
			_db_client.close()


def create_mcp_server(name: str = "OmInsights MCP Server", version: str = "2.1.0") -> FastMCP:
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
	
	_mcp_instance=FastMCP(name=name, version=version, lifespan=server_lifespan, json_response=True)
	
	return _mcp_instance


def main():
	"""Main entry point."""
	parser=argparse.ArgumentParser(description="OmInsights MCP Server")
	parser.add_argument("--transport", choices=["stdio", "sse", "streamable-http"],
						default=os.getenv("MCP_TRANSPORT", "sse"), help="Transport type (default: sse)")
	parser.add_argument("--port", type=int, default=int(os.getenv("MCP_PORT", "8001")),
						help="Port number (default: 8001)")
	
	args=parser.parse_args()
	
	# Create server
	mcp=create_mcp_server()
	
	# Print startup info
	print(f"\n{'=' * 60}")
	print(f"  OmInsights MCP Server v2.1.0")
	print(f"  Transport: {args.transport}")
	print(f"  Port: {args.port}")
	print(f"  Database: {get_database_name()}")
	if args.transport=="sse":
		print(f"  MCP URL: http://0.0.0.0:{args.port}/sse")
	elif args.transport=="streamable-http":
		print(f"  MCP URL: http://0.0.0.0:{args.port}/mcp")
	print(f"{'=' * 60}\n")
	
	# Run server
	mcp.run(transport=args.transport)


if __name__=="__main__":
	main()