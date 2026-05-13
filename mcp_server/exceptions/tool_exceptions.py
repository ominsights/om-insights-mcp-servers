# mcp_server/exceptions/tool_exceptions.py
"""
Tool Execution Exceptions
=========================

Typed exceptions for MCP Server tool execution.
All inherit from OmInsightsException for consistent error handling.

Usage:
    from mcp_server.exceptions import ToolExecutionError, ResolverError
    
    raise ResolverError(
        message="Document not found",
        resolver_type="document",
        input_field="document_id",
        details={"document_id": "doc_123"}
    )
"""

from typing import Any, Dict, Optional

from shared_layer.exceptions import OmInsightsException


class ToolExecutionError(OmInsightsException):
	"""
	Base exception for all tool execution errors.
	
	Attributes:
		tool_slug: Tool that failed
		error_code: Machine-readable error code
	"""
	
	def __init__(self, message: str, *, tool_slug: Optional[str] = None, error_code: str = "TOOL_EXECUTION_ERROR",
				 details: Optional[Dict[str, Any]] = None, cause: Optional[Exception] = None):
		self.tool_slug=tool_slug
		self.error_code=error_code
		
		# Add tool_slug to details
		full_details=details or {}
		if tool_slug:
			full_details["tool_slug"]=tool_slug
		full_details["error_code"]=error_code
		
		super().__init__(message=message, details=full_details, stage="tool_execution", component="ToolExecutor",
						 cause=cause)


class TemplateExecutionError(ToolExecutionError):
	"""Error during TEMPLATE tool execution."""
	
	def __init__(self, message: str, *, tool_slug: Optional[str] = None, error_code: str = "TEMPLATE_EXECUTION_ERROR",
				 details: Optional[Dict[str, Any]] = None, cause: Optional[Exception] = None):
		super().__init__(message=message, tool_slug=tool_slug, error_code=error_code, details=details, cause=cause)
		self.component="TemplateExecutor"


class NativeExecutionError(ToolExecutionError):
	"""Error during NATIVE tool execution."""
	
	def __init__(self, message: str, *, tool_slug: Optional[str] = None, handler: Optional[str] = None,
				 error_code: str = "NATIVE_EXECUTION_ERROR", details: Optional[Dict[str, Any]] = None,
				 cause: Optional[Exception] = None):
		full_details=details or {}
		if handler:
			full_details["handler"]=handler
		
		super().__init__(message=message, tool_slug=tool_slug, error_code=error_code, details=full_details, cause=cause)
		self.component="NativeExecutor"
		self.handler=handler


class ResolverError(ToolExecutionError):
	"""Error during input resolution."""
	
	def __init__(self, message: str, *, resolver_type: str, input_field: str, tool_slug: Optional[str] = None,
				 error_code: str = "RESOLVER_ERROR", details: Optional[Dict[str, Any]] = None,
				 cause: Optional[Exception] = None):
		self.resolver_type=resolver_type
		self.input_field=input_field
		
		full_details=details or {}
		full_details["resolver_type"]=resolver_type
		full_details["input_field"]=input_field
		
		final_error_code = (
			error_code if error_code != "RESOLVER_ERROR"
			else f"RESOLVER_{resolver_type.upper()}_ERROR"
		)
		super().__init__(message=message, tool_slug=tool_slug, error_code=final_error_code,
						 details=full_details, cause=cause)
		self.component=f"{resolver_type.title()}Resolver"


class LLMInvocationError(ToolExecutionError):
	"""Error during LLM invocation."""
	
	def __init__(self, message: str, *, model: Optional[str] = None, tool_slug: Optional[str] = None,
				 error_code: str = "LLM_INVOCATION_ERROR", details: Optional[Dict[str, Any]] = None,
				 cause: Optional[Exception] = None):
		self.model=model
		
		full_details=details or {}
		if model:
			full_details["model"]=model
		
		super().__init__(message=message, tool_slug=tool_slug, error_code=error_code, details=full_details, cause=cause)
		self.component="LLMClient"


class InputValidationError(ToolExecutionError):
	"""Error during input validation."""
	
	def __init__(self, message: str, *, tool_slug: Optional[str] = None, field: Optional[str] = None,
				 expected_type: Optional[str] = None, details: Optional[Dict[str, Any]] = None):
		self.field=field
		self.expected_type=expected_type
		
		full_details=details or {}
		if field:
			full_details["field"]=field
		if expected_type:
			full_details["expected_type"]=expected_type
		
		super().__init__(message=message, tool_slug=tool_slug, error_code="INPUT_VALIDATION_ERROR",
						 details=full_details)
		self.component="InputValidator"


class ToolNotFoundError(ToolExecutionError):
	"""Tool not found in registry."""
	
	def __init__(self, tool_slug: str, details: Optional[Dict[str, Any]] = None):
		super().__init__(message=f"Tool not found: {tool_slug}", tool_slug=tool_slug, error_code="TOOL_NOT_FOUND",
						 details=details)
		self.component="ToolRegistry"


class ToolAccessDeniedError(ToolExecutionError):
	"""Access denied to tool (tier or vertical mismatch)."""
	
	def __init__(self, message: str, *, tool_slug: str, required_tier: Optional[str] = None,
				 required_vertical: Optional[str] = None, business_tier: Optional[str] = None,
				 business_vertical: Optional[str] = None, details: Optional[Dict[str, Any]] = None):
		full_details=details or {}
		if required_tier:
			full_details["required_tier"]=required_tier
		if required_vertical:
			full_details["required_vertical"]=required_vertical
		if business_tier:
			full_details["business_tier"]=business_tier
		if business_vertical:
			full_details["business_vertical"]=business_vertical
		
		super().__init__(message=message, tool_slug=tool_slug, error_code="TOOL_ACCESS_DENIED", details=full_details)
		self.component="ToolAccessControl"


class ToolDisabledError(ToolExecutionError):
	"""Tool is disabled."""
	
	def __init__(self, tool_slug: str, details: Optional[Dict[str, Any]] = None):
		super().__init__(message=f"Tool is disabled: {tool_slug}", tool_slug=tool_slug, error_code="TOOL_DISABLED",
						 details=details)
		self.component="ToolRegistry"
