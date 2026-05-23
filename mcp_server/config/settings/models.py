"""Typed MCP Server settings.

YAML remains the source of truth. These models validate the loaded YAML after
environment overrides so startup fails before traffic when config shape drifts.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _StrictSettings(BaseModel):
	model_config = ConfigDict(extra="forbid")


class ServerSettings(_StrictSettings):
	name: str = "OmInsights MCP Server"
	version: str = "unknown"
	environment: str = "local"
	port: int = Field(default=8001, gt=0)
	transport: Literal["http", "streamable-http"] = "streamable-http"
	allow_local_llm_provider_for_tests: bool = False


class LLMSettings(_StrictSettings):
	provider: Literal["auto", "hybrid", "openai", "bedrock", "local"] = "auto"
	default_provider: Literal["openai", "bedrock"] = "openai"
	openai_api_key: str = ""
	openai_model: str = "gpt-4o-mini"
	bedrock_model: str = "anthropic.claude-3-haiku-20240307-v1:0"
	bedrock_region: str = "ap-south-1"
	default_max_tokens: int = Field(default=1000, gt=0)
	default_temperature: float = Field(default=0.3, ge=0.0)
	request_timeout_seconds: float = Field(default=120.0, gt=0.0)
	max_retries: int = Field(default=3, ge=0)
	retry_base_delay: float = Field(default=1.0, ge=0.0)


class ResolverSettings(_StrictSettings):
	max_chunks: int = Field(default=100, gt=0)
	max_content_length: int = Field(default=100000, gt=0)


_OPENAI_EMBEDDING_DIMENSIONS = {
	"text-embedding-3-small": 1536,
	"text-embedding-3-large": 3072,
	"text-embedding-ada-002": 1536,
}


class EmbeddingSettings(_StrictSettings):
	provider: Literal["openai", "bedrock"] = "openai"
	openai_model: str = "text-embedding-3-small"
	bedrock_model: str = "amazon.titan-embed-text-v2:0"
	dimensions: int | None = Field(default=None, gt=0)
	timeout_seconds: float = Field(default=8.0, gt=0.0)
	max_retries: int = Field(default=2, ge=0)
	retry_base_delay_seconds: float = Field(default=0.2, ge=0.0)
	retry_max_delay_seconds: float = Field(default=2.0, ge=0.0)
	retry_jitter_seconds: float = Field(default=0.1, ge=0.0)
	circuit_breaker_failure_threshold: int = Field(default=3, gt=0)
	circuit_breaker_reset_seconds: float = Field(default=30.0, gt=0.0)
	startup_probe_enabled: bool = False
	required_provider: Literal["openai", "bedrock"] | None = None
	required_model: str | None = None
	required_dimensions: int | None = Field(default=None, gt=0)

	@property
	def model(self) -> str:
		if self.provider == "openai":
			return self.openai_model
		return self.bedrock_model

	@property
	def resolved_dimensions(self) -> int:
		if self.dimensions is not None:
			return self.dimensions
		if self.provider == "openai":
			return _OPENAI_EMBEDDING_DIMENSIONS.get(self.openai_model, 1536)
		return 1024


class RetrievalSettings(_StrictSettings):
	vector_index_name: str = "vector_index"
	embedding: EmbeddingSettings = Field(default_factory=EmbeddingSettings)


class MongoSettings(_StrictSettings):
	database: str = "mcp-server"
	tools_collection: str = "tools"
	executions_collection: str = "tool_executions"
	documents_collection: str = "documents"
	document_chunks_collection: str = "document_chunks"


class RedisSettings(_StrictSettings):
	url: str | None = None
	host: str = "localhost"
	port: int = Field(default=6379, gt=0)
	use_tls: bool = False
	socket_connect_timeout: float = Field(default=1.0, gt=0.0)
	socket_timeout: float = Field(default=1.0, gt=0.0)
	cache_ttl_seconds: int = Field(default=300, gt=0)


class CatalogSettings(_StrictSettings):
	cache_ttl_seconds: int = Field(default=300, gt=0)
	enable_redis_cache: bool = True


class ExecutionSettings(_StrictSettings):
	timeouts_seconds: dict[str, float] = Field(
		default_factory=lambda: {"fast": 10.0, "standard": 30.0, "slow": 120.0}
	)

	@model_validator(mode="after")
	def validate_timeouts(self) -> "ExecutionSettings":
		for timeout_class, seconds in self.timeouts_seconds.items():
			if seconds <= 0:
				raise ValueError(f"execution timeout for '{timeout_class}' must be positive")
		if "standard" not in self.timeouts_seconds:
			raise ValueError("execution.timeouts_seconds.standard is required")
		return self


class IndianKanoonAuthoritySettings(_StrictSettings):
	base_url: str = "https://api.indiankanoon.org"
	public_base_url: str = "https://indiankanoon.org"
	api_token: str = ""
	timeout_seconds: float = Field(default=12.0, gt=0.0)
	result_limit: int = Field(default=8, gt=0, le=25)
	search_max_cites: int = Field(default=5, ge=0, le=25)
	fragment_hydration_limit: int = Field(default=3, ge=0, le=10)
	fragment_max_chars: int = Field(default=1800, ge=200, le=6000)
	document_hydration_limit: int = Field(default=3, ge=0, le=5)
	document_hydration_max_docsize_chars: int = Field(default=300000, ge=10000, le=2000000)
	document_excerpt_max_chars: int = Field(default=2600, ge=500, le=8000)
	document_max_cites: int = Field(default=10, ge=0, le=50)
	document_max_cited_by: int = Field(default=10, ge=0, le=50)
	max_retries: int = Field(default=2, ge=0, le=5)
	retry_base_delay_seconds: float = Field(default=0.25, ge=0.0)


class LegalAuthoritySettings(_StrictSettings):
	provider: Literal["indian_kanoon"] = "indian_kanoon"
	indian_kanoon: IndianKanoonAuthoritySettings = Field(default_factory=IndianKanoonAuthoritySettings)


class MCPServerSettings(_StrictSettings):
	server: ServerSettings = Field(default_factory=ServerSettings)
	llm: LLMSettings = Field(default_factory=LLMSettings)
	resolver: ResolverSettings = Field(default_factory=ResolverSettings)
	retrieval: RetrievalSettings = Field(default_factory=RetrievalSettings)
	mongo: MongoSettings = Field(default_factory=MongoSettings)
	redis: RedisSettings = Field(default_factory=RedisSettings)
	catalog: CatalogSettings = Field(default_factory=CatalogSettings)
	execution: ExecutionSettings = Field(default_factory=ExecutionSettings)
	legal_authority: LegalAuthoritySettings = Field(default_factory=LegalAuthoritySettings)

	def to_runtime_config(self) -> dict:
		"""Return the plain dict shape consumed by legacy libraries/factories."""
		return self.model_dump(mode="python")
