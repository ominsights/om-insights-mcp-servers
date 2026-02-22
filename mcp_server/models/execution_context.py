# mcp_server/models/execution_context.py
"""
Execution Context Model
=======================

Minimal context passed to tool executors.

Design: LEAN - only what's essential for execution.
Context Engine handles conversation context, memory, etc.
MCP Server only needs identity for:
- Document access control
- Execution logging
- Analytics attribution
"""

from typing import Optional, Dict, Any

from pydantic import BaseModel, Field


class ExecutionContext(BaseModel):
	"""
	Minimal execution context for tool execution.
	
	This is intentionally lean. We do NOT include:
	- Conversation history (Context Engine handles this)
	- Business profile (marginal value, context bloat)
	- Related documents (expensive, Phase 2)
	
	We only include what's ESSENTIAL:
	- Identity (who is executing)
	- Tracing (for logging and debugging)
	"""
	
	# Identity - who is executing
	business_id: Optional[str]=Field(None, description="Business executing the tool (primary identifier)")
	user_id: Optional[str]=Field(None, description="User executing the tool (secondary identifier)")
	
	# Tracing - for logging and debugging
	session_id: Optional[str]=Field(None, description="Session context for linking executions")
	query_id: Optional[str]=Field(None, description="Query that triggered this execution")
	execution_id: Optional[str]=Field(None, description="Unique execution ID (set by executor)")
	
	# Access control hints
	business_tier: str=Field(default="free", description="Business subscription tier for access control")
	business_domain: str=Field(default="all", description="Business domain/vertical (legal, ca, etc.)")
	
	@classmethod
	def from_dict(cls, data: Dict[str, Any]) -> "ExecutionContext":
		"""Create from dictionary (backward compatible with old context format)."""
		return cls(business_id=data.get("business_id"), user_id=data.get("user_id"), session_id=data.get("session_id"),
			query_id=data.get("query_id"), execution_id=data.get("execution_id"),
			business_tier=data.get("business_tier", "free"), business_domain=data.get("business_domain", "all"), )
	
	def to_dict(self) -> Dict[str, Any]:
		"""Convert to dictionary for backward compatibility."""
		return {"business_id": self.business_id, "user_id": self.user_id, "session_id": self.session_id,
			"query_id": self.query_id, "execution_id": self.execution_id, "business_tier": self.business_tier,
			"business_domain": self.business_domain, }
	
	def with_execution_id(self, execution_id: str) -> "ExecutionContext":
		"""Return a new context with execution_id set."""
		return self.model_copy(update={"execution_id": execution_id})