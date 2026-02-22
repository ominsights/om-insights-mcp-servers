"""
OmInsights MCP Server - Main Entry Point
=========================================

Professional Intelligence Tools for Legal and CA verticals.

This is the main entry point for the MCP server. It:
1. Connects to MongoDB
2. Loads tool definitions from the `tools` collection
3. Registers tools with FastMCP
4. Starts the server

Usage:
    python -m mcp_server.main --transport sse --port 8001
    
    # Or with uvicorn for production
    uvicorn mcp_server.main:app --host 0.0.0.0 --port 8001
"""

import argparse
import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from mcp.server.fastmcp import FastMCP
from motor.motor_asyncio import AsyncIOMotorClient

# Configure logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")
logger=logging.getLogger(__name__)

# Global instances
_mcp: FastMCP=None
_db=None
_mongo_client=None


async def init_database():
	"""Initialize MongoDB connection."""
	global _db, _mongo_client
	
	mongodb_uri=os.getenv("MONGODB_URI", "mongodb://localhost:27017")
	database_name=os.getenv("MONGODB_DATABASE", "ominsights")
	
	logger.info(f"Connecting to MongoDB: {mongodb_uri}")
	_mongo_client=AsyncIOMotorClient(mongodb_uri)
	_db=_mongo_client[database_name]
	
	# Verify connection
	try:
		await _mongo_client.admin.command('ping')
		logger.info("MongoDB connection successful")
	except Exception as e:
		logger.error(f"MongoDB connection failed: {e}")
		raise
	
	return _db


async def init_executors(db):
	"""Initialize tool executors."""
	from mcp_server.executor.tool_executor import init_tool_executor
	from mcp_server.executor.template_executor import TemplateExecutor
	from mcp_server.executor.native_executor import NativeExecutor
	
	# Create executors
	template_executor=TemplateExecutor(db)
	native_executor=NativeExecutor(db)
	
	# Initialize main executor
	executor=init_tool_executor(db=db, native_executor=native_executor, template_executor=template_executor)
	
	logger.info("Tool executors initialized")
	return executor


async def register_all_tools(mcp, db):
	"""Register tool gateway with MCP server."""
	from mcp_server.tools.tool_gateway import register_tool_gateway
	
	count=await register_tool_gateway(mcp, db)
	logger.info(f"Registered tool gateway ({count} meta-tools)")
	return count


def create_mcp_server() -> FastMCP:
	"""Create and configure the MCP server."""
	mcp=FastMCP(name="ominsights-tools", version="2.0.0",
		description="Professional Intelligence Tools for Legal and CA professionals")
	return mcp


@asynccontextmanager
async def lifespan(app: FastAPI):
	"""FastAPI lifespan handler for startup/shutdown."""
	global _mcp, _db
	
	logger.info("Starting OmInsights MCP Server...")
	
	# Initialize database
	_db=await init_database()
	
	# Initialize executors
	await init_executors(_db)
	
	# Create MCP server
	_mcp=create_mcp_server()
	
	# Register tools
	await register_all_tools(_mcp, _db)
	
	logger.info("MCP Server ready")
	
	yield
	
	# Cleanup
	logger.info("Shutting down MCP Server...")
	if _mongo_client:
		_mongo_client.close()
	logger.info("Shutdown complete")


# Create FastAPI app with lifespan
app=FastAPI(title="OmInsights MCP Server", description="Professional Intelligence Tools for Legal and CA professionals",
	version="2.0.0", lifespan=lifespan)


@app.get("/health")
async def health_check():
	"""Health check endpoint."""
	return {"status": "healthy", "service": "mcp-server", "version": "2.0.0"}


@app.get("/tools")
async def list_tools():
	"""List all available tools (for debugging)."""
	from mcp_server.registry.tool_registry import get_tool_registry
	
	try:
		registry=get_tool_registry()
		tools=await registry.get_all_tools(enabled_only=True)
		return {"total": len(tools), "tools": [t.to_ui_dict() for t in tools]}
	except Exception as e:
		return {"error": str(e)}


@app.get("/tools/{domain}")
async def list_tools_by_domain(domain: str, tier: str = "free"):
	"""List tools for a specific domain."""
	from mcp_server.registry.tool_registry import get_tool_registry
	
	try:
		registry=get_tool_registry()
		tools=await registry.get_tools_for_business(business_id="api", domain=domain, tier=tier)
		return {"domain": domain, "tier": tier, "total": len(tools), "tools": [t.to_ui_dict() for t in tools]}
	except Exception as e:
		return {"error": str(e)}


def get_mcp() -> FastMCP:
	"""Get the MCP server instance."""
	if _mcp is None:
		raise RuntimeError("MCP server not initialized")
	return _mcp


async def run_sse_server(port: int = 8001):
	"""Run the MCP server with SSE transport."""
	global _mcp, _db
	
	# Initialize
	_db=await init_database()
	await init_executors(_db)
	_mcp=create_mcp_server()
	await register_all_tools(_mcp, _db)
	
	# Run with SSE
	logger.info(f"Starting SSE server on port {port}")
	await _mcp.run_sse_async(port=port)


async def run_stdio_server():
	"""Run the MCP server with stdio transport."""
	global _mcp, _db
	
	# Initialize
	_db=await init_database()
	await init_executors(_db)
	_mcp=create_mcp_server()
	await register_all_tools(_mcp, _db)
	
	# Run with stdio
	logger.info("Starting stdio server")
	await _mcp.run_stdio_async()


def main():
	"""Main entry point."""
	parser=argparse.ArgumentParser(description="OmInsights MCP Server")
	parser.add_argument("--transport", choices=["sse", "stdio"], default="sse", help="Transport type (default: sse)")
	parser.add_argument("--port", type=int, default=8001, help="Port for SSE transport (default: 8001)")
	
	args=parser.parse_args()
	
	if args.transport=="sse":
		asyncio.run(run_sse_server(port=args.port))
	else:
		asyncio.run(run_stdio_server())


if __name__=="__main__":
	main()