"""FastMCP lifespan and runtime initialization."""

from contextlib import asynccontextmanager

from dependency_injector import providers
from mcp.server.fastmcp import FastMCP
from starlette.applications import Starlette

from mcp_server.bootstrap.database import connect_mongo
from mcp_server.bootstrap.redis import create_redis_client
from mcp_server.bootstrap.state import runtime_state
from mcp_server.config.loader import load_config
from mcp_server.di import ExecutorContainer
from mcp_server.executor.retrieval.embedding_runtime import validate_embedding_runtime_contract
from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.bootstrap.lifespan")


@asynccontextmanager
async def server_lifespan(server: FastMCP):
	"""Initialize process-level MCP runtime once and reuse it for FastMCP sessions."""
	already_initialized = runtime_state.db_client is not None

	if not already_initialized:
		logger.info("MCP Server starting")
		config = load_config()
		runtime_state.config = config
		logger.info(
			"Configuration loaded",
			server_version=config.get("server", {}).get("version", "unknown"),
			aws_region=config.get("aws", {}).get("region", "unknown"),
		)
		validate_embedding_runtime_contract()

		client, mcp_db, business_db = await connect_mongo(config)
		runtime_state.db_client = client
		runtime_state.db = mcp_db
		runtime_state.business_db = business_db
		runtime_state.redis_client = await create_redis_client(config)

		container = ExecutorContainer()
		container.config.from_dict(config)
		container.db.override(providers.Object(mcp_db))
		container.business_db.override(providers.Object(business_db))
		container.vector_store.override(providers.Object(None))
		runtime_state.container = container
		logger.info("DI Container initialized")

		from mcp_server.catalog.analytics import ToolAnalyticsRecorder
		from mcp_server.catalog.tool_catalog import init_tool_catalog

		cache_ttl = int((config.get("catalog") or {}).get("cache_ttl_seconds", 300))
		tool_catalog = init_tool_catalog(mcp_db, redis_client=runtime_state.redis_client, cache_ttl_seconds=cache_ttl)
		logger.info("Tool catalog initialized", redis_enabled=runtime_state.redis_client is not None)

		from mcp_server.executor.tool_executor import init_tool_executor

		template_executor = container.template_executor()
		native_executor = container.native_executor()
		timeouts = (config.get("execution") or {}).get("timeouts_seconds", {})
		init_tool_executor(
			db=mcp_db,
			native_executor=native_executor,
			template_executor=template_executor,
			tool_catalog=tool_catalog,
			analytics_recorder=ToolAnalyticsRecorder(tool_catalog.collection),
			timeout_seconds_by_class=timeouts,
		)
		logger.info("Tool executor initialized", executors=["template", "native"])

		from mcp_server.tools.tool_gateway import register_tool_gateway

		tool_count = await register_tool_gateway(server, mcp_db)
		logger.info("Tool gateway registered", meta_tools=tool_count)
		logger.info("MCP Server ready")
	else:
		logger.debug("MCP Server lifespan re-entered, skipping guarded init")

	from mcp_server.executor.tool_executor import get_tool_executor
	from mcp_server.catalog.tool_catalog import get_tool_catalog

	try:
		yield {
			"db": runtime_state.db,
			"catalog": get_tool_catalog(),
			"executor": get_tool_executor(),
			"container": runtime_state.container,
		}
	finally:
		pass


def create_streamable_http_app(mcp: FastMCP) -> Starlette:
	"""Create Streamable HTTP app and eagerly enter OmInsights runtime lifespan."""
	streamable_app = mcp.streamable_http_app()
	original_lifespan = streamable_app.router.lifespan_context

	@asynccontextmanager
	async def streamable_lifespan(app: Starlette):
		async with server_lifespan(mcp):
			app.state.ominsights_db_client = runtime_state.db_client
			app.state.ominsights_tool_catalog_ready = True
			app.state.ominsights_redis_enabled = runtime_state.redis_client is not None
			async with original_lifespan(app):
				yield
			app.state.ominsights_db_client = None
			app.state.ominsights_tool_catalog_ready = False

	streamable_app.router.lifespan_context = streamable_lifespan
	return streamable_app
