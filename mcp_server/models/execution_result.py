# mcp_server/models/execution_result.py
"""
Execution Result Model
======================

Structured result from tool execution.

Replaces the simple ExecutionResult class in tool_executor.py
with a proper Pydantic model that supports:
- Serialization
- Validation
- Rich metadata
"""

from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any, List

from pydantic import BaseModel, Field


class ExecutionStatus(str, Enum):
	"""Execution status codes."""
	SUCCESS="success"
	FAILED="failed"
	PARTIAL="partial"  # Some steps succeeded (for composite tools)
	TIMEOUT="timeout"
	RATE_LIMITED="rate_limited"


class ExecutionResult(BaseModel):
	"""
	Structured result from tool execution.
	
	Supports both simple success/error and rich metadata
	for analytics, debugging, and billing.
	"""
	
	# Core result
	success: bool=Field(..., description="Whether execution succeeded")
	status: ExecutionStatus=Field(default=ExecutionStatus.SUCCESS, description="Detailed status code")
	data: Dict[str, Any]=Field(default_factory=dict, description="Result data if successful")
	error: Optional[str]=Field(None, description="Error message if failed")
	error_code: Optional[str]=Field(None, description="Error code for programmatic handling")
	error_details: Dict[str, Any]=Field(default_factory=dict, description="Bounded internal error details for callers")
	
	# Performance metrics
	latency_ms: int=Field(default=0, description="Execution time in milliseconds")
	tokens_used: int=Field(default=0, description="LLM tokens used (for template tools)")
	
	# LLM metadata (for template tools)
	model_used: Optional[str]=Field(None, description="LLM model used")
	input_tokens: int=Field(default=0, description="Input tokens (prompt)")
	output_tokens: int=Field(default=0, description="Output tokens (response)")
	
	# Resolver metadata
	resolvers_applied: List[str]=Field(default_factory=list, description="List of resolvers that enriched input")
	
	# Timestamps
	started_at: Optional[datetime]=Field(None, description="Execution start time")
	completed_at: Optional[datetime]=Field(None, description="Execution completion time")
	
	@classmethod
	def success_result(cls, data: Dict[str, Any], *, latency_ms: int = 0, tokens_used: int = 0,
					   model_used: Optional[str] = None,
					   resolvers_applied: Optional[List[str]] = None) -> "ExecutionResult":
		"""Factory for successful result."""
		return cls(success=True, status=ExecutionStatus.SUCCESS, data=data, latency_ms=latency_ms,
				   tokens_used=tokens_used, model_used=model_used, resolvers_applied=resolvers_applied or [],
				   error=None, error_code=None, started_at=None, completed_at=None)
	
	@classmethod
	def error_result(cls, error: str, *, error_code: Optional[str] = None,
					 status: ExecutionStatus = ExecutionStatus.FAILED, latency_ms: int = 0,
					 error_details: Optional[Dict[str, Any]] = None) -> "ExecutionResult":
		"""Factory for error result."""
		return cls(success=False, status=status, error=error, error_code=error_code, latency_ms=latency_ms,
				   model_used=None, started_at=None, completed_at=None, error_details=error_details or {})
	
	def to_dict(self) -> Dict[str, Any]:
		"""Convert to dictionary for API response."""
		if self.success:
			return {"success": True, "data": self.data, "latency_ms": self.latency_ms,
					"tokens_used": self.tokens_used, }
		payload = {"success": False, "error": self.error, "error_code": self.error_code, "latency_ms": self.latency_ms}
		if self.error_details:
			payload["error_details"] = self.error_details
		return payload
	
	def to_legacy_dict(self) -> Dict[str, Any]:
		"""
		Convert to legacy format for backward compatibility.
		
		Matches the old ExecutionResult.to_dict() format.
		"""
		if self.success:
			return {"success": True, "data": self.data, "latency_ms": self.latency_ms}
		return {"success": False, "error": self.error, "latency_ms": self.latency_ms}
