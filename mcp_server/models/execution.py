"""
Tool Execution Models
=====================

Execution logs for analytics, debugging, and billing.
Every tool execution is logged.
"""

from datetime import datetime, timezone
from typing import Optional, Dict, Any

from pydantic import Field

from shared_layer.model import MongoModel


class ToolExecution(MongoModel):
	"""
	Tool execution log entry.
	
	Every tool execution is logged for:
	- Analytics: Which tools are popular?
	- Performance: Which tools are slow?
	- Billing: Per-execution pricing possible
	- Debugging: What went wrong?
	- Learning: What queries fail?
	"""
	
	_mongo_id_field="execution_id"
	
	# Execution Context
	execution_id: str=Field(..., description="Unique execution ID")
	tool_id: str=Field(..., description="Tool that was executed")
	tool_slug: str=Field(..., description="Tool slug (denormalized)")
	business_id: Optional[str]=Field(None, description="Business that executed (primary identifier)")
	user_id: Optional[str]=Field(None, description="User who executed (secondary identifier)")
	query_id: Optional[str]=Field(None, description="Query that triggered this execution")
	session_id: Optional[str]=Field(None, description="Session context")
	trace_id: Optional[str]=Field(None, description="Cross-service trace identifier")
	idempotency_key: Optional[str]=Field(None, description="Client retry correlation key")
	
	# Input/Output
	input: Dict[str, Any]=Field(..., description="Input parameters")
	output_summary: Optional[str]=Field(None, description="Brief summary of output")
	output_size_bytes: int=Field(default=0, description="Size of full output")
	
	# Execution Result
	success: bool=Field(..., description="Whether execution succeeded")
	error_message: Optional[str]=Field(None, description="Error message if failed")
	error_type: Optional[str]=Field(None, description="Exception type if failed")
	
	# Performance
	latency_ms: int=Field(..., description="Execution time in ms")
	tokens_used: int=Field(default=0, description="LLM tokens used (for TEMPLATE tools)")
	cost_usd: float=Field(default=0.0, description="Estimated cost in USD")
	
	# Metadata
	implementation_type: str=Field(..., description="Tool type: native, template, composite, external")
	model_used: Optional[str]=Field(None, description="LLM model used (for TEMPLATE tools)")
	
	# Timestamp
	executed_at: datetime=Field(default_factory=lambda: datetime.now(timezone.utc), description="Execution timestamp")
