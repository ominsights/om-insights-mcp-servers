"""
Tool Models for Pivot
=====================

Tool definitions stored in MongoDB - "Tools as Data".
This is the core of our business model.

Four implementation types:
- NATIVE: Complex Python logic (vector search, multi-step)
- TEMPLATE: LLM prompt wrappers (add without deploy!)
- COMPOSITE: Chain of other tools
- EXTERNAL: Third-party API calls
"""

from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any, List, Union

from pydantic import BaseModel, Field


class ToolImplementationType(str, Enum):
    """Tool implementation types."""
    NATIVE = "native"          # Python code handler
    TEMPLATE = "template"      # LLM prompt template
    COMPOSITE = "composite"    # Chain of tools
    EXTERNAL = "external"      # External API call


class NativeImplementation(BaseModel):
    """Native tool implementation details."""
    type: str = Field(default="native", const=True)
    handler: str = Field(
        ...,
        description="Python handler path: tools.core.document_search.DocumentSearchTool"
    )


class TemplateImplementation(BaseModel):
    """Template (LLM prompt) tool implementation."""
    type: str = Field(default="template", const=True)
    prompt_template: str = Field(
        ...,
        description="Prompt template with {placeholders}"
    )
    model: str = Field(
        default="anthropic.claude-3-haiku-20240307-v1:0",
        description="LLM model to use"
    )
    max_tokens: int = Field(default=1000, description="Max output tokens")
    temperature: float = Field(default=0.3, description="LLM temperature")
    system_prompt: Optional[str] = Field(
        None,
        description="Optional system prompt"
    )


class CompositeStep(BaseModel):
    """A step in a composite tool."""
    tool: str = Field(..., description="Tool slug to execute")
    input_map: Dict[str, str] = Field(
        ...,
        description="Map input fields: {'query': '$.query', 'doc_id': '$.steps[0].results[0].id'}"
    )
    condition: Optional[str] = Field(
        None,
        description="Optional condition to execute this step"
    )


class CompositeImplementation(BaseModel):
    """Composite (tool chain) implementation."""
    type: str = Field(default="composite", const=True)
    steps: List[CompositeStep] = Field(
        ...,
        description="Ordered list of tool steps"
    )
    output_map: Optional[Dict[str, str]] = Field(
        None,
        description="Map final output from step results"
    )


class ExternalImplementation(BaseModel):
    """External API tool implementation."""
    type: str = Field(default="external", const=True)
    endpoint: str = Field(..., description="API endpoint URL")
    method: str = Field(default="POST", description="HTTP method")
    headers: Dict[str, str] = Field(
        default_factory=dict,
        description="Request headers (can use ${ENV_VAR} syntax)"
    )
    request_template: Dict[str, Any] = Field(
        ...,
        description="Request body template with JSONPath mappings"
    )
    response_map: Dict[str, str] = Field(
        ...,
        description="Map response fields to output"
    )
    timeout_seconds: int = Field(default=30, description="Request timeout")


# Union type for implementation
ToolImplementation = Union[
    NativeImplementation,
    TemplateImplementation,
    CompositeImplementation,
    ExternalImplementation
]



class ToolAnalytics(BaseModel):
    """Tool usage analytics (updated by system)."""
    
    total_executions: int = Field(default=0, description="All-time executions")
    executions_this_month: int = Field(default=0, description="This month's executions")
    success_rate: float = Field(default=1.0, description="Success rate 0-1")
    avg_latency_ms: float = Field(default=0.0, description="Average latency")
    last_executed_at: Optional[datetime] = Field(None, description="Last execution time")


class Tool(BaseModel):
    """
    Tool definition entity - "Tools as Data".
    
    This is the core of our business model. Tools are stored in MongoDB,
    not hardcoded. This allows:
    - Adding TEMPLATE tools without code deploy
    - Full analytics on every tool
    - A/B testing tools
    - Versioning and deprecation
    """
    
    # Identity
    tool_id: str = Field(..., description="Unique tool ID")
    name: str = Field(..., description="Display name")
    slug: str = Field(..., description="URL-safe identifier")
    description: str = Field(..., description="Full description for LLM")
    short_description: str = Field(..., description="Short description for UI cards")
    version: str = Field(default="1.0.0", description="Semantic version")
    
    # Classification
    vertical: str = Field(
        default="all",
        description="Vertical: all, legal, ca, consulting"
    )
    category: str = Field(
        ...,
        description="Category: search, analysis, generation, lookup"
    )
    tier: str = Field(
        default="free",
        description="Tier: free, pro, enterprise"
    )
    tags: List[str] = Field(
        default_factory=list,
        description="Searchable tags"
    )
    
    # UI Display
    icon: str = Field(default="tool", description="Icon name for UI")
    display_order: int = Field(default=100, description="Sort order in UI")
    is_featured: bool = Field(default=False, description="Show prominently")
    
    # Input/Output Schema (JSON Schema format)
    input_schema: Dict[str, Any] = Field(
        ...,
        description="JSON Schema for input validation"
    )
    output_schema: Optional[Dict[str, Any]] = Field(
        None,
        description="JSON Schema for output"
    )
    
    # Implementation
    implementation: Dict[str, Any] = Field(
        ...,
        description="Implementation details (type-specific)"
    )
    
    # State
    enabled: bool = Field(default=True, description="Is tool active")
    deprecated: bool = Field(default=False, description="Is tool deprecated")
    deprecation_message: Optional[str] = Field(
        None,
        description="Message shown if deprecated"
    )
    
    # Analytics
    analytics: ToolAnalytics = Field(
        default_factory=ToolAnalytics,
        description="Usage analytics"
    )
    
    # Timestamps
    created_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="Creation timestamp"
    )
    updated_at: datetime = Field(
        default_factory=datetime.utcnow,
        description="Last update timestamp"
    )
    created_by: str = Field(
        default="system",
        description="Creator: system or admin user_id"
    )

    def to_mongo_dict(self) -> Dict[str, Any]:
        """Convert to MongoDB document format."""
        data = self.model_dump()
        data["_id"] = self.tool_id
        return data

    @classmethod
    def from_mongo_dict(cls, data: Dict[str, Any]) -> "Tool":
        """Create from MongoDB document."""
        if "_id" in data:
            data["tool_id"] = data.pop("_id")
        return cls(**data)
    
    @property
    def implementation_type(self) -> ToolImplementationType:
        """Get the implementation type."""
        return ToolImplementationType(self.implementation.get("type", "native"))
    
    def is_available_for_tier(self, user_tier: str) -> bool:
        """Check if tool is available for a subscription tier."""
        tier_hierarchy = {
            "free": ["free"],
            "pro": ["free", "pro"],
            "enterprise": ["free", "pro", "enterprise"]
        }
        allowed_tiers = tier_hierarchy.get(user_tier, ["free"])
        return self.tier in allowed_tiers
    
    def is_available_for_vertical(self, user_vertical: str) -> bool:
        """Check if tool is available for a vertical."""
        return self.vertical == "all" or self.vertical == user_vertical
    
    def get_mcp_schema(self) -> Dict[str, Any]:
        """Get schema in MCP tool format."""
        return {
            "name": self.slug,
            "description": self.description,
            "inputSchema": self.input_schema
        }
    
    def to_ui_dict(self) -> Dict[str, Any]:
        """Get minimal dict for UI display."""
        return {
            "tool_id": self.tool_id,
            "name": self.name,
            "slug": self.slug,
            "short_description": self.short_description,
            "category": self.category,
            "tier": self.tier,
            "icon": self.icon,
            "is_featured": self.is_featured,
            "vertical": self.vertical,
            "tags": self.tags
        }
