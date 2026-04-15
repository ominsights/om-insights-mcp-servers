# mcp_server/app.py
"""
OmInsights MCP Server Entry Point
=================================

Production-ready MCP server with DI container integration.
Configuration loaded from mcp_server/config/mcp_server_config.yaml

For local development:
    python -m mcp_server.app --transport sse --port 8001

For ECS deployment:
    python -m mcp_server.app --transport sse

Environment variables (override YAML config):
    MCP_TRANSPORT: sse, stdio, or streamable-http (default: sse)
    MCP_PORT: Port number (default: 8001)
    MONGODB_URI: MongoDB connection string
    AWS_REGION: AWS region for Bedrock
"""

import argparse
import os
from contextlib import asynccontextmanager

from dependency_injector import providers
from mcp.server.fastmcp import FastMCP
from motor.motor_asyncio import AsyncIOMotorClient

from mcp_server.di import ExecutorContainer, load_config
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.app")

# Global instances
_mcp_instance=None
_db_client=None
_db=None
_container=None
_config=None


def get_mongodb_uri() -> str:
	"""Get MongoDB URI from environment."""
	return os.getenv("MONGODB_URI", "mongodb://localhost:27017")


def get_database_name() -> str:
	"""Get database name from environment or config."""
	global _config
	if _config and "mongo" in _config:
		return os.getenv("MONGODB_DATABASE", _config["mongo"].get("database", "mcp-server"))
	return os.getenv("MONGODB_DATABASE", "mcp-server")


def get_business_database_name() -> str:
	"""Get business-service database name. Chunks live here."""
	return os.getenv("BUSINESS_DATABASE", "business-service")


@asynccontextmanager
async def server_lifespan(server: FastMCP):
	"""
	Manage server startup and shutdown.
	
	Initializes:
	- Configuration from YAML
	- MongoDB connection (async)
	- DI Container with all executors
	- Tool registry (from MongoDB)
	- Tool gateway
	
	NOTE: FastMCP re-runs lifespan on each new SSE connection.
	Heavy init is guarded to only run once. Tool gateway registration
	is also guarded internally.
	"""
	global _db_client, _db, _container, _config
	
	# Guard: only do heavy init once
	already_initialized=_db_client is not None
	
	if not already_initialized:
		logger.info("MCP Server starting")
		
		# ═══════════════════════════════════════════════════════════════════════════
		# 1. Load Configuration from YAML
		# ═══════════════════════════════════════════════════════════════════════════
		_config=load_config()
		logger.info("Configuration loaded", server_version=_config.get("server", {}).get("version", "unknown"),
					aws_region=_config.get("aws", {}).get("region", "unknown"))
		
		# ═══════════════════════════════════════════════════════════════════════════
		# 2. Connect to MongoDB
		# ═══════════════════════════════════════════════════════════════════════════
		mongodb_uri=get_mongodb_uri()
		database_name=get_database_name()
		business_db_name=get_business_database_name()
		
		logger.info("Connecting to MongoDB", uri=mongodb_uri[:30] + "...")
		_db_client=AsyncIOMotorClient(mongodb_uri, maxPoolSize=50, minPoolSize=5, maxIdleTimeMS=30000)
		_db=_db_client[database_name]
		_business_db=_db_client[business_db_name]
		
		try:
			await _db_client.admin.command("ping")
			logger.info("MongoDB connected", database=database_name, business_database=business_db_name)
		except Exception as e:
			logger.error("MongoDB connection failed", error=str(e))
			raise
		
		# ═══════════════════════════════════════════════════════════════════════════
		# 3. Initialize DI Container with YAML config
		# ═══════════════════════════════════════════════════════════════════════════
		_container=ExecutorContainer()
		_container.config.from_dict(_config)
		
		# Inject database dependency
		_container.db.override(providers.Object(_db))
		
		# Inject business-service DB for document chunks/documents
		_container.business_db.override(providers.Object(_business_db))
		
		# Explicitly set vector_store to None until we integrate it
		_container.vector_store.override(providers.Object(None))
		
		logger.info("DI Container initialized")
		
		# ═══════════════════════════════════════════════════════════════════════════
		# 4. Initialize Tool Registry
		# ═══════════════════════════════════════════════════════════════════════════
		from mcp_server.registry.tool_registry import init_tool_registry
		registry=init_tool_registry(_db)
		logger.info("Tool registry initialized")
		
		# ═══════════════════════════════════════════════════════════════════════════
		# 5. Initialize Tool Executor with DI-provided executors
		# ═══════════════════════════════════════════════════════════════════════════
		from mcp_server.executor.tool_executor import init_tool_executor
		
		# Get executors from DI container
		template_executor=_container.template_executor()
		native_executor=_container.native_executor()
		
		executor=init_tool_executor(db=_db, native_executor=native_executor, template_executor=template_executor)
		
		logger.info("Tool executor initialized", executors=["template", "native"])
		
		# ═══════════════════════════════════════════════════════════════════════════
		# 6. Register Tool Gateway (guarded internally — only registers once)
		# ═══════════════════════════════════════════════════════════════════════════
		from mcp_server.tools.tool_gateway import register_tool_gateway
		tool_count=await register_tool_gateway(server, _db)
		logger.info("Tool gateway registered", meta_tools=tool_count)
		
		# ═══════════════════════════════════════════════════════════════════════════
		# Server Ready
		# ═══════════════════════════════════════════════════════════════════════════
		logger.info("MCP Server ready")
	else:
		logger.debug("MCP Server lifespan re-entered (new SSE connection), skipping init")
	
	# Always get current singleton references for the yield context
	from mcp_server.registry.tool_registry import get_tool_registry
	from mcp_server.executor.tool_executor import get_tool_executor
	
	try:
		yield {"db": _db, "registry": get_tool_registry(), "executor": get_tool_executor(), "container": _container}
	finally:
		# Only shut down on actual server stop, not SSE disconnect
		# FastMCP handles this — the finally block runs per-connection,
		# but we only want to close the DB on true shutdown
		pass


