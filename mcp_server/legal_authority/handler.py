"""Native MCP handler for provider-backed legal authority search."""

from __future__ import annotations

from typing import Any, Dict

from mcp_server.executor.handlers.native_handler_base import NativeToolHandlerBase
from mcp_server.legal_authority.models import LegalAuthorityQuery
from mcp_server.legal_authority.protocols import LegalAuthorityProviderProtocol
from shared_layer.logging import log_operation


class LegalAuthoritySearchHandler(NativeToolHandlerBase):
	"""Search legal authorities through the configured provider."""

	def __init__(self, *, provider: LegalAuthorityProviderProtocol):
		super().__init__()
		self._provider = provider

	@property
	def slug(self) -> str:
		return "legal_authority_search"

	@log_operation(component="LegalAuthoritySearchHandler")
	async def execute(self, context: Dict[str, Any], input_data: Dict[str, Any]) -> Dict[str, Any]:
		query = self._query_from_input(input_data)
		request_id = str(context.get("trace_id") or context.get("query_id") or "legal-authority-search")
		response = await self._provider.search(query, request_id=request_id)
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

	def _query_from_input(self, input_data: Dict[str, Any]) -> LegalAuthorityQuery:
		raw = input_data.get("legal_research_query") or input_data.get("query") or {}
		if isinstance(raw, str):
			primary_query = raw.strip()
			alternative_queries: list[str] = []
			jurisdiction = "india"
			court_level = str(input_data.get("court_level") or "all")
			acts_sections: list[str] = []
			legal_issues: list[str] = []
			result_limit = input_data.get("limit")
		elif isinstance(raw, dict):
			primary_query = str(raw.get("primary_query") or raw.get("query") or input_data.get("query") or "").strip()
			alternative_queries = self._string_list(raw.get("alternative_queries"))
			jurisdiction = str(raw.get("jurisdiction") or "india").strip() or "india"
			court_level = str(raw.get("court_level") or "all").strip() or "all"
			acts_sections = self._string_list(raw.get("acts_sections"))
			legal_issues = self._string_list(raw.get("legal_issues"))
			result_limit = raw.get("result_limit") or input_data.get("limit")
		else:
			primary_query = str(input_data.get("query") or "").strip()
			alternative_queries = []
			jurisdiction = "india"
			court_level = "all"
			acts_sections = []
			legal_issues = []
			result_limit = input_data.get("limit")
		if not primary_query:
			primary_query = "Indian legal precedents"
		return LegalAuthorityQuery(
			primary_query=primary_query[:500],
			alternative_queries=alternative_queries[:3],
			jurisdiction=jurisdiction[:80],
			court_level=court_level[:80],
			acts_sections=acts_sections[:12],
			legal_issues=legal_issues[:12],
			result_limit=self._positive_int(result_limit),
		)

	@staticmethod
	def _string_list(value: Any) -> list[str]:
		if isinstance(value, list):
			return [str(item).strip() for item in value if str(item or "").strip()]
		if value:
			return [str(value).strip()]
		return []

	@staticmethod
	def _positive_int(value: Any) -> int | None:
		try:
			parsed = int(value)
		except (TypeError, ValueError):
			return None
		return parsed if parsed > 0 else None
