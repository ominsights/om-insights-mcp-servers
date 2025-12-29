"""
Policies Tool
=============

Universal tool to get business policies.
Works for all domains.

Layer: universal
Enabled for: All businesses
"""

from typing import List, Optional
from pydantic import BaseModel, Field

from mcp_server.tools.base import BaseTool, register_tool
from mcp_server.tools.registry import register_tool_metadata, ToolLayer
from mcp_server.registry.business_registry import BusinessRegistry
from mcp_server.adapters.data_adapter import DataAdapter


# =============================================================================
# MODELS
# =============================================================================

class PolicyInput(BaseModel):
    """Input for policies tool"""
    business_id: str = Field(description="Business identifier")
    policy_type: Optional[str] = Field(default=None, description="Policy type (refund_policy, etc.)")


class Policy(BaseModel):
    """Policy item"""
    type: str
    content: str


class PolicyOutput(BaseModel):
    """Output for policies tool"""
    policies: List[Policy]


# =============================================================================
# TOOL
# =============================================================================

@register_tool
class PoliciesTools(BaseTool):
    """Get business policies"""
    
    name = "get_policies"
    description = "Get business policies (refund, cancellation, delivery, etc.). Works for all domains."
    
    @property
    def input_model(self):
        return PolicyInput
    
    @property
    def output_model(self):
        return PolicyOutput
    
    async def execute(self, business_id: str, policy_type: Optional[str] = None) -> PolicyOutput:
        """Get policies"""
        business = BusinessRegistry.get_business(business_id)
        if not business:
            return PolicyOutput(policies=[])
        
        policies = await DataAdapter.get_policies(business_id, policy_type)
        
        policy_items = [
            Policy(type=p.get("type", ""), content=p.get("content", ""))
            for p in policies
        ]
        
        return PolicyOutput(policies=policy_items)


# Register metadata
register_tool_metadata(
    name="get_policies",
    description="Get business policies (refund, cancellation, delivery, etc.)",
    layer=ToolLayer.UNIVERSAL,
    layer_path="universal",
    module_path="mcp_server.tools.universal.policies",
    tags=["policy", "refund", "cancellation", "terms"]
)
