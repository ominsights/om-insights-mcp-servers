# mcp_server/core/__init__.py
"""
Core module for MCP Server.

Contains protocol definitions (interfaces) that define contracts
for all major components. Following Context Engine's pattern.

Components:
- interfaces.py: Protocol definitions for executors, resolvers, LLM client
"""

from mcp_server.core.interfaces import (
	# Executor protocols
	ToolExecutorProtocol,
	TemplateExecutorProtocol,
	NativeExecutorProtocol,
	# Resolver protocols
	InputResolverProtocol,
	ResolverRegistryProtocol,
	# Handler protocols
	NativeToolProtocol,
	HandlerRegistryProtocol,
	# LLM protocol
	LLMClientProtocol,
)

__all__ = [
	# Executors
	"ToolExecutorProtocol",
	"TemplateExecutorProtocol",
	"NativeExecutorProtocol",
	# Resolvers
	"InputResolverProtocol",
	"ResolverRegistryProtocol",
	# Handlers
	"NativeToolProtocol",
	"HandlerRegistryProtocol",
	# LLM
	"LLMClientProtocol",
]