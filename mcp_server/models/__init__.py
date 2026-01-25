"""
MCP Server Models Package
=========================

Data models for the MCP Server pivot - Tools as Data.

Collections:
- tools: Tool definitions (the product)
- tool_executions: Execution logs for analytics
"""

from mcp_server.models.tool import (
    Tool,
    ToolImplementationType,
    ToolImplementation,
    ToolAnalytics,
    NativeImplementation,
    TemplateImplementation,
    CompositeImplementation,
    ExternalImplementation,
    CompositeStep
)

from mcp_server.models.execution import (
    ToolExecution
)

__all__ = [
    # Tool
    "Tool",
    "ToolImplementationType",
    "ToolImplementation",
    "ToolAnalytics",
    "NativeImplementation",
    "TemplateImplementation",
    "CompositeImplementation",
    "ExternalImplementation",
    "CompositeStep",
    # Execution
    "ToolExecution",
]
