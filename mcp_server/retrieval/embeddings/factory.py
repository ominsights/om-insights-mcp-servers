"""Embedding provider factory."""

from mcp_server.config.settings import LLMSettings, RetrievalSettings
from mcp_server.retrieval.embeddings.bedrock_provider import BedrockEmbeddingProvider
from mcp_server.retrieval.embeddings.openai_provider import OpenAIEmbeddingProvider
from mcp_server.retrieval.embeddings.protocols import EmbeddingProviderProtocol


def create_embedding_provider(
	retrieval_settings: RetrievalSettings,
	llm_settings: LLMSettings,
) -> EmbeddingProviderProtocol:
	"""Create the configured managed embedding provider."""
	embedding_settings = retrieval_settings.embedding
	if embedding_settings.provider == "bedrock":
		return BedrockEmbeddingProvider(
			embedding_settings,
			region=llm_settings.bedrock_region,
		)
	return OpenAIEmbeddingProvider(
		embedding_settings,
		api_key=llm_settings.openai_api_key,
	)
