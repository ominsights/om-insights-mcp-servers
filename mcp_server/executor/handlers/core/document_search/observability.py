"""Observability helpers for document search."""

import hashlib

from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.handlers.document-search")


def current_logger():
	"""Return the public package logger so existing monkeypatch seams still work."""
	try:
		from mcp_server.executor.handlers.core import document_search as package
		patched = getattr(package, "logger", None)
		if patched is not None and patched is not logger:
			return patched
	except Exception:
		pass
	return logger


def query_log_meta(query: str) -> dict:
	"""Return safe observability fields for a user query; never raw text."""
	return {
		"query_hash": hashlib.sha256(query.encode("utf-8")).hexdigest()[:16],
		"query_length": len(query),
		"query_token_est": max(1, len(query) // 4),
	}
