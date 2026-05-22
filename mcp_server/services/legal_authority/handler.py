"""Native MCP handler for provider-backed legal authority search."""

from __future__ import annotations

from typing import Any, Dict

from mcp_server.executor.handlers.native_handler_base import NativeToolHandlerBase
from mcp_server.services.legal_authority.input_parser import parse_legal_authority_query
from mcp_server.services.legal_authority.protocols import LegalAuthoritySearchServiceProtocol
from shared_layer.logging import log_operation


class LegalAuthoritySearchHandler(NativeToolHandlerBase):
	"""MCP native handler for legal authority search."""

	def __init__(self, *, service: LegalAuthoritySearchServiceProtocol):
		super().__init__()
		self._service = service

	@property
	def slug(self) -> str:
		return "legal_authority_search"

	@log_operation(component="LegalAuthoritySearchHandler")
	async def execute(self, context: Dict[str, Any], input_data: Dict[str, Any]) -> Dict[str, Any]:
		query = parse_legal_authority_query(input_data)
		request_id = str(context.get("trace_id") or context.get("query_id") or "legal-authority-search")
		response = await self._service.search(query, request_id=request_id)
		authority_results = {
			"schema_version": "authority_results.v1",
			"status": response.status,
			"query": {
				"primary_query": query.primary_query,
				"alternative_queries": query.alternative_queries,
				"jurisdiction": query.jurisdiction,
				"court_level": query.court_level,
				"acts_sections": query.acts_sections,
				"legal_issues": query.legal_issues,
			},
			"results": response.results,
			"warnings": response.warnings,
			"provider_metadata": response.provider_metadata,
		}
		return {
			"status": response.status,
			"authority_results": authority_results,
			"warnings": response.warnings,
			"provider_metadata": response.provider_metadata,
		}
