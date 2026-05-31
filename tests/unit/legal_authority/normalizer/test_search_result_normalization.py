from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from mcp_server.adapters.indian_kanoon.provider import IndianKanoonAuthorityProvider
from mcp_server.config.settings import IndianKanoonAuthoritySettings


FIXTURES_DIR = Path(__file__).parents[1] / "provider" / "fixtures"


@pytest.mark.asyncio
async def test_indian_kanoon_provider_normalizes_real_shape_fixture_with_fragments(monkeypatch):
	search_payload = json.loads((FIXTURES_DIR / "indian_kanoon_search_response.json").read_text())
	fragment_payload = json.loads((FIXTURES_DIR / "indian_kanoon_docfragment_response.json").read_text())
	document_payload = json.loads((FIXTURES_DIR / "indian_kanoon_document_response.json").read_text())
	calls: list[str] = []

	class _Response:
		status_code = 200

		def __init__(self, payload: dict[str, Any]):
			self._payload = payload

		def json(self):
			return self._payload

	class _Client:
		def __init__(self, *args, **kwargs):
			pass

		async def __aenter__(self):
			return self

		async def __aexit__(self, *args):
			return None

		async def post(self, url, *, headers, params):
			calls.append(url)
			if "/docfragment/" in url:
				return _Response(fragment_payload)
			if "/doc/" in url:
				return _Response(document_payload)
			return _Response(search_payload)

	monkeypatch.setattr("mcp_server.adapters.indian_kanoon.provider.httpx.AsyncClient", _Client)
	provider = IndianKanoonAuthorityProvider(
		IndianKanoonAuthoritySettings(api_token="secret-token", fragment_hydration_limit=1)
	)

	result = await provider.search(query=_query("section 5 limitation act"), request_id="trace-1")

	assert result.status == "completed"
	assert result.results[0]["document_id"] == "1842579"
	assert result.results[0]["title"] == "Collector, Land Acquisition v. Mst. Katiji"
	assert result.results[0]["headline_text"] == "Section 5 of the Limitation Act should receive a liberal construction."
	assert result.results[0]["citations"] == ["1987 AIR 1353", "1987 SCR (2) 387"]
	assert result.results[0]["citation_refs"][0]["type"] == "reporter"
	assert result.results[0]["fragments"][0]["text"] == (
		"The expression sufficient cause should be interpreted to advance substantial justice."
	)
	assert "Section 5 of the Limitation Act" in result.results[0]["document_excerpt"]["text"]
	assert result.results[0]["document_excerpt"]["anchor_terms"] == ["section"]
	assert result.results[0]["citation_graph"]["cites"][0]["document_id"] == "111"
	assert result.results[0]["citation_graph"]["cited_by"][0]["document_id"] == "222"
	assert result.results[0]["source_excerpt_source"] == "doc"
	assert result.provider_metadata["searches"][0]["categories"] == ["supremecourt", "delhihc"]
	assert any("/docfragment/1842579/" in url for url in calls)
	assert any("/doc/1842579/" in url for url in calls)

@pytest.mark.asyncio
async def test_indian_kanoon_provider_does_not_dedupe_distinct_unknown_document_ids(monkeypatch):
	class _Response:
		status_code = 200

		def json(self):
			return {
				"docs": [
					{"title": "Untitled one", "headline": "First usable snippet"},
					{"title": "Untitled two", "headline": "Second usable snippet"},
				]
			}

	class _Client:
		def __init__(self, *args, **kwargs):
			pass

		async def __aenter__(self):
			return self

		async def __aexit__(self, *args):
			return None

		async def post(self, url, *, headers, params):
			return _Response()

	monkeypatch.setattr("mcp_server.adapters.indian_kanoon.provider.httpx.AsyncClient", _Client)
	provider = IndianKanoonAuthorityProvider(
		IndianKanoonAuthoritySettings(api_token="secret-token", fragment_hydration_limit=0, document_hydration_limit=0)
	)

	result = await provider.search(query=_query("malformed authorities"), request_id="trace-1")

	assert result.status == "completed"
	assert [item["title"] for item in result.results] == ["Untitled one", "Untitled two"]
	assert [item["document_id"] for item in result.results] == ["unknown", "unknown"]

def test_indian_kanoon_provider_deduplicates_queries_case_insensitively():
	provider = IndianKanoonAuthorityProvider(IndianKanoonAuthoritySettings(api_token="secret-token"))

	queries = provider._queries(
		_query(
			"Section 5 Limitation Act",
			alternative_queries=[" section 5 limitation act ", "SECTION 5 LIMITATION ACT", "Article 226 writ"],
		)
	)

	assert queries == ["Section 5 Limitation Act", "Article 226 writ"]


def _query(text: str, *, alternative_queries: list[str] | None = None, result_limit: int | None = None):
	from mcp_server.services.legal_authority.models import LegalAuthorityQuery

	return LegalAuthorityQuery(primary_query=text, alternative_queries=alternative_queries or [], result_limit=result_limit)

def _query(text: str, *, alternative_queries: list[str] | None = None, result_limit: int | None = None):
	from mcp_server.services.legal_authority.models import LegalAuthorityQuery

	return LegalAuthorityQuery(primary_query=text, alternative_queries=alternative_queries or [], result_limit=result_limit)

