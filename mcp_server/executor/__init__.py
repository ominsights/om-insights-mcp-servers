"""
Tool Executor Package
=====================

Executes tools based on their implementation type.

Four implementation types:
- NATIVE: Python code handlers
- TEMPLATE: LLM prompt templates (our scaling superpower!)
- COMPOSITE: Chain of tools
- EXTERNAL: External API calls
"""

from mcp_server.executor.tool_executor import (
    ToolExecutor,
    get_tool_executor,
    init_tool_executor
)

from mcp_server.executor.template_executor import TemplateExecutor
from mcp_server.executor.native_executor import NativeExecutor

__all__ = [
    "ToolExecutor",
    "get_tool_executor",
    "init_tool_executor",
    "TemplateExecutor",
    "NativeExecutor",
]
