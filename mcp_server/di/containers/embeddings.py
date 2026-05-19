"""Retrieval embedding provider wiring."""

from dependency_injector import containers, providers

from mcp_server.config.settings import LLMSettings, RetrievalSettings
from mcp_server.retrieval.embeddings import create_embedding_provider


class EmbeddingContainer(containers.DeclarativeContainer):
	"""Managed embedding provider lifecycle for retrieval."""

	retrieval_settings = providers.Dependency(instance_of=RetrievalSettings)
	llm_settings = providers.Dependency(instance_of=LLMSettings)

	embedding_provider = providers.Singleton(
		create_embedding_provider,
		retrieval_settings=retrieval_settings,
		llm_settings=llm_settings,
	)
