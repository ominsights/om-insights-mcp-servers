"""Native handler wiring."""

from dependency_injector import containers, providers

from mcp_server.executor.handlers.registry import HandlerRegistry
from mcp_server.executor.handlers.core import DocumentSearchHandler
from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.di.handlers")


def create_handler_registry(document_search_handler: DocumentSearchHandler) -> HandlerRegistry:
	"""Create native handler registry."""
	registry = HandlerRegistry()
	registry.register(document_search_handler)
	logger.info("Handler registry initialized", handlers=registry.list_handlers())
	return registry


class HandlerContainer(containers.DeclarativeContainer):
	"""Native handlers are Python implementations for non-template logic."""

	document_corpus = providers.Dependency()
	vector_store = providers.Dependency(default=None)

	document_search_handler = providers.Singleton(
		DocumentSearchHandler,
		corpus=document_corpus,
		vector_store=vector_store,
	)

	handler_registry = providers.Singleton(
		create_handler_registry,
		document_search_handler=document_search_handler,
	)
