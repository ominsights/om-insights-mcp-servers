#!/usr/bin/env python3
"""
List Tools Script
=================

Displays all registered tools organized by layer.
Useful for understanding what tools are available and where they belong.

Usage:
    python scripts/list_tools.py
    python scripts/list_tools.py --json
    python scripts/list_tools.py --layer food_beverage
"""

import argparse
import json
import sys
import os

# Add parent to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Import tools module to trigger registration
import mcp_server.tools  # noqa: F401

from mcp_server.tools import get_all_tools, get_tool_names
from mcp_server.tools.registry import (
    get_all_tool_metadata,
    get_tools_by_layer,
    get_layer_summary,
    print_tool_tree,
    ToolLayer,
)


def print_json_output():
    """Print tools as JSON"""
    metadata = get_all_tool_metadata()
    output = {
        "tools": [
            {
                "name": m.name,
                "description": m.description,
                "layer": m.layer.value,
                "layer_path": m.layer_path,
                "domain": m.domain,
                "subdomain": m.subdomain,
                "tags": m.tags,
            }
            for m in metadata.values()
        ],
        "layers": get_layer_summary(),
        "total_count": len(metadata),
    }
    print(json.dumps(output, indent=2))


def print_layer_tools(layer_path: str):
    """Print tools for a specific layer"""
    tools = get_tools_by_layer(layer_path)
    metadata = get_all_tool_metadata()
    
    print(f"\n📦 Tools in layer: {layer_path}")
    print("=" * 50)
    
    if not tools:
        print("  (no tools in this layer)")
        return
    
    for tool_name in sorted(tools):
        meta = metadata.get(tool_name)
        if meta:
            print(f"  └── {tool_name}")
            print(f"      {meta.description[:60]}...")
            if meta.tags:
                print(f"      Tags: {', '.join(meta.tags)}")
        else:
            print(f"  └── {tool_name} (no metadata)")
    
    print(f"\nTotal: {len(tools)} tools")


def print_summary():
    """Print summary of all layers"""
    summary = get_layer_summary()
    
    print("\n📊 Layer Summary")
    print("=" * 50)
    
    for layer_path, tools in sorted(summary.items()):
        print(f"  {layer_path}: {len(tools)} tools")
        for tool in tools:
            print(f"    └── {tool}")
    
    print(f"\nTotal layers: {len(summary)}")
    print(f"Total tools: {sum(len(t) for t in summary.values())}")


def main():
    parser = argparse.ArgumentParser(description="List registered MCP tools")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    parser.add_argument("--layer", type=str, help="Show tools for specific layer")
    parser.add_argument("--summary", action="store_true", help="Show layer summary")
    
    args = parser.parse_args()
    
    if args.json:
        print_json_output()
    elif args.layer:
        print_layer_tools(args.layer)
    elif args.summary:
        print_summary()
    else:
        # Default: print tree view
        print_tool_tree()
        print("\nUse --json for JSON output, --layer <path> for specific layer, --summary for overview")


if __name__ == "__main__":
    main()
