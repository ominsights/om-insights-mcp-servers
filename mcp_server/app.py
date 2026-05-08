# mcp_server/app.py
"""
OmInsights MCP Server Entry Point
=================================

Production-ready MCP server with DI container integration.
Configuration loaded from mcp_server/config/mcp_server_config.yaml

For local development:
    python -m mcp_server.app --transport streamable-http --port 8001

For ECS deployment:
    python -m mcp_server.app --transport streamable-http

Environment variables (override YAML config):
    MCP_TRANSPORT: http or streamable-http (default: streamable-http)
    MCP_PORT: Port number (default: 8001)
    MONGODB_URI: MongoDB connection string
    AWS_REGION: AWS region for Bedrock
"""

import argparse
import os
from contextlib import asynccontextmanager
from typing import Literal
from urllib.parse import urlsplit

from dependency_injector import providers
from mcp.server.fastmcp import FastMCP
from motor.motor_asyncio import AsyncIOMotorClient
from starlette.applications import Starlette

from mcp_server.di import ExecutorContainer, load_config
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.app")

# Global instances
_mcp_instance=None
_db_client=None
_db=None
_container=None
_config=None

TransportName=Literal["streamable-http"]
_STREAMABLE_ALIASES={"http", "streamable-http", "streamable_http"}
_STRICT_ENVIRONMENTS={"stage", "staging", "prod", "production"}


def _is_strict_environment() -> bool:
	"""Return whether deployed profiles must not use local connection defaults."""
	return os.getenv("ENVIRONMENT", "local").strip().lower() in _STRICT_ENVIRONMENTS


def get_mongodb_uri() -> str:
	"""Get MongoDB URI from environment."""
	uri=os.getenv("MONGODB_URI", "").strip()
	if uri:
		return uri
	if _is_strict_environment():
		raise RuntimeError("MONGODB_URI is required when ENVIRONMENT is stage/staging/prod/production")
	return "mongodb://localhost:27017"


def _safe_mongodb_target(uri: str) -> str:
	"""Return a log-safe Mongo target without credentials or query params."""
	try:
		parsed=urlsplit(uri)
		host=parsed.netloc.rsplit("@", 1)[-1]
		if parsed.path and parsed.path != "/":
			host=f"{host}{parsed.path}"
		return f"{parsed.scheme or 'mongodb'}://{host or '<unknown-host>'}"
	except Exception:
		return "<redacted-mongodb-target>"


def get_database_name() -> str:
	"""Get the MCP tool-catalog database name.

	Prefer an MCP-specific override so the server does not accidentally inherit
	the Business Service's generic ``MONGODB_DATABASE`` value from a shared
	shell/session. Fall back to the YAML-configured MCP database, and only then
	use the generic variable when it does not clearly point at the business DB.
	"""
	global _config
	explicit_db=os.getenv("MCP_MONGODB_DATABASE")
	if explicit_db:
		return explicit_db

	configured_db="mcp-server"
	if _config and "mongo" in _config:
		configured_db=_config["mongo"].get("database", configured_db)

	generic_db=os.getenv("MONGODB_DATABASE")
	business_db=os.getenv("BUSINESS_DATABASE", "business-service")
	if generic_db:
		if generic_db == business_db and generic_db != configured_db:
			logger.warning(
				"Ignoring generic MONGODB_DATABASE for MCP catalog because it matches the business database; "
				"use MCP_MONGODB_DATABASE to override the MCP tool-catalog database explicitly",
				generic_database=generic_db,
				configured_database=configured_db,
				business_database=business_db,
			)
			return configured_db
		return generic_db

	return configured_db


def get_business_database_name() -> str:
	"""Get business-service database name. Chunks live here."""
	return os.getenv("BUSINESS_DATABASE", "business-service")


