"""
Universal Tools
===============

Layer 1: Tools that work for ALL businesses regardless of domain.

Tools:
- get_business_info: Location, hours, contact, amenities
- search_faqs: Frequently asked questions
- get_policies: Refund, cancellation, delivery policies
- get_promotions: Current offers and discounts
"""

# Import modules to trigger @register_tool decorators
from mcp_server.tools.universal import business_info  # noqa: F401
from mcp_server.tools.universal import faqs  # noqa: F401
from mcp_server.tools.universal import policies  # noqa: F401
from mcp_server.tools.universal import promotions  # noqa: F401
