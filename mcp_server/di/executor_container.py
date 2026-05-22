"""MCP Server execution composition root."""

from dependency_injector import containers, providers

from mcp_server.config.settings import MCPServerSettings
from mcp_server.di.containers import (
	CorpusContainer,
	EmbeddingContainer,
	ExecutionContainer,
	HandlerContainer,
	LLMContainer,
	ResolverContainer,
)


class ExecutorContainer(containers.DeclarativeContainer):
	"""Thin orchestration container for MCP execution dependencies."""

	settings = providers.Dependency(instance_of=MCPServerSettings)

	# External dependencies supplied by bootstrap.
	db = providers.Dependency()
	business_db = providers.Dependency()
	vector_store = providers.Dependency(default=None)

	# Read-only corpus adapter over Business Service documents/chunks.
	corpus = providers.Container(
		CorpusContainer,
		business_db=business_db,
		mongo_settings=settings.provided.mongo,
		retrieval_settings=settings.provided.retrieval,
	)

	# Managed provider for query embeddings used by retrieval strategies.
	embeddings = providers.Container(
		EmbeddingContainer,
		retrieval_settings=settings.provided.retrieval,
		llm_settings=settings.provided.llm,
	)

	# Shared input enrichment.
	resolvers = providers.Container(
		ResolverContainer,
		resolver_settings=settings.provided.resolver,
		document_corpus=corpus.document_corpus,
	)

	# Model provider routing for template tools.
	llm = providers.Container(
		LLMContainer,
		llm_settings=settings.provided.llm,
		server_settings=settings.provided.server,
	)

	# Native Python handlers.
	handlers = providers.Container(
		HandlerContainer,
		document_corpus=corpus.document_corpus,
		embedding_provider=embeddings.embedding_provider,
		vector_store=vector_store,
		legal_authority_settings=settings.provided.legal_authority,
	)

	# Implementation-specific executors.
	execution = providers.Container(
		ExecutionContainer,
		llm_settings=settings.provided.llm,
		llm_client=llm.llm_client,
		default_model=llm.default_model,
		input_resolver_registry=resolvers.input_resolver_registry,
		native_handler_registry=handlers.native_handler_registry,
	)

	# Public provider aliases used by app/tests.
	document_corpus = corpus.document_corpus
	embedding_provider = embeddings.embedding_provider
	document_resolver = resolvers.document_resolver
	multi_document_resolver = resolvers.multi_document_resolver
	input_resolver_registry = resolvers.input_resolver_registry
	llm_client = llm.llm_client
	document_search_handler = handlers.document_search_handler
	legal_authority_search_handler = handlers.legal_authority_search_handler
	native_handler_registry = handlers.native_handler_registry
	template_executor = execution.template_executor
	native_executor = execution.native_executor
