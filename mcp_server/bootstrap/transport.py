"""MCP transport normalization and Uvicorn launch helpers."""

import os
from typing import Literal

from mcp.server.fastmcp import FastMCP

from mcp_server.bootstrap.lifespan import create_streamable_http_app

TransportName = Literal["streamable-http"]
_STREAMABLE_ALIASES = {"http", "streamable-http", "streamable_http"}


def normalize_transport(raw_transport: str | None) -> TransportName:
	"""Normalize CLI/env transport names into FastMCP-compatible values."""
	transport = (raw_transport or "streamable-http").strip().lower().replace("_", "-")
	if transport in _STREAMABLE_ALIASES:
		return "streamable-http"
	raise ValueError(
		f"Unsupported MCP transport '{raw_transport}'. "
		"Supported transports: http, streamable-http, streamable_http"
	)


def run_streamable_http_transport(mcp: FastMCP) -> None:
	"""Run FastMCP Streamable HTTP at /mcp."""
	import uvicorn

	starlette_app = create_streamable_http_app(mcp)
	config = uvicorn.Config(
		starlette_app,
		host=mcp.settings.host,
		port=mcp.settings.port,
		log_level=mcp.settings.log_level.lower(),
	)
	server = uvicorn.Server(config)
	server.run()


def transport_from_env() -> TransportName:
	"""Return normalized transport from MCP_TRANSPORT."""
	return normalize_transport(os.getenv("MCP_TRANSPORT", "streamable-http"))
