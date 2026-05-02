#!/bin/bash
# Start MCP Server

# Set runtime variables via the caller's shell or a secret manager-backed export step.
export MONGODB_URI="${MONGODB_URI:-}"
export MCP_MONGODB_DATABASE="${MCP_MONGODB_DATABASE:-mcp-server}"
export MCP_TRANSPORT="${MCP_TRANSPORT:-streamable-http}"
export MCP_PORT="${MCP_PORT:-8001}"
export AWS_REGION="${AWS_REGION:-ap-south-1}"

# Start the primary MCP server
python3 -m mcp_server.app --transport "${MCP_TRANSPORT}" --port "${MCP_PORT}"
