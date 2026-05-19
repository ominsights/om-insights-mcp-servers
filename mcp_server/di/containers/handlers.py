"""Native handler wiring."""

from dependency_injector import containers, providers

from mcp_server.executor.handlers.native_handler_registry import NativeHandlerRegistry
from mcp_server.retrieval.document_search import DocumentSearchHandler
from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.di.handlers")


def create_native_handler_registry(document_search_handler: DocumentSearchHandler) -> NativeHandlerRegistry:
	"""Create native handler registry."""
	registry = NativeHandlerRegistry()
	registry.register(document_search_handler)
	logger.info("Native handler registry initialized", handlers=registry.list_handlers())
	return registry


class HandlerContainer(containers.DeclarativeContainer):
	"""Native handlers are Python implementations for non-template logic."""

	document_corpus = providers.Dependency()
	embedding_provider = providers.Dependency()
	vector_store = providers.Dependency(default=None)

	document_search_handler = providers.Singleton(
		DocumentSearchHandler,
		corpus=document_corpus,
		embedding_provider=embedding_provider,
		vector_store=vector_store,
	)

	native_handler_registry = providers.Singleton(
		create_native_handler_registry,
		document_search_handler=document_search_handler,
	)
