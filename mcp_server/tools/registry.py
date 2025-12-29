"""
Tool Metadata Registry
======================

Central registry for tool metadata and layer mappings.
Provides introspection into which tools belong to which layers.

Usage:
    from mcp_server.tools.registry import ToolMetadata, get_tools_by_layer
    
    # Get all universal tools
    universal = get_tools_by_layer("universal")
    
    # Get food_beverage domain tools
    fb_tools = get_tools_by_layer("food_beverage")
    
    # Get cafe subdomain tools
    cafe_tools = get_tools_by_layer("food_beverage/cafe")
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Set


class ToolLayer(str, Enum):
    """Tool layer types"""
    UNIVERSAL = "universal"
    DOMAIN = "domain"
    SUBDOMAIN = "subdomain"
    CUSTOM = "custom"


@dataclass
class ToolMetadata:
    """Metadata for a registered tool"""
    name: str
    description: str
    layer: ToolLayer
    layer_path: str  # e.g., "universal", "food_beverage", "food_beverage/cafe"
    module_path: str  # e.g., "mcp_server.tools.universal.business_info"
    domain: Optional[str] = None
    subdomain: Optional[str] = None
    business_id: Optional[str] = None  # For custom tools
    tags: List[str] = field(default_factory=list)

    def matches_layer(self, layer_path: str) -> bool:
        """Check if tool belongs to a layer path"""
        return self.layer_path == layer_path or self.layer_path.startswith(f"{layer_path}/")


# Global metadata registry
_tool_metadata: Dict[str, ToolMetadata] = {}

# Layer to tools mapping (for quick lookup)
_layer_tools: Dict[str, Set[str]] = {}


def register_tool_metadata(name: str, description: str, layer: ToolLayer, layer_path: str, module_path: str,
        domain: Optional[str] = None, subdomain: Optional[str] = None, business_id: Optional[str] = None,
        tags: Optional[List[str]] = None) -> ToolMetadata:
    """
    Register tool metadata.
    
    Called by tool modules to register their metadata.
    """
    metadata = ToolMetadata(name=name, description=description, layer=layer, layer_path=layer_path,
        module_path=module_path, domain=domain, subdomain=subdomain, business_id=business_id, tags=tags or [])

    _tool_metadata[name] = metadata

    # Add to layer mapping
    if layer_path not in _layer_tools:
        _layer_tools[layer_path] = set()
    _layer_tools[layer_path].add(name)

    return metadata


def get_tool_metadata(name: str) -> Optional[ToolMetadata]:
    """Get metadata for a specific tool"""
    return _tool_metadata.get(name)


def get_all_tool_metadata() -> Dict[str, ToolMetadata]:
    """Get all tool metadata"""
    return _tool_metadata.copy()


def get_tools_by_layer(layer_path: str) -> List[str]:
    """
    Get tool names for a specific layer.
    
    Args:
        layer_path: Layer path (e.g., "universal", "food_beverage", "food_beverage/cafe")
    
    Returns:
        List of tool names in that layer
    """
    return list(_layer_tools.get(layer_path, set()))


def get_tools_for_business(domain: str, subdomain: Optional[str] = None, custom_tools: Optional[List[str]] = None,
        disabled_tools: Optional[List[str]] = None) -> List[str]:
    """
    Compute enabled tools for a business based on layers.
    
    This is a helper that mirrors the ToolRegistry logic but uses
    the metadata registry instead of SSM/file.
    
    Args:
        domain: Business domain
        subdomain: Business subdomain
        custom_tools: Business-specific additions
        disabled_tools: Business-specific exclusions
    
    Returns:
        List of enabled tool names
    """
    tools = set()

    # Layer 1: Universal
    tools.update(_layer_tools.get("universal", set()))

    # Layer 2: Domain
    tools.update(_layer_tools.get(domain, set()))

    # Layer 3: Subdomain
    if subdomain:
        tools.update(_layer_tools.get(f"{domain}/{subdomain}", set()))

    # Layer 4: Custom additions
    if custom_tools:
        tools.update(custom_tools)

    # Remove disabled
    if disabled_tools:
        tools -= set(disabled_tools)

    return sorted(list(tools))


def get_layer_summary() -> Dict[str, List[str]]:
    """
    Get summary of all layers and their tools.
    
    Returns:
        Dict of {layer_path: [tool_names]}
    """
    return {path: sorted(list(tools)) for path, tools in _layer_tools.items()}


def print_tool_tree():
    """Print a tree view of all tools by layer (for debugging)"""
    print("\n📦 Tool Registry")
    print("=" * 50)

    # Group by layer type
    universal = []
    domains = {}
    subdomains = {}
    custom = []

    for name, meta in _tool_metadata.items():
        if meta.layer == ToolLayer.UNIVERSAL:
            universal.append(name)
        elif meta.layer == ToolLayer.DOMAIN:
            if meta.domain not in domains:
                domains[meta.domain] = []
            domains[meta.domain].append(name)
        elif meta.layer == ToolLayer.SUBDOMAIN:
            key = f"{meta.domain}/{meta.subdomain}"
            if key not in subdomains:
                subdomains[key] = []
            subdomains[key].append(name)
        elif meta.layer == ToolLayer.CUSTOM:
            custom.append(name)

    # Print tree
    print("\n🌍 Universal (all businesses)")
    for tool in sorted(universal):
        print(f"  └── {tool}")

    print("\n🏢 Domains")
    for domain, tools in sorted(domains.items()):
        print(f"  └── {domain}/")
        for tool in sorted(tools):
            print(f"      └── {tool}")

    print("\n🏪 Subdomains")
    for path, tools in sorted(subdomains.items()):
        print(f"  └── {path}/")
        for tool in sorted(tools):
            print(f"      └── {tool}")

    if custom:
        print("\n⚙️ Custom (business-specific)")
        for tool in sorted(custom):
            print(f"  └── {tool}")

    print("\n" + "=" * 50)
    print(f"Total: {len(_tool_metadata)} tools")
