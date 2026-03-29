#!/bin/bash
# Start MCP Server

# Set environment variables
export MONGODB_URI="mongodb+srv://ominsights1:xIbYfjmt4lvQebmP@ominsightscluster1.x9cy7ib.mongodb.net/"
export MONGODB_DATABASE="mcp-server"
export MCP_TRANSPORT="sse"
export MCP_PORT="8001"

# Start the pivot MCP server
python3 -m mcp_server.pivot_app --transport sse --port 8001