def create_mcp_server(name: str = "OmInsights MCP Server", port: int = 8001, host: str = "0.0.0.0") -> FastMCP:
	"""
	Create and configure the MCP server.
	
	Args:
		name: Server name
		port: Server port
	
	Returns:
		Configured FastMCP instance
	"""
	global _mcp_instance
	
	if _mcp_instance is not None:
		return _mcp_instance
	
	_mcp_instance=FastMCP(name=name, host=host, port=port, lifespan=server_lifespan, json_response=True)
	
	# Register internal HTTP routes (service-to-service)
	from mcp_server.api.internal_routes import invalidate_tool_cache, health_check, ping
	_mcp_instance.custom_route("/internal/cache/invalidate-tools", methods=["POST"])(invalidate_tool_cache)
	_mcp_instance.custom_route("/health", methods=["GET"])(health_check)
	_mcp_instance.custom_route("/ping", methods=["GET"])(ping)
	
	return _mcp_instance


def main():
	"""Main entry point."""
	parser=argparse.ArgumentParser(description="OmInsights MCP Server")
	parser.add_argument("--transport", choices=["stdio", "sse", "streamable-http"],
						default=os.getenv("MCP_TRANSPORT", "sse"), help="Transport type (default: sse)")
	parser.add_argument("--port", type=int, default=int(os.getenv("MCP_PORT", "8001")),
						help="Port number (default: 8001)")
	parser.add_argument("--host", default=os.getenv("MCP_HOST", "0.0.0.0"),
						help="Bind host (default: 0.0.0.0)")
	
	args=parser.parse_args()
	
	# Create server with port
	mcp=create_mcp_server(port=args.port, host=args.host)
	
	# Print startup info
	print(f"\n{'=' * 60}")
	print(f"  OmInsights MCP Server v2.1.0")
	print(f"  Transport: {args.transport}")
	print(f"  Port: {args.port}")
	print(f"  Host: {args.host}")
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
