"""Redis bootstrap helpers for MCP tool-catalog cache coordination."""

from typing import Any

from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.bootstrap.redis")


async def create_redis_client(config: dict[str, Any]) -> Any | None:
	"""Create an async Redis client when catalog caching is enabled.

	Redis is an optimization and multi-replica invalidation layer. Startup must
	not fail if Redis is unavailable; the catalog falls back to process memory
	and MongoDB.
	"""
	catalog_config = config.get("catalog") or {}
	if not catalog_config.get("enable_redis_cache", False):
		return None

	try:
		from redis.asyncio import Redis
	except Exception as error:
		logger.warning("Redis package unavailable; catalog uses in-memory cache only", error=str(error))
		return None

	redis_config = config.get("redis") or {}
	try:
		if redis_config.get("url"):
			client = Redis.from_url(redis_config["url"], decode_responses=True)
		else:
			client = Redis(
				host=redis_config.get("host", "localhost"),
				port=int(redis_config.get("port", 6379)),
				ssl=bool(redis_config.get("use_tls", False)),
				decode_responses=True,
				socket_connect_timeout=float(redis_config.get("socket_connect_timeout", 1.0)),
				socket_timeout=float(redis_config.get("socket_timeout", 1.0)),
			)
		await client.ping()
		logger.info("Redis connected for MCP tool catalog cache")
		return client
	except Exception as error:
		logger.warning("Redis unavailable; catalog uses in-memory cache only", error=str(error))
		return None
