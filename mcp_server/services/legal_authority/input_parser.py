"""Parse MCP legal authority tool input into service queries."""

from __future__ import annotations

from typing import Any, Dict

from mcp_server.services.legal_authority.models import LegalAuthorityQuery


def parse_legal_authority_query(input_data: Dict[str, Any]) -> LegalAuthorityQuery:
	"""Return a bounded provider-neutral legal authority query."""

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
		alternative_queries = _string_list(raw.get("alternative_queries"))
		jurisdiction = str(raw.get("jurisdiction") or "india").strip() or "india"
		court_level = str(raw.get("court_level") or "all").strip() or "all"
		acts_sections = _string_list(raw.get("acts_sections"))
		legal_issues = _string_list(raw.get("legal_issues"))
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
		result_limit=_positive_int(result_limit),
	)


def _string_list(value: Any) -> list[str]:
	if isinstance(value, list):
		return [str(item).strip() for item in value if str(item or "").strip()]
	if value:
		return [str(value).strip()]
	return []


def _positive_int(value: Any) -> int | None:
	try:
		parsed = int(value)
	except (TypeError, ValueError):
		return None
	return parsed if parsed > 0 else None

