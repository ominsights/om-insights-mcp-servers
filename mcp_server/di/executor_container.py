# mcp_server/di/executor_container.py
"""
Executor DI Container
=====================

Dependency injection container for MCP Server executors.
Following Context Engine's pattern.

Provides BOTH template and native executors with shared infrastructure:
- Resolvers (shared by both)
- LLM client (template only) - OpenAI or Bedrock based on config
- Handler registry (native only)

Configuration is loaded from mcp_server/config/mcp_server_config.yaml

Usage:
    from mcp_server.di import ExecutorContainer, load_config
    
    config = load_config()
    container = ExecutorContainer()
    container.config.from_dict(config)
    container.db.override(providers.Object(db_instance))
    
    template_exec = container.template_executor()
    native_exec = container.native_executor()
"""

import os
from pathlib import Path

import yaml
from dependency_injector import containers, providers

from mcp_server.executor.handlers import HandlerRegistry
from mcp_server.executor.handlers.core import DocumentSearchHandler
from mcp_server.executor.llm_client import create_llm_client
from mcp_server.executor.native_executor import NativeExecutor
from mcp_server.executor.resolvers import (
	ResolverRegistry,
	AutoDocumentResolver,
	DocumentResolver,
	MultiDocumentResolver,
	ClientResolver,
)
from mcp_server.executor.template_executor import TemplateExecutor
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.di")

# Path to config file
CONFIG_FILE=Path(__file__).parent.parent / "config" / "mcp_server_config.yaml"

# Global config cache for factory functions
_loaded_config: dict={}


def load_config() -> dict:
	"""
	Load configuration from YAML file with environment variable overrides.
	
	Environment variables take precedence over YAML values:
	- AWS_REGION overrides llm.bedrock_region
	- OPENAI_API_KEY overrides llm.openai_api_key
	- MONGODB_URI is used directly (not in YAML for security)
	- REDIS_HOST overrides redis.host
	
	Returns:
		Configuration dictionary
	"""
	global _loaded_config
	
	# Load from YAML
	if CONFIG_FILE.exists():
		with open(CONFIG_FILE, 'r') as f:
			config=yaml.safe_load(f)
		logger.info("Configuration loaded", source=str(CONFIG_FILE))
	else:
		logger.warning("Config file not found, using defaults", path=str(CONFIG_FILE))
		config={}
	
	# Environment variable overrides
	if os.getenv("AWS_REGION"):
		config.setdefault("llm", {})["bedrock_region"]=os.getenv("AWS_REGION")
	
	if os.getenv("MCP_LLM_PROVIDER"):
		config.setdefault("llm", {})["provider"]=os.getenv("MCP_LLM_PROVIDER")
	
	if os.getenv("OPENAI_API_KEY"):
		config.setdefault("llm", {})["openai_api_key"]=os.getenv("OPENAI_API_KEY")
	
	if os.getenv("MCP_OPENAI_MODEL"):
		config.setdefault("llm", {})["openai_model"]=os.getenv("MCP_OPENAI_MODEL")
	
	if os.getenv("MCP_BEDROCK_MODEL"):
		config.setdefault("llm", {})["bedrock_model"]=os.getenv("MCP_BEDROCK_MODEL")
	
	if os.getenv("REDIS_HOST"):
		config.setdefault("redis", {})["host"]=os.getenv("REDIS_HOST")
	elif os.getenv("REDIS_URL"):
		from urllib.parse import urlparse
		parsed=urlparse(os.getenv("REDIS_URL"))
		config.setdefault("redis", {})["host"]=parsed.hostname or "localhost"
		config.setdefault("redis", {})["port"]=parsed.port or 6379
		config.setdefault("redis", {})["use_tls"]=parsed.scheme=="rediss"
	
	if os.getenv("MCP_PORT"):
		config.setdefault("server", {})["port"]=int(os.getenv("MCP_PORT"))
	
	# Cache for factory functions
	_loaded_config=config
	
	return config


def _create_llm_client():
	"""Factory function to create LLM client based on config."""
	global _loaded_config
	if not _loaded_config:
		_loaded_config=load_config()
	return create_llm_client(_loaded_config)


