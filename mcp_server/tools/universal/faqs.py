"""
FAQ Search Tool
===============

Universal tool to search FAQs.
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

class FAQSearchInput(BaseModel):
    """Input for FAQ search"""
    business_id: str = Field(description="Business identifier")
    query: Optional[str] = Field(default=None, description="Search term for FAQs")


class FAQ(BaseModel):
    """FAQ item"""
    question: str
    answer: str
    category: str = "general"


class FAQSearchOutput(BaseModel):
    """Output for FAQ search"""
    faqs: List[FAQ]
    total_count: int


# =============================================================================
# TOOL
# =============================================================================

@register_tool
class FAQSearchTool(BaseTool):
    """Search frequently asked questions"""
    
    name = "search_faqs"
    description = "Search frequently asked questions for any business. Works for all domains."
    
    @property
    def input_model(self):
        return FAQSearchInput
    
    @property
    def output_model(self):
        return FAQSearchOutput
    
    async def execute(self, business_id: str, query: Optional[str] = None) -> FAQSearchOutput:
        """Search FAQs"""
        business = BusinessRegistry.get_business(business_id)
        if not business:
            return FAQSearchOutput(faqs=[], total_count=0)
        
        faqs = await DataAdapter.get_faqs(business_id, query)
        
        faq_items = [
            FAQ(
                question=faq.get("question", ""),
                answer=faq.get("answer", ""),
                category=faq.get("category", "general"),
            )
            for faq in faqs
        ]
        
        return FAQSearchOutput(faqs=faq_items, total_count=len(faq_items))


# Register metadata
register_tool_metadata(
    name="search_faqs",
    description="Search frequently asked questions for any business",
    layer=ToolLayer.UNIVERSAL,
    layer_path="universal",
    module_path="mcp_server.tools.universal.faqs",
    tags=["faq", "questions", "help", "search"]
)
