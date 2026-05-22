"""FastMCP lifespan and runtime initialization."""

from contextlib import asynccontextmanager

from dependency_injector import providers
from mcp.server.fastmcp import FastMCP
from starlette.applications import Starlette

from mcp_server.bootstrap.database import connect_mongo
from mcp_server.bootstrap.provider_guards import validate_provider_credentials
from mcp_server.bootstrap.redis import create_redis_client
from mcp_server.bootstrap.runtime_registry import (
	get_tool_catalog,
	get_tool_executor,
	set_tool_catalog,
	set_tool_executor,
)
from mcp_server.bootstrap.shutdown import shutdown_runtime_dependencies
from mcp_server.bootstrap.state import runtime_state
from mcp_server.config.loader import load_config
from mcp_server.config.settings import load_settings
from mcp_server.di import ExecutorContainer
from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.bootstrap.lifespan")


@asynccontextmanager
async def server_lifespan(server: FastMCP):
	"""Initialize process-level MCP runtime once and reuse it for FastMCP sessions."""
	already_initialized = runtime_state.db_client is not None

	if not already_initialized:
		logger.info("MCP Server starting")
		config = load_config()
		settings = load_settings(config)
		validate_provider_credentials(settings)
		runtime_state.config = config
		runtime_state.settings = settings
		logger.info(
			"Configuration loaded",
			server_version=settings.server.version,
			llm_provider=settings.llm.provider,
		)

		client, mcp_db, business_db = await connect_mongo(settings)
		runtime_state.db_client = client
		runtime_state.db = mcp_db
		runtime_state.business_db = business_db
		runtime_state.redis_client = await create_redis_client(settings)

		container = ExecutorContainer()
		container.settings.override(providers.Object(settings))
		container.db.override(providers.Object(mcp_db))
		container.business_db.override(providers.Object(business_db))
		container.vector_store.override(providers.Object(None))
		runtime_state.container = container
		logger.info("DI Container initialized")
		embedding_provider = container.embedding_provider()
		runtime_state.embedding_provider = embedding_provider
		embedding_provider.validate_runtime_contract()
		await embedding_provider.probe()
		logger.info(
			"Embedding provider initialized",
			provider=embedding_provider.provider,
			model=embedding_provider.model,
			dimensions=embedding_provider.dimensions,
			startup_probe_enabled=settings.retrieval.embedding.startup_probe_enabled,
		)

		from mcp_server.tool_catalog.analytics import ToolAnalyticsRecorder
		from mcp_server.tool_catalog.facade import ToolCatalog
		from mcp_server.tool_catalog.repository import MongoToolCatalogRepository

		tool_catalog_repository = MongoToolCatalogRepository(mcp_db)
		tool_catalog = ToolCatalog(
			tool_catalog_repository,
			redis_client=runtime_state.redis_client,
			cache_ttl_seconds=settings.catalog.cache_ttl_seconds,
		)
		set_tool_catalog(tool_catalog)
		logger.info("Tool catalog initialized", redis_enabled=runtime_state.redis_client is not None)

		from mcp_server.executor.tool_executor import ToolExecutor

		template_executor = container.template_executor()
		runtime_state.llm_client = container.llm_client()
		native_executor = container.native_executor()
		tool_executor = ToolExecutor(
			db=mcp_db,
			native_executor=native_executor,
			template_executor=template_executor,
			tool_catalog=tool_catalog,
			analytics_recorder=ToolAnalyticsRecorder(tool_catalog_repository),
			timeout_seconds_by_class=settings.execution.timeouts_seconds,
		)
		set_tool_executor(tool_executor)
		logger.info("Tool executor initialized", executors=["template", "native"])

		from mcp_server.tools.tool_gateway import register_tool_gateway

		tool_count = await register_tool_gateway(server, mcp_db)
		logger.info("Tool gateway registered", meta_tools=tool_count)
		logger.info("MCP Server ready")
	else:
		logger.debug("MCP Server lifespan re-entered, skipping guarded init")

	try:
		yield {
			"db": runtime_state.db,
			"catalog": get_tool_catalog(),
			"executor": get_tool_executor(),
			"container": runtime_state.container,
		}
	finally:
		if not already_initialized:
			await shutdown_runtime_dependencies()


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
