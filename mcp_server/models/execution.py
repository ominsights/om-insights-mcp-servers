"""
Tool Execution Models
=====================

Execution logs for analytics, debugging, and billing.
Every tool execution is logged.
"""

from datetime import datetime
from typing import Optional, Dict, Any

from pydantic import BaseModel, Field


class ToolExecution(BaseModel):
    """
    Tool execution log entry.
    
    Every tool execution is logged for:
    - Analytics: Which tools are popular?
    - Performance: Which tools are slow?
    - Billing: Per-execution pricing possible
    - Debugging: What went wrong?
    - Learning: What queries fail?
    """
    
    # Execution Context
    execution_id: str = Field(..., description="Unique execution ID")
    tool_id: str = Field(..., description="Tool that was executed")
    tool_slug: str = Field(..., description="Tool slug (denormalized)")
    user_id: str = Field(..., description="User who executed")
    query_id: Optional[str] = Field(
        None,
        description="Query that triggered this execution"
    )
    session_id: Optional[str] = Field(
        None,
        description="Session context"
    )
    
    # Input/Output
    input: Dict[str, Any] = Field(
        ...,
        description="Input parameters"
    )
    output_summary: Optional[str] = Field(
        None,
        description="Brief summary of output"
    )
    output_size_bytes: int = Field(
        default=0,
        description="Size of full output"
    )
    
    # Execution Result
    success: bool = Field(..., description="Whether execution succeeded")
    error_message: Optional[str] = Field(
        None,
        description="Error message if failed"
    )
    error_type: Optional[str] = Field(
        None,
        description="Exception type if failed"
    )
    
    # Performance
    latency_ms: int = Field(..., description="Execution time in ms")
    tokens_used: int = Field(
        default=0,
        description="LLM tokens used (for TEMPLATE tools)"
    )
    cost_usd: float = Field(
        default=0.0,
        description="Estimated cost in USD"
    )
    
    # Metadata
    implementation_type: str = Field(
        ...,
        description="Tool type: native, template, composite, external"
    )
    model_used: Optional[str] = Field(
        None,
        description="LLM model used (for TEMPLATE tools)"
    )
    
    # Timestamp
    executed_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="Execution timestamp"
    )

    def to_mongo_dict(self) -> Dict[str, Any]:
        """Convert to MongoDB document format."""
        data = self.model_dump()
        data["_id"] = self.execution_id
        return data

    @classmethod
    def from_mongo_dict(cls, data: Dict[str, Any]) -> "ToolExecution":
        """Create from MongoDB document."""
        if "_id" in data:
            data["execution_id"] = data.pop("_id")
        return cls(**data)
