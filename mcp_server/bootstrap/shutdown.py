"""Runtime shutdown helpers."""

from __future__ import annotations

import inspect

from mcp_server.bootstrap.runtime_registry import clear_runtime_services
from mcp_server.bootstrap.state import runtime_state
from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.bootstrap.shutdown")


async def shutdown_runtime_dependencies() -> None:
	"""Close process-owned runtime handles and clear service state."""
	await _close_embedding_provider()
	await _close_llm_client()
	await _close_redis_client()
	_close_mongo_client()
	clear_runtime_services()
	runtime_state.db_client = None
	runtime_state.db = None
	runtime_state.business_db = None
	runtime_state.container = None
	runtime_state.config = {}
	runtime_state.settings = None
	runtime_state.redis_client = None
	runtime_state.embedding_provider = None
	runtime_state.llm_client = None


async def _close_embedding_provider() -> None:
	embedding_provider = runtime_state.embedding_provider
	if embedding_provider is None:
		return
	try:
		await embedding_provider.close()
	except Exception as exc:
		logger.warning("Failed to close embedding provider", error=str(exc), error_type=type(exc).__name__)


async def _close_llm_client() -> None:
	llm_client = runtime_state.llm_client
	if llm_client is None:
		return
	try:
		close = getattr(llm_client, "close", None)
		if close is not None:
			result = close()
			if inspect.isawaitable(result):
				await result
	except Exception as exc:
		logger.warning("Failed to close LLM client", error=str(exc), error_type=type(exc).__name__)


async def _close_redis_client() -> None:
	redis_client = runtime_state.redis_client
	if redis_client is None:
		return
	try:
		close = getattr(redis_client, "aclose", None) or getattr(redis_client, "close", None)
		if close is None:
			return
		result = close()
		if inspect.isawaitable(result):
			await result
	except Exception as exc:
		logger.warning("Failed to close Redis client", error=str(exc), error_type=type(exc).__name__)


def _close_mongo_client() -> None:
	client = runtime_state.db_client
	if client is None:
		return
	try:
		client.close()
	except Exception as exc:
		logger.warning("Failed to close MongoDB client", error=str(exc), error_type=type(exc).__name__)
