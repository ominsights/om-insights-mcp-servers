"""MongoDB target selection and connection helpers for MCP Server."""

import os
from typing import Any

from motor.motor_asyncio import AsyncIOMotorClient

from mcp_server.bootstrap.state import runtime_state
from mcp_server.config.settings import MCPServerSettings
from shared_layer.logging import StructuredLogger
from shared_layer.utils import safe_mongodb_target

logger = StructuredLogger.get_logger("mcp-server.bootstrap.database")

_STRICT_ENVIRONMENTS = {"stage", "staging", "prod", "production"}


def is_strict_environment() -> bool:
	"""Return whether deployed profiles must not use local connection defaults."""
	return os.getenv("ENVIRONMENT", "local").strip().lower() in _STRICT_ENVIRONMENTS


def get_mongodb_uri() -> str:
	"""Return MongoDB URI, failing fast in non-local environments."""
	uri = os.getenv("MONGODB_URI", "").strip()
	if uri:
		return uri
	if is_strict_environment():
		raise RuntimeError("MONGODB_URI is required when ENVIRONMENT is stage/staging/prod/production")
	return "mongodb://localhost:27017"


def get_database_name(config: dict[str, Any] | MCPServerSettings | None = None) -> str:
	"""Return the MCP tool-catalog database name."""
	raw_config: dict[str, Any] | MCPServerSettings = config or runtime_state.settings or runtime_state.config or {}
	explicit_db = os.getenv("MCP_MONGODB_DATABASE")
	if explicit_db:
		return explicit_db

	if isinstance(raw_config, MCPServerSettings):
		configured_db = raw_config.mongo.database
	else:
		configured_db = (raw_config.get("mongo") or {}).get("database", "mcp-server")
	generic_db = os.getenv("MONGODB_DATABASE")
	business_db = os.getenv("BUSINESS_DATABASE", "business-service")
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
	"""Return the Business Service database name used by the current document corpus adapter."""
	return os.getenv("BUSINESS_DATABASE", "business-service")


async def connect_mongo(config: dict[str, Any] | MCPServerSettings) -> tuple[AsyncIOMotorClient, Any, Any]:
	"""Connect to MongoDB and return client, MCP DB, and Business Service DB handles."""
	mongodb_uri = get_mongodb_uri()
	database_name = get_database_name(config)
	business_db_name = get_business_database_name()

	logger.info("Connecting to MongoDB", uri=safe_mongodb_target(mongodb_uri))
	client = AsyncIOMotorClient(mongodb_uri, maxPoolSize=50, minPoolSize=5, maxIdleTimeMS=30000)
	mcp_db = client[database_name]
	business_db = client[business_db_name]

	try:
		await client.admin.command("ping")
	except Exception as error:
		logger.error("MongoDB connection failed", error=str(error))
		raise

	logger.info("MongoDB connected", database=database_name, business_database=business_db_name)
	return client, mcp_db, business_db
