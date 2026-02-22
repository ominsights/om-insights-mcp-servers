# mcp_server/executor/__init__.py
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

Usage:
    # Via DI Container (recommended)
    from mcp_server.di import ExecutorContainer
    
    container = ExecutorContainer()
    container.config.from_dict(DEFAULT_CONFIG)
    container.db.override(providers.Object(db))
    
    template_exec = container.template_executor()
    native_exec = container.native_executor()
"""

from mcp_server.executor.template_executor import TemplateExecutor
from mcp_server.executor.native_executor import NativeExecutor
from mcp_server.executor.tool_executor import (
    ToolExecutor,
    init_tool_executor,
    get_tool_executor,
)
from mcp_server.executor.llm_client import BedrockLLMClient
from mcp_server.executor.resolvers import (
    ResolverRegistry,
    DocumentResolver,
    BaseResolver,
)
from mcp_server.executor.handlers import (
    HandlerRegistry,
    BaseNativeHandler,
)
from mcp_server.models.execution_result import ExecutionResult
from mcp_server.exceptions import ResolverError

__all__ = [
    # Main executor
    "ToolExecutor",
    "init_tool_executor",
    "get_tool_executor",
    # Template executor
    "TemplateExecutor",
    # Native executor
    "NativeExecutor",
    # Handlers
    "HandlerRegistry",
    "BaseNativeHandler",
    # LLM client
    "BedrockLLMClient",
    # Resolvers
    "ResolverRegistry",
    "DocumentResolver",
    "BaseResolver",
    "ResolverError",
    # Models
    "ExecutionResult",
]
