"""Responsibility-scoped MCP DI sub-containers."""

from mcp_server.di.containers.corpus import CorpusContainer
from mcp_server.di.containers.embeddings import EmbeddingContainer
from mcp_server.di.containers.executors import ExecutionContainer
from mcp_server.di.containers.handlers import HandlerContainer
from mcp_server.di.containers.llm import LLMContainer
from mcp_server.di.containers.resolvers import ResolverContainer

__all__ = [
	"CorpusContainer",
	"EmbeddingContainer",
	"ExecutionContainer",
	"HandlerContainer",
	"LLMContainer",
	"ResolverContainer",
]
