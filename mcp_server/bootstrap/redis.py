"""Redis bootstrap helpers for MCP tool-catalog cache coordination."""

from typing import Any

from mcp_server.config.settings import MCPServerSettings
from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.bootstrap.redis")


async def create_redis_client(settings: MCPServerSettings) -> Any | None:
	"""Create an async Redis client when catalog caching is enabled.

	Redis is an optimization and multi-replica invalidation layer. Startup must
	not fail if Redis is unavailable; the catalog falls back to process memory
	and MongoDB.
	"""
	if not settings.catalog.enable_redis_cache:
		return None

	try:
		from redis.asyncio import Redis
	except Exception as error:
		logger.warning("Redis package unavailable; catalog uses in-memory cache only", error=str(error))
		return None

	redis_settings = settings.redis
	try:
		if redis_settings.url:
			client = Redis.from_url(redis_settings.url, decode_responses=True)
		else:
			client = Redis(
				host=redis_settings.host,
				port=redis_settings.port,
				ssl=redis_settings.use_tls,
				decode_responses=True,
				socket_connect_timeout=redis_settings.socket_connect_timeout,
				socket_timeout=redis_settings.socket_timeout,
			)
		await client.ping()
		logger.info("Redis connected for MCP tool catalog cache")
		return client
	except Exception as error:
		logger.warning("Redis unavailable; catalog uses in-memory cache only", error=str(error))
		return None
