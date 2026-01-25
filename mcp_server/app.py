"""
Context Engine MCP Server
=========================

Entry point for the MCP server.
This file is intentionally thin - just setup and run.

For ECS deployment:
    python -m mcp_server.app --transport sse --port 8000

Environment variables:
    MCP_TRANSPORT: sse, stdio, or streamable-http (default: sse)
    MCP_PORT: Port number (default: 8000)
"""

import argparse
import os

from mcp_server.server.mcp_server import create_mcp_server
from mcp_server.tools import get_all_tools

# Import tools module to trigger registration
import mcp_server.tools  # noqa: F401

# Import MCP wrappers
from mcp_server.tools.mcp_wrappers import register_all_mcp_tools


def main():
    """
    Main entry point.
    
    1. Parse arguments
    2. Create MCP server
    3. Register tools
    4. Run server
    """
    parser = argparse.ArgumentParser(description="Context Engine MCP Server")
    parser.add_argument("--transport", choices=["stdio", "sse", "streamable-http"],
        default=os.getenv("MCP_TRANSPORT", "sse"), help="Transport type (default: sse)")
    parser.add_argument("--port", type=int, default=int(os.getenv("MCP_PORT", "8000")),
        help="Port number (default: 8000)")

    args = parser.parse_args()

    # Create server
    mcp = create_mcp_server()

    # Register all MCP tools
    tool_count = register_all_mcp_tools(mcp)

    # Print startup info
    tools = get_all_tools()
    print(f"✅ Registered {tool_count} MCP tools (from {len(tools)} implementations)")

    print(f"\n{'=' * 60}")
    print(f"  Context Engine MCP Server v3.2.0")
    print(f"  Transport: {args.transport}")
    print(f"  Port: {args.port}")
    if args.transport == "sse":
        print(f"  MCP URL: http://0.0.0.0:{args.port}/sse")
    elif args.transport == "streamable-http":
        print(f"  MCP URL: http://0.0.0.0:{args.port}/mcp")
    print(f"{'=' * 60}\n")

    # Run server
    mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
