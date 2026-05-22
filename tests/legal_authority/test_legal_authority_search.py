from __future__ import annotations

from typing import Any

import pytest

from mcp_server.config.settings import IndianKanoonAuthoritySettings
from mcp_server.legal_authority.handler import LegalAuthoritySearchHandler
from mcp_server.legal_authority.indian_kanoon import IndianKanoonAuthorityProvider
from mcp_server.legal_authority.models import LegalAuthorityProviderResponse


class _FakeAuthorityProvider:
	provider_name = "fake_provider"

	def __init__(self):
		self.queries = []

	async def search(self, query, *, request_id: str):
		self.queries.append((query, request_id))
		return LegalAuthorityProviderResponse(
			status="completed",
			results=[{"provider": "fake_provider", "document_id": "123", "title": "A v B", "score": 0.9}],
			provider_metadata={"provider": "fake_provider"},
		)


@pytest.mark.asyncio
async def test_legal_authority_handler_returns_authority_results_artifact_shape():
	provider = _FakeAuthorityProvider()
	handler = LegalAuthoritySearchHandler(provider=provider)

	result = await handler.execute(
		{"trace_id": "trace-1"},
		{
			"legal_research_query": {
				"primary_query": "specific performance limitation",
				"alternative_queries": ["specific relief immovable property"],
				"acts_sections": ["Specific Relief Act"],
				"result_limit": 5,
			}
		},
	)

	assert result["status"] == "completed"
	assert result["authority_results"]["schema_version"] == "authority_results.v1"
	assert result["authority_results"]["results"][0]["document_id"] == "123"
	assert provider.queries[0][0].primary_query == "specific performance limitation"
	assert provider.queries[0][0].result_limit == 5


@pytest.mark.asyncio
async def test_indian_kanoon_provider_missing_token_returns_safe_failed_result():
	provider = IndianKanoonAuthorityProvider(IndianKanoonAuthoritySettings(api_token=""))

	result = await provider.search(query=_query("lease termination"), request_id="trace-1")

	assert result.status == "failed"
	assert result.results == []
	assert result.warnings[0]["code"] == "PROVIDER_NOT_CONFIGURED"
	assert "token" not in str(result.warnings).lower()


@pytest.mark.asyncio
async def test_indian_kanoon_provider_normalizes_search_results(monkeypatch):
	calls: list[dict[str, Any]] = []
	clients_created: list[int] = []

	class _Response:
		def __init__(self, query: str):
			self.status_code = 200
			self._query = query

		def json(self):
			return {
				"docs": [
					{
						"tid": f"doc-{len(calls)}",
						"title": f"A v B {self._query}",
						"headline": "Specific performance",
						"docsource": "Supreme Court of India",
						"publishdate": "2020-01-02",
						"cites": ["(2020) 1 SCC 1"],
					}
				]
			}

	class _Client:
		def __init__(self, *args, **kwargs):
			clients_created.append(1)

		async def __aenter__(self):
			return self

		async def __aexit__(self, *args):
			return None

		async def post(self, url, *, headers, params):
			calls.append({"url": url, "headers": headers, "params": params})
			return _Response(params["formInput"])

	monkeypatch.setattr("mcp_server.legal_authority.indian_kanoon.httpx.AsyncClient", _Client)
	provider = IndianKanoonAuthorityProvider(IndianKanoonAuthoritySettings(api_token="secret-token"))

	result = await provider.search(
		query=_query("specific performance", alternative_queries=["specific relief"]),
		request_id="trace-1",
	)

	assert result.status == "completed"
	assert result.results[0]["provider"] == "indian_kanoon"
	assert result.results[0]["document_id"] == "doc-1"
	assert result.results[0]["court"] == "Supreme Court of India"
	assert calls[0]["url"].endswith("/search/")
	assert calls[0]["headers"]["Authorization"] == "Token secret-token"
	assert calls[0]["params"]["formInput"] == "specific performance"
	assert calls[1]["params"]["formInput"] == "specific relief"
	assert len(clients_created) == 1


def test_indian_kanoon_provider_deduplicates_queries_case_insensitively():
	provider = IndianKanoonAuthorityProvider(IndianKanoonAuthoritySettings(api_token="secret-token"))

	queries = provider._queries(
		_query(
			"Section 5 Limitation Act",
			alternative_queries=[" section 5 limitation act ", "SECTION 5 LIMITATION ACT", "Article 226 writ"],
		)
	)

	assert queries == ["Section 5 Limitation Act", "Article 226 writ"]


def _query(text: str, *, alternative_queries: list[str] | None = None):
	from mcp_server.legal_authority.models import LegalAuthorityQuery

	return LegalAuthorityQuery(primary_query=text, alternative_queries=alternative_queries or [])
