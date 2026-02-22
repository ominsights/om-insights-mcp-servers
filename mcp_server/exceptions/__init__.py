# mcp_server/exceptions/__init__.py
"""
MCP Server Exceptions
=====================

Typed exceptions for tool execution using OmInsightsException base.

Exception Hierarchy:
- ToolExecutionError (base for all tool errors)
  - TemplateExecutionError
  - NativeExecutionError
  - ResolverError
  - LLMInvocationError
  - InputValidationError
  - ToolNotFoundError
  - ToolAccessDeniedError
  - ToolDisabledError
"""

from mcp_server.exceptions.tool_exceptions import (ToolExecutionError, TemplateExecutionError, NativeExecutionError,
												   ResolverError, LLMInvocationError, InputValidationError,
												   ToolNotFoundError, ToolAccessDeniedError, ToolDisabledError, )

__all__=["ToolExecutionError", "TemplateExecutionError", "NativeExecutionError", "ResolverError", "LLMInvocationError",
		 "InputValidationError", "ToolNotFoundError", "ToolAccessDeniedError", "ToolDisabledError", ]