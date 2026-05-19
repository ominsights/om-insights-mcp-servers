"""Startup guards for external provider configuration."""

from mcp_server.config.settings import MCPServerSettings

_STRICT_ENVIRONMENTS = {"stage", "staging", "prod", "production"}


def validate_provider_credentials(settings: MCPServerSettings) -> None:
	"""Fail fast when deployed provider paths are selected without credentials."""
	if settings.server.environment.strip().lower() not in _STRICT_ENVIRONMENTS:
		return

	_validate_openai_llm_credentials(settings)
	_validate_openai_embedding_credentials(settings)


def _validate_openai_llm_credentials(settings: MCPServerSettings) -> None:
	llm = settings.llm
	uses_openai = llm.provider in {"openai", "auto", "hybrid"}
	if uses_openai and not llm.openai_api_key.strip():
		raise RuntimeError(
			"OPENAI_API_KEY is required when MCP llm.provider can route to OpenAI "
			"in stage/staging/prod/production"
		)


def _validate_openai_embedding_credentials(settings: MCPServerSettings) -> None:
	embedding = settings.retrieval.embedding
	if embedding.provider == "openai" and not settings.llm.openai_api_key.strip():
		raise RuntimeError(
			"OPENAI_API_KEY is required when retrieval.embedding.provider=openai "
			"in stage/staging/prod/production"
		)
