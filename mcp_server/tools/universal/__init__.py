"""
Universal Tools
===============

Tools that work across ALL business domains.
"""

from mcp_server.tools.universal.business_info import BusinessInfoTool
from mcp_server.tools.universal.faqs import FAQSearchTool
from mcp_server.tools.universal.policies import PoliciesTools
from mcp_server.tools.universal.promotions import PromotionsTool

__all__ = [
    "BusinessInfoTool",
    "FAQSearchTool", 
    "PoliciesTools",
    "PromotionsTool",
]