def normalize_transport(raw_transport: str | None) -> TransportName:
	"""Normalize CLI/env transport names into FastMCP-compatible values."""
	transport=(raw_transport or "streamable-http").strip().lower().replace("_", "-")
	if transport in _STREAMABLE_ALIASES:
		return "streamable-http"
	raise ValueError(
		f"Unsupported MCP transport '{raw_transport}'. "
		"Supported transports: http, streamable-http, streamable_http"
	)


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
	
	NOTE: transports may re-enter lifespan for protocol sessions.
	Heavy init is guarded to only run once. Tool gateway registration is also
	guarded internally.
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
		
		logger.info("Connecting to MongoDB", uri=_safe_mongodb_target(mongodb_uri))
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
		init_tool_registry(_db)
		logger.info("Tool registry initialized")
		
		# ═══════════════════════════════════════════════════════════════════════════
		# 5. Initialize Tool Executor with DI-provided executors
		# ═══════════════════════════════════════════════════════════════════════════
		from mcp_server.executor.tool_executor import init_tool_executor
		
		# Get executors from DI container
		template_executor=_container.template_executor()
		native_executor=_container.native_executor()
		
		init_tool_executor(db=_db, native_executor=native_executor, template_executor=template_executor)
		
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
		logger.debug("MCP Server lifespan re-entered, skipping guarded init")
	
	# Always get current singleton references for the yield context
	from mcp_server.registry.tool_registry import get_tool_registry
	from mcp_server.executor.tool_executor import get_tool_executor
	
	try:
		yield {"db": _db, "registry": get_tool_registry(), "executor": get_tool_executor(), "container": _container}
	finally:
		# Only shut down on actual server stop. FastMCP transport sessions may
		# enter this context independently; the process-level DB client stays
		# open for the container lifetime.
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


def create_streamable_http_app(mcp: FastMCP) -> Starlette:
	"""
	Create the Streamable HTTP ASGI app with eager OmInsights runtime init.

	FastMCP's transport app manages MCP sessions. This wrapper also enters the
	guarded OmInsights lifespan during container startup so /health reflects
	Mongo/tool-registry readiness before the first user query.
	"""
	streamable_app=mcp.streamable_http_app()
	original_lifespan=streamable_app.router.lifespan_context

	@asynccontextmanager
	async def streamable_lifespan(app: Starlette):
		async with server_lifespan(mcp):
			app.state.ominsights_db_client=_db_client
			async with original_lifespan(app):
				yield
			app.state.ominsights_db_client=None

	streamable_app.router.lifespan_context=streamable_lifespan
	return streamable_app


def run_streamable_http_transport(mcp: FastMCP) -> None:
	"""Run FastMCP Streamable HTTP at /mcp."""
	import uvicorn

	starlette_app=create_streamable_http_app(mcp)
	config=uvicorn.Config(
		starlette_app,
		host=mcp.settings.host,
		port=mcp.settings.port,
		log_level=mcp.settings.log_level.lower(),
	)
	server=uvicorn.Server(config)
	server.run()


def main():
	"""Main entry point."""
	parser=argparse.ArgumentParser(description="OmInsights MCP Server")
	parser.add_argument(
		"--transport",
		default=os.getenv("MCP_TRANSPORT", "streamable-http"),
		help="Transport type: http or streamable-http (default: streamable-http)",
	)
	parser.add_argument("--port", type=int, default=int(os.getenv("MCP_PORT", "8001")),
						help="Port number (default: 8001)")
	parser.add_argument("--host", default=os.getenv("MCP_HOST", "0.0.0.0"),
						help="Bind host (default: 0.0.0.0)")
	
	args=parser.parse_args()
	try:
		transport=normalize_transport(args.transport)
	except ValueError as exc:
		parser.error(str(exc))
	
	# Create server with port
	mcp=create_mcp_server(port=args.port, host=args.host)
	
	# Print startup info
	print(f"\n{'=' * 60}")
	print("  OmInsights MCP Server v2.1.0")
	print(f"  Transport: {transport}")
	print(f"  Port: {args.port}")
	print(f"  Host: {args.host}")
	print(f"  Database: {get_database_name()}")
	print(f"  MCP URL: http://0.0.0.0:{args.port}/mcp")
	print(f"{'=' * 60}\n")
	
	# Run server
	run_streamable_http_transport(mcp)


if __name__=="__main__":
	main()
