"""Input resolver wiring."""

from dependency_injector import containers, providers

from mcp_server.config.settings import ResolverSettings
from mcp_server.executor.resolvers.auto_document_resolver import AutoDocumentResolver
from mcp_server.executor.resolvers.input_resolver_registry import InputResolverRegistry
from mcp_server.executor.resolvers.document_resolver import DocumentResolver, MultiDocumentResolver
from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.di.resolvers")


def create_input_resolver_registry(
	auto_document_resolver: AutoDocumentResolver,
	document_resolver: DocumentResolver,
	multi_document_resolver: MultiDocumentResolver,
) -> InputResolverRegistry:
	"""Create the ordered resolver chain used by template/native executors."""
	registry = InputResolverRegistry()
	registry.register(auto_document_resolver)
	registry.register(document_resolver)
	registry.register(multi_document_resolver)
	logger.info("Input resolver registry initialized", resolvers=["auto_document", "document", "multi_document"])
	return registry


class ResolverContainer(containers.DeclarativeContainer):
	"""Resolvers transform references into execution-ready inputs."""

	resolver_settings = providers.Dependency(instance_of=ResolverSettings)
	document_corpus = providers.Dependency()
	embedding_provider = providers.Dependency()

	document_resolver = providers.Singleton(
		DocumentResolver,
		corpus=document_corpus,
		max_chunks=resolver_settings.provided.max_chunks,
		max_content_length=resolver_settings.provided.max_content_length,
	)

	multi_document_resolver = providers.Singleton(
		MultiDocumentResolver,
		corpus=document_corpus,
		max_chunks=resolver_settings.provided.max_chunks,
	)

	auto_document_resolver = providers.Singleton(
		AutoDocumentResolver,
		corpus=document_corpus,
		embedding_provider=embedding_provider,
	)

	input_resolver_registry = providers.Singleton(
		create_input_resolver_registry,
		auto_document_resolver=auto_document_resolver,
		document_resolver=document_resolver,
		multi_document_resolver=multi_document_resolver,
	)
