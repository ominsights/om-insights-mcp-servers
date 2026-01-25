"""
Registry Module
===============

Central registries for domains and businesses.
This is the configuration layer that enables multi-tenant scaling.

Components:
- domain_registry: Defines supported business domains (F&B, Retail, Services)
- business_registry: Manages individual business configurations

Why This Exists:
- Horizontal Scaling: Add N businesses without code changes
- Vertical Scaling: Add new domains with minimal new tools
- Configuration-Driven: Business differences handled via config, not code
"""

from mcp_server.registry.domain_registry import (
    DOMAIN_REGISTRY,
    DataSourceType,
    get_domain,
    get_domain_tools,
    get_all_domains,
)

from mcp_server.registry.business_registry import (
    BusinessRegistry,
    BusinessConfig,
)

__all__ = [
    "DOMAIN_REGISTRY",
    "DataSourceType",
    "get_domain",
    "get_domain_tools",
    "get_all_domains",
    "BusinessRegistry",
    "BusinessConfig",
]
