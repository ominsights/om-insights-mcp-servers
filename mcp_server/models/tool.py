"""
Tool Models
===========

Tool definitions stored in MongoDB - "Tools as Data".
This is the core of our business model.

Four implementation types:
- NATIVE: Complex Python logic (vector search, multi-step)
- TEMPLATE: LLM prompt wrappers (add without deploy!)
- COMPOSITE: Chain of other tools
- EXTERNAL: Third-party API calls
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional, Dict, Any, List, Union, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from shared_layer.model import MongoModel


class ToolImplementationType(str, Enum):
	"""Tool implementation types."""
	NATIVE="native"  # Python code handler
	TEMPLATE="template"  # LLM prompt template
	COMPOSITE="composite"  # Chain of tools
	EXTERNAL="external"  # External API call


class NativeImplementation(BaseModel):
	"""Native tool implementation details."""
	type: Literal["native"]="native"
	handler: str=Field(..., description="Registered native handler slug, e.g. document_search")


class TemplateImplementation(BaseModel):
	"""Template (LLM prompt) tool implementation."""
	type: Literal["template"]="template"
	prompt_template: str=Field(..., description="Prompt template with {placeholders}")
	model: str=Field(default="anthropic.claude-3-haiku-20240307-v1:0", description="LLM model to use")
	max_tokens: int=Field(default=1000, description="Max output tokens")
	temperature: float=Field(default=0.3, description="LLM temperature")
	system_prompt: Optional[str]=Field(None, description="Optional system prompt")


class CompositeStep(BaseModel):
	"""A step in a composite tool."""
	tool: str=Field(..., description="Tool slug to execute")
	input_map: Dict[str, str]=Field(...,
									description="Map input fields: {'query': '$.query', 'doc_id': '$.steps[0].results[0].id'}")
	condition: Optional[str]=Field(None, description="Optional condition to execute this step")


class CompositeImplementation(BaseModel):
	"""Composite (tool chain) implementation."""
	type: Literal["composite"]="composite"
	steps: List[CompositeStep]=Field(..., description="Ordered list of tool steps")
	output_map: Optional[Dict[str, str]]=Field(None, description="Map final output from step results")


class ExternalImplementation(BaseModel):
	"""External API tool implementation."""
	type: Literal["external"]="external"
	endpoint: str=Field(..., description="API endpoint URL")
	method: str=Field(default="POST", description="HTTP method")
	headers: Dict[str, str]=Field(default_factory=dict, description="Request headers (can use ${ENV_VAR} syntax)")
	request_template: Dict[str, Any]=Field(..., description="Request body template with JSONPath mappings")
	response_map: Dict[str, str]=Field(..., description="Map response fields to output")
	timeout_seconds: int=Field(default=30, description="Request timeout")


# Union type for implementation
ToolImplementation=Union[NativeImplementation, TemplateImplementation, CompositeImplementation, ExternalImplementation]


class ToolAnalytics(BaseModel):
	"""Tool usage analytics (updated by system)."""
	
	total_executions: int=Field(default=0, description="All-time executions")
	executions_this_month: int=Field(default=0, description="This month's executions")
	total_successes: int=Field(default=0, description="All-time successful executions")
	total_latency_ms: int=Field(default=0, description="All-time cumulative execution latency")
	success_rate: float=Field(default=1.0, description="Derived success rate 0-1")
	avg_latency_ms: float=Field(default=0.0, description="Derived average latency")
	last_executed_at: Optional[datetime]=Field(None, description="Last execution time")

	@model_validator(mode="before")
	@classmethod
	def _backfill_raw_counters(cls, data: Any) -> Any:
		"""Infer raw counters from legacy pre-computed fields when needed."""
		if not isinstance(data, dict):
			return data
		values=dict(data)
		total=int(values.get("total_executions") or 0)
		if total > 0 and "total_successes" not in values:
			values["total_successes"]=int(round(float(values.get("success_rate", 1.0) or 0.0) * total))
		if total > 0 and "total_latency_ms" not in values:
			values["total_latency_ms"]=int(round(float(values.get("avg_latency_ms", 0.0) or 0.0) * total))
		return values

	@model_validator(mode="after")
	def _derive_rates(self) -> "ToolAnalytics":
		"""Expose rates from atomic counters instead of stored read-modify-write values."""
		if self.total_executions <= 0:
			self.success_rate=1.0
			self.avg_latency_ms=0.0
			return self
		successes=max(0, min(self.total_successes, self.total_executions))
		self.success_rate=successes / self.total_executions
		self.avg_latency_ms=max(0, self.total_latency_ms) / self.total_executions
		return self


class Tool(MongoModel):
	"""
	Tool definition entity - "Tools as Data".
	
	This is the core of our business model. Tools are stored in MongoDB,
	not hardcoded. This allows:
	- Adding TEMPLATE tools without code deploy
	- Full analytics on every tool
	- A/B testing tools
	- Versioning and deprecation
	"""
	
	_mongo_id_field="tool_id"
	
	# Identity
	tool_id: str=Field(..., description="Unique tool ID")
	name: str=Field(..., description="Display name")
	slug: str=Field(..., description="URL-safe identifier")
	description: str=Field(..., description="Full description for LLM")
	short_description: str=Field(..., description="Short description for UI cards")
	version: str=Field(default="1.0.0", description="Semantic version")
	
	# Classification
	vertical: str=Field(default="all", description="Vertical: all, legal, ca, consulting")
	category: str=Field(..., description="Category: search, analysis, generation, lookup")
	tier: str=Field(default="free", description="Tier: free, pro, enterprise")
	tags: List[str]=Field(default_factory=list, description="Searchable tags")
	
	# LLM Selection Guidance (helps LLM pick the right tool)
	# Philosophy: INCLUSIVE not RESTRICTIVE - help LLM match more queries, not fewer
	usage_examples: List[str]=Field(default_factory=list,
		description="Example queries that work well with this tool (not exhaustive, just representative)")
	selection_hint: Optional[str]=Field(None,
		description="Brief hint for LLM: what kind of queries this tool handles well")
	similar_tools_note: Optional[str]=Field(None,
		description="Disambiguation: how this differs from similar tools (e.g., 'Unlike X, this tool...')")
	
	# Execution Guidance
	output_format_hint: str=Field(default="auto",
		description="Expected output shape: auto, structured_report, bullet_points, table, narrative")
	success_criteria: Optional[str]=Field(None,
		description="What a successful execution looks like (max 200 chars)")
	
	# UI Display
	icon: str=Field(default="tool", description="Icon name for UI")
	display_order: int=Field(default=100, description="Sort order in UI")
	is_featured: bool=Field(default=False, description="Show prominently")
	
	# Input/Output Schema (JSON Schema format)
	input_schema: Dict[str, Any]=Field(..., description="JSON Schema for input validation")
	output_schema: Optional[Dict[str, Any]]=Field(None, description="JSON Schema for output")
	input_contract: Dict[str, Any]=Field(default_factory=dict,
		description="Declared runtime context this tool can accept from upstream artifacts")
	provides: List[str]=Field(default_factory=list,
		description="Artifact types produced by this tool, used by generic orchestrators")
	requires: List[str]=Field(default_factory=list,
		description="Artifact types this tool can consume when produced earlier in a request")
	output_artifacts: Dict[str, Any]=Field(default_factory=dict,
		description="Artifact extraction metadata keyed by artifact type")
	timeout_class: str=Field(default="standard", description="Execution latency class: fast, standard, or slow")
	side_effect: Literal["none", "read", "write", "external_read", "external_write"]=Field(
		default="read", description="Side-effect class: none, read, write, external_read, external_write")
	contract_role: Literal["consumer", "producer"]=Field(
		default="consumer", description="Whether this tool produces reusable artifacts or only consumes context")
	selection_visibility: Literal["auto_selectable", "query_scoped", "explicit_only", "hidden"]=Field(
		default="auto_selectable", description="How this tool should appear to selectors and explicit invocations")

	@field_validator("side_effect", mode="before")
	@classmethod
	def _normalize_side_effect(cls, v: Any) -> str:
		return str(v).strip().lower() if v else "read"
	
	# Implementation
	implementation: Dict[str, Any]=Field(..., description="Implementation details (type-specific)")

	@field_validator("implementation")
	@classmethod
	def _validate_implementation(cls, value: Dict[str, Any]) -> Dict[str, Any]:
		"""Validate implementation payload while preserving its original dict shape."""
		if not isinstance(value, dict):
			raise ValueError("implementation must be an object")
		impl_type=str(value.get("type", "native")).lower()
		if impl_type=="native":
			NativeImplementation(**value)
		elif impl_type=="template":
			TemplateImplementation(**value)
		elif impl_type=="composite":
			CompositeImplementation(**value)
		elif impl_type=="external":
			ExternalImplementation(**value)
		else:
			raise ValueError(f"unknown implementation type: {impl_type}")
		return value
	
	# State
	enabled: bool=Field(default=True, description="Is tool active")
	deprecated: bool=Field(default=False, description="Is tool deprecated")
	deprecation_message: Optional[str]=Field(None, description="Message shown if deprecated")
	
	# Analytics
	analytics: ToolAnalytics=Field(default_factory=lambda: ToolAnalytics(last_executed_at=None), description="Usage analytics")
	
	# Timestamps
	created_at: datetime=Field(default_factory=lambda: datetime.now(timezone.utc), description="Creation timestamp")
	updated_at: datetime=Field(default_factory=lambda: datetime.now(timezone.utc), description="Last update timestamp")
	created_by: str=Field(default="system", description="Creator: system or admin user_id")
	business_id: Optional[str]=Field(None, description="Owning business for custom tools; empty for system tools")
	
	@property
	def implementation_type(self) -> ToolImplementationType:
		"""Get the implementation type."""
		return ToolImplementationType(self.implementation.get("type", "native"))
	
	def is_available_for_tier(self, user_tier: str) -> bool:
		"""Check if tool is available for a subscription tier."""
		tier_hierarchy={"free": ["free"], "pro": ["free", "pro"], "enterprise": ["free", "pro", "enterprise"]}
		allowed_tiers=tier_hierarchy.get(user_tier, ["free"])
		return self.tier in allowed_tiers
	
	def is_available_for_vertical(self, user_vertical: str) -> bool:
		"""Check if tool is available for a vertical."""
		return self.vertical=="all" or self.vertical==user_vertical
	
	def get_mcp_schema(self) -> Dict[str, Any]:
		"""Get schema in MCP tool format with LLM selection guidance."""
		schema={"name": self.slug, "description": self.description, "inputSchema": self.input_schema}
		# Include selection guidance if available (helps LLM pick right tool)
		if self.usage_examples:
			schema["usage_examples"]=self.usage_examples
		if self.selection_hint:
			schema["selection_hint"]=self.selection_hint
		if self.similar_tools_note:
			schema["similar_tools_note"]=self.similar_tools_note
		if self.tags:
			schema["tags"]=self.tags
		# Execution guidance (only when non-default)
		if self.output_format_hint and self.output_format_hint != "auto":
			schema["output_format_hint"]=self.output_format_hint
		if self.success_criteria:
			schema["success_criteria"]=self.success_criteria
		for key in ("input_contract", "provides", "requires", "output_artifacts",
					"output_schema", "timeout_class", "side_effect", "contract_role", "selection_visibility"):
			value=getattr(self, key, None)
			if value:
				schema[key]=value
		return schema
	
	def to_ui_dict(self) -> Dict[str, Any]:
		"""Get minimal dict for UI display."""
		return {"tool_id": self.tool_id, "name": self.name, "slug": self.slug,
				"short_description": self.short_description, "category": self.category, "tier": self.tier,
				"icon": self.icon, "is_featured": self.is_featured, "vertical": self.vertical, "tags": self.tags,
				"output_format_hint": self.output_format_hint, "success_criteria": self.success_criteria,
				"contract_role": self.contract_role, "selection_visibility": self.selection_visibility,
				"side_effect": self.side_effect, "implementation_type": self.implementation_type.value}

	def to_mongo_dict(self) -> Dict[str, Any]:
		"""Serialize tool while keeping derived analytics fields out of storage."""
		data=super().to_mongo_dict()
		analytics=data.get("analytics")
		if isinstance(analytics, dict):
			analytics.pop("success_rate", None)
			analytics.pop("avg_latency_ms", None)
		return data
