"""Typed MCP Server configuration surface."""

from mcp_server.config.settings.loader import load_settings
from mcp_server.config.settings.models import (
	CatalogSettings,
	EmbeddingSettings,
	ExecutionSettings,
	IndianKanoonAuthoritySettings,
	LegalAuthoritySettings,
	LLMSettings,
	MCPServerSettings,
	MongoSettings,
	RedisSettings,
	ResolverSettings,
	RetrievalSettings,
	ServerSettings,
)

__all__ = [
	"CatalogSettings",
	"EmbeddingSettings",
	"ExecutionSettings",
	"IndianKanoonAuthoritySettings",
	"LegalAuthoritySettings",
	"LLMSettings",
	"MCPServerSettings",
	"MongoSettings",
	"RedisSettings",
	"ResolverSettings",
	"RetrievalSettings",
	"ServerSettings",
	"load_settings",
]
