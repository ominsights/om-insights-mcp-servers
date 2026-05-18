"""OmInsights MCP Server entrypoint.

The app module stays intentionally thin: it parses CLI/env transport options
and delegates bootstrap, lifespan, and runtime wiring to named modules.
"""

import argparse
import os

from mcp_server.bootstrap.app_factory import create_mcp_server
from mcp_server.bootstrap.database import get_database_name, get_mongodb_uri
from mcp_server.bootstrap.lifespan import create_streamable_http_app, server_lifespan
from mcp_server.bootstrap.transport import normalize_transport, run_streamable_http_transport


def main() -> None:
	"""Run the MCP server."""
	parser = argparse.ArgumentParser(description="OmInsights MCP Server")
	parser.add_argument(
		"--transport",
		default=os.getenv("MCP_TRANSPORT", "streamable-http"),
		help="Transport type: http or streamable-http (default: streamable-http)",
	)
	parser.add_argument("--port", type=int, default=int(os.getenv("MCP_PORT", "8001")), help="Port number")
	parser.add_argument("--host", default=os.getenv("MCP_HOST", "0.0.0.0"), help="Bind host")

	args = parser.parse_args()
	try:
		transport = normalize_transport(args.transport)
	except ValueError as exc:
		parser.error(str(exc))

	mcp = create_mcp_server(port=args.port, host=args.host)

	print(f"\n{'=' * 60}")
	print("  OmInsights MCP Server v2.1.0")
	print(f"  Transport: {transport}")
	print(f"  Port: {args.port}")
	print(f"  Host: {args.host}")
	print(f"  Database: {get_database_name()}")
	print(f"  MCP URL: http://0.0.0.0:{args.port}/mcp")
	print(f"{'=' * 60}\n")

	run_streamable_http_transport(mcp)


__all__ = [
	"create_mcp_server",
	"create_streamable_http_app",
	"get_database_name",
	"get_mongodb_uri",
	"normalize_transport",
	"run_streamable_http_transport",
	"server_lifespan",
]


if __name__ == "__main__":
	main()
