"""
Tool Executor Module
====================

Production-ready tool execution with pluggable resolvers and handlers.

Core Components:
- ToolExecutor: Main router that delegates to specialized executors
- TemplateExecutor: LLM prompt-based tools
- NativeExecutor: Python handler-based tools
- ResolverRegistry: Input enrichment (document_id → content)
- HandlerRegistry: Native tool handlers
"""

from mcp_server.exceptions import ResolverError
from mcp_server.executor.factory import (create_template_executor, create_resolver_registry)
from mcp_server.executor.handlers import (HandlerRegistry, BaseNativeHandler, )
from mcp_server.executor.llm_client import BedrockLLMClient, MockLLMClient
from mcp_server.executor.native_executor import NativeExecutor
from mcp_server.executor.resolvers import (ResolverRegistry, DocumentResolver, BaseResolver, )
from mcp_server.executor.template_executor import TemplateExecutor
from mcp_server.executor.tool_executor import (ToolExecutor, init_tool_executor, get_tool_executor)
from mcp_server.models.execution_result import ExecutionResult

__all__=[# Main executor
	"ToolExecutor", "init_tool_executor", "get_tool_executor", # Template executor
	"TemplateExecutor", # Native executor
	"NativeExecutor", # Handlers
	"HandlerRegistry", "BaseNativeHandler", # LLM clients
	"BedrockLLMClient", "MockLLMClient", # Resolvers
	"ResolverRegistry", "DocumentResolver", "BaseResolver", "ResolverError", # Models
	"ExecutionResult", # Factory
	"create_template_executor", "create_resolver_registry", ]