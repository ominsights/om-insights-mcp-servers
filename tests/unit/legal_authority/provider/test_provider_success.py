from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from mcp_server.adapters.indian_kanoon.provider import IndianKanoonAuthorityProvider
from mcp_server.config.settings import IndianKanoonAuthoritySettings


FIXTURES_DIR = Path(__file__).parents[1] / "provider" / "fixtures"


@pytest.mark.asyncio
async def test_indian_kanoon_provider_normalizes_search_results(monkeypatch):
	calls: list[dict[str, Any]] = []
	clients_created: list[int] = []

	class _Response:
		def __init__(self, query: str, *, kind: str = "search"):
			self.status_code = 200
			self._query = query
			self._kind = kind

		def json(self):
			if self._kind == "fragment":
				return {"headline": "<b>Specific performance</b> requires readiness and willingness."}
			if self._kind == "document":
				return {
					"doc": (
						"<p>The plaintiff seeking specific performance must prove continuous readiness "
						"and willingness. The court must examine limitation, conduct, and equitable relief.</p>"
					),
					"citeList": [{"tid": "cited-1", "title": "Cited Authority"}],
					"citedbyList": [{"tid": "cited-by-1", "title": "Later Authority"}],
				}
			return {
				"found": "2",
				"encodedformInput": self._query.replace(" ", "+"),
				"categories": ["supremecourt"],
				"docs": [
					{
						"tid": f"doc-{len(calls)}",
						"title": f"A v B {self._query}",
						"headline": "Specific performance",
						"docsource": "Supreme Court of India",
						"publishdate": "2020-01-02",
						"docsize": "48392",
						"numcites": "12",
						"numcitedby": "40",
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
			if "/docfragment/" in url:
				return _Response(params["formInput"], kind="fragment")
			if "/doc/" in url:
				return _Response("", kind="document")
			return _Response(params["formInput"])

	monkeypatch.setattr("mcp_server.adapters.indian_kanoon.provider.httpx.AsyncClient", _Client)
	provider = IndianKanoonAuthorityProvider(
		IndianKanoonAuthoritySettings(api_token="secret-token")
	)

	result = await provider.search(
		query=_query("specific performance", alternative_queries=["specific relief"]),
		request_id="trace-1",
	)

	assert result.status == "completed"
	assert result.results[0]["provider"] == "indian_kanoon"
	assert result.results[0]["document_id"] == "doc-1"
	assert result.results[0]["provider_document_id"] == "doc-1"
	assert result.results[0]["court"] == "Supreme Court of India"
	assert result.results[0]["court_normalized"]["level"] == "supreme_court"
	assert result.results[0]["citation_metrics"] == {
		"cites_count": 12,
		"cited_by_count": 40,
		"document_cites_count": 1,
		"document_cited_by_count": 1,
	}
	assert result.results[0]["document_metrics"] == {
		"docsize_chars": 48392,
		"document_text_chars": 157,
		"document_excerpt_chars": 157,
	}
	assert result.results[0]["url"] == "https://indiankanoon.org/doc/doc-1/"
	assert result.results[0]["api_url"] == "https://api.indiankanoon.org/doc/doc-1/"
	assert result.results[0]["fragments"][0]["text"] == "Specific performance requires readiness and willingness."
	assert result.results[0]["document_excerpt"]["text"].startswith("The plaintiff seeking specific performance")
	assert result.results[0]["document_excerpt"]["query_anchored"] is True
	assert result.results[0]["source_excerpt_source"] == "doc"
	assert result.results[0]["verification"]["full_document_accessed"] is True
	assert result.results[0]["verification"]["document_excerpt_available"] is True
	assert result.results[0]["citation_graph"]["cites"][0]["document_id"] == "cited-1"
	assert result.results[0]["citation_graph"]["cited_by"][0]["document_id"] == "cited-by-1"
	assert result.results[0]["authority_signal"]["evidence_depth"] == "document_excerpt"
	assert result.results[0]["authority_signal"]["relevance_rank"] == 1
	assert result.results[0]["authority_signal"]["precedential_weight"] == "binding_national"
	assert calls[0]["url"].endswith("/search/")
	assert calls[0]["headers"]["Authorization"] == "Token secret-token"
	assert calls[0]["params"]["formInput"] == "specific performance"
	assert calls[0]["params"]["maxcites"] == 5
	assert calls[1]["params"]["formInput"] == "specific relief"
	assert any(call["url"].endswith("/docfragment/doc-1/") for call in calls)
	document_calls = [call for call in calls if call["url"].endswith("/doc/doc-1/")]
	assert document_calls[0]["params"] == {"maxcites": 10, "maxcitedby": 10}
	assert result.provider_metadata["searches"][0]["found"] == 2
	assert result.provider_metadata["source_endpoints"] == ["search", "docfragment", "doc"]
	assert result.provider_metadata["attribution"]["required"] is True
	assert len(clients_created) == 1

@pytest.mark.asyncio
async def test_indian_kanoon_provider_caps_document_citation_graph_from_settings(monkeypatch):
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
			if "/doc/" in url:
				return _Response({
					"doc": "Specific performance readiness and willingness.",
					"citeList": [{"tid": f"cited-{index}", "title": f"Cited {index}"} for index in range(5)],
					"citedbyList": [{"tid": f"cited-by-{index}", "title": f"Cited By {index}"} for index in range(4)],
				})
			return _Response({
				"docs": [
					{
						"tid": "doc-1",
						"title": "A v B",
						"headline": "Specific performance",
						"docsource": "Supreme Court",
					}
				]
			})

	monkeypatch.setattr("mcp_server.adapters.indian_kanoon.provider.httpx.AsyncClient", _Client)
	provider = IndianKanoonAuthorityProvider(
		IndianKanoonAuthoritySettings(
			api_token="secret-token",
			fragment_hydration_limit=0,
			document_hydration_limit=1,
			document_max_cites=2,
			document_max_cited_by=1,
		)
	)

	result = await provider.search(query=_query("specific performance"), request_id="trace-1")

	assert [item["document_id"] for item in result.results[0]["citation_graph"]["cites"]] == ["cited-0", "cited-1"]
	assert [item["document_id"] for item in result.results[0]["citation_graph"]["cited_by"]] == ["cited-by-0"]
	assert result.results[0]["citation_metrics"]["document_cites_count"] == 2
	assert result.results[0]["citation_metrics"]["document_cited_by_count"] == 1

@pytest.mark.asyncio
async def test_indian_kanoon_provider_respects_structured_query_result_limit(monkeypatch):
	class _Response:
		status_code = 200

		def json(self):
			return {
				"docs": [
					{
						"tid": f"doc-{index}",
						"title": f"Authority {index}",
						"docsource": "High Court",
						"cites": [f"Citation {index}"],
					}
					for index in range(15)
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
		IndianKanoonAuthoritySettings(api_token="secret-token", result_limit=8, document_hydration_limit=0)
	)

	result = await provider.search(
		query=_query("section 5", result_limit=5),
		request_id="trace-1",
	)

	assert result.status == "completed"
	assert len(result.results) == 5
	assert result.provider_metadata["result_limit"] == 5

@pytest.mark.asyncio
async def test_indian_kanoon_provider_ranks_authorities_by_relevance_signals(monkeypatch):
	class _Response:
		status_code = 200

		def json(self):
			return {
				"docs": [
					{
						"tid": "hc-low-cited",
						"title": "High Court Authority",
						"docsource": "Delhi High Court",
						"numcitedby": "1",
					},
					{
						"tid": "sc-high-cited",
						"title": "Supreme Court Authority",
						"docsource": "Supreme Court of India",
						"numcitedby": "99",
					},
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

	result = await provider.search(query=_query("section 5"), request_id="trace-1")

	assert [item["document_id"] for item in result.results] == ["sc-high-cited", "hc-low-cited"]
	assert result.results[0]["authority_signal"]["relevance_rank"] == 1
	assert result.results[0]["authority_signal"]["relevance_score"] > result.results[1]["authority_signal"]["relevance_score"]

def _query(text: str, *, alternative_queries: list[str] | None = None, result_limit: int | None = None):
	from mcp_server.services.legal_authority.models import LegalAuthorityQuery

	return LegalAuthorityQuery(primary_query=text, alternative_queries=alternative_queries or [], result_limit=result_limit)