def _create_resolver_registry(
	auto_document_resolver: AutoDocumentResolver,
	document_resolver: DocumentResolver,
	multi_document_resolver: MultiDocumentResolver,
	client_resolver: ClientResolver,
) -> ResolverRegistry:
	"""Factory function to create and populate resolver registry."""
	registry=ResolverRegistry()
	# Auto-resolver runs FIRST: injects document_id when missing
	registry.register(auto_document_resolver)
	# Document resolver runs AFTER: resolves document_id → document_text
	registry.register(document_resolver)
	# Multi-document resolver handles explicit scoped document lists.
	registry.register(multi_document_resolver)
	registry.register(client_resolver)
	logger.info("Resolver registry initialized", resolvers=["auto_document", "document", "multi_document", "client"])
	return registry


def _create_handler_registry(
	document_search_handler: DocumentSearchHandler,
) -> HandlerRegistry:
	"""Factory function to create and populate handler registry."""
	registry=HandlerRegistry()
	registry.register(document_search_handler)
	logger.info("Handler registry initialized", handlers=registry.list_handlers())
	return registry


class ExecutorContainer(containers.DeclarativeContainer):
	"""
	DI Container for MCP Server executors.
	
	Provides:
	- Resolver registry (SHARED by both executors)
	- LLM client (for template executor)
	- Handler registry (for native executor)
	- Template executor
	- Native executor
	"""
	
	# ═══════════════════════════════════════════════════════════════════════════
	# CONFIGURATION
	# ═══════════════════════════════════════════════════════════════════════════
	
	config=providers.Configuration()
	
	# ═══════════════════════════════════════════════════════════════════════════
	# INFRASTRUCTURE (external dependencies)
	# ═══════════════════════════════════════════════════════════════════════════
	
	db=providers.Dependency()
	# business_db = business-service database (documents + document_chunks live here)
	business_db=providers.Dependency()
	# vector_store is optional - native handlers will use direct MongoDB search if not provided
	vector_store=providers.Dependency(default=None)
	
	# ═══════════════════════════════════════════════════════════════════════════
	# SHARED: RESOLVERS (used by BOTH executors)
	# ═══════════════════════════════════════════════════════════════════════════
	
	document_resolver=providers.Singleton(DocumentResolver, db=business_db, max_chunks=config.resolver.max_chunks,
										  max_content_length=config.resolver.max_content_length, )
	
	multi_document_resolver=providers.Singleton(MultiDocumentResolver, db=business_db,
												max_chunks=config.resolver.max_chunks, )

	client_resolver=providers.Singleton(ClientResolver, db=db, )
	
	auto_document_resolver=providers.Singleton(AutoDocumentResolver, db=business_db, )
	
	resolver_registry=providers.Singleton(_create_resolver_registry,
										  auto_document_resolver=auto_document_resolver,
										  document_resolver=document_resolver,
										  multi_document_resolver=multi_document_resolver,
										  client_resolver=client_resolver, )
	
	# ═══════════════════════════════════════════════════════════════════════════
	# TEMPLATE EXECUTOR
	# ═══════════════════════════════════════════════════════════════════════════
	
	# LLM client created via factory (OpenAI or Bedrock based on config)
	llm_client=providers.Singleton(_create_llm_client)
	
	template_executor=providers.Singleton(TemplateExecutor, llm_client=llm_client, resolver_registry=resolver_registry,
										  default_model=providers.Callable(
											  lambda llm_cfg: llm_cfg.get("bedrock_model") if llm_cfg.get("provider")=="bedrock"
											  else llm_cfg.get("openai_model"),
											  config.llm,
										  ),
										  default_max_tokens=config.llm.default_max_tokens,
										  default_temperature=config.llm.default_temperature, )
	
	# ═══════════════════════════════════════════════════════════════════════════
	# NATIVE EXECUTOR
	# ═══════════════════════════════════════════════════════════════════════════
	
	document_search_handler=providers.Singleton(DocumentSearchHandler, db=business_db, vector_store=vector_store, )

	handler_registry=providers.Singleton(
		_create_handler_registry,
		document_search_handler=document_search_handler,
	)
	
	native_executor=providers.Singleton(NativeExecutor, handler_registry=handler_registry,
										resolver_registry=resolver_registry, )
