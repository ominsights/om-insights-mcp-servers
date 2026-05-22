from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from mcp_server.config.settings import IndianKanoonAuthoritySettings
from mcp_server.adapters.indian_kanoon.provider import IndianKanoonAuthorityProvider
from mcp_server.services.legal_authority.handler import LegalAuthoritySearchHandler
from mcp_server.services.legal_authority.models import LegalAuthorityProviderResponse


FIXTURES_DIR = Path(__file__).parent / "fixtures"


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
	service = _FakeAuthorityProvider()
	handler = LegalAuthoritySearchHandler(service=service)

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
	assert service.queries[0][0].primary_query == "specific performance limitation"
	assert service.queries[0][0].result_limit == 5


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
		def __init__(self, query: str, *, fragment: bool = False):
			self.status_code = 200
			self._query = query
			self._fragment = fragment

		def json(self):
			if self._fragment:
				return {"headline": "<b>Specific performance</b> requires readiness and willingness."}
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
			return _Response(params["formInput"], fragment="/docfragment/" in url)

	monkeypatch.setattr("mcp_server.adapters.indian_kanoon.provider.httpx.AsyncClient", _Client)
	provider = IndianKanoonAuthorityProvider(IndianKanoonAuthoritySettings(api_token="secret-token"))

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
	assert result.results[0]["citation_metrics"] == {"cites_count": 12, "cited_by_count": 40}
	assert result.results[0]["document_metrics"] == {"docsize_chars": 48392}
	assert result.results[0]["url"] == "https://indiankanoon.org/doc/doc-1/"
	assert result.results[0]["api_url"] == "https://api.indiankanoon.org/doc/doc-1/"
	assert result.results[0]["fragments"][0]["text"] == "Specific performance requires readiness and willingness."
	assert result.results[0]["authority_signal"]["relevance_rank"] == 1
	assert result.results[0]["authority_signal"]["precedential_weight"] == "binding_national"
	assert calls[0]["url"].endswith("/search/")
	assert calls[0]["headers"]["Authorization"] == "Token secret-token"
	assert calls[0]["params"]["formInput"] == "specific performance"
	assert calls[0]["params"]["maxcites"] == 5
	assert calls[1]["params"]["formInput"] == "specific relief"
	assert calls[2]["url"].endswith("/docfragment/doc-1/")
	assert result.provider_metadata["searches"][0]["found"] == 2
	assert result.provider_metadata["attribution"]["required"] is True
	assert len(clients_created) == 1


@pytest.mark.asyncio
async def test_indian_kanoon_provider_normalizes_real_shape_fixture_with_fragments(monkeypatch):
	search_payload = json.loads((FIXTURES_DIR / "indian_kanoon_search_response.json").read_text())
	fragment_payload = json.loads((FIXTURES_DIR / "indian_kanoon_docfragment_response.json").read_text())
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
			return _Response(fragment_payload if "/docfragment/" in url else search_payload)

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
	assert result.provider_metadata["searches"][0]["categories"] == ["supremecourt", "delhihc"]
	assert any("/docfragment/1842579/" in url for url in calls)


@pytest.mark.asyncio
async def test_indian_kanoon_provider_normalizes_malformed_search_result_without_secret_leak(monkeypatch):
	calls: list[dict[str, Any]] = []

	class _Response:
		status_code = 200

		def json(self):
			return {
				"docs": [
					{
						"title": "",
						"headline": "Delay condonation",
						"docsource": None,
						"publishdate": None,
						"cites": {"unexpected": "shape"},
					}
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
			calls.append({"url": url, "headers": headers, "params": params})
			return _Response()

	monkeypatch.setattr("mcp_server.adapters.indian_kanoon.provider.httpx.AsyncClient", _Client)
	provider = IndianKanoonAuthorityProvider(IndianKanoonAuthoritySettings(api_token="secret-token"))

	result = await provider.search(query=_query("delay condonation"), request_id="trace-1")

	assert result.status == "completed"
	assert result.results[0]["document_id"] == "unknown"
	assert result.results[0]["title"] == "Untitled authority"
	assert result.results[0]["court"] is None
	assert result.results[0]["citations"] == []
	assert "secret-token" not in str(result).lower()
	assert calls[0]["headers"]["Authorization"] == "Token secret-token"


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
		IndianKanoonAuthoritySettings(api_token="secret-token", fragment_hydration_limit=0)
	)

	result = await provider.search(query=_query("malformed authorities"), request_id="trace-1")

	assert result.status == "completed"
	assert [item["title"] for item in result.results] == ["Untitled one", "Untitled two"]
	assert [item["document_id"] for item in result.results] == ["unknown", "unknown"]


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
	provider = IndianKanoonAuthorityProvider(IndianKanoonAuthoritySettings(api_token="secret-token", result_limit=8))

	result = await provider.search(
		query=_query("section 5", result_limit=5),
		request_id="trace-1",
	)

	assert result.status == "completed"
	assert len(result.results) == 5
	assert result.provider_metadata["result_limit"] == 5


@pytest.mark.asyncio
async def test_indian_kanoon_provider_returns_no_results_without_provider_failure(monkeypatch):
	class _Response:
		status_code = 200

		def json(self):
			return {"found": "0", "docs": [], "categories": ["supremecourt"]}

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
	provider = IndianKanoonAuthorityProvider(IndianKanoonAuthoritySettings(api_token="secret-token"))

	result = await provider.search(query=_query("rare issue"), request_id="trace-1")

	assert result.status == "no_results"
	assert result.results == []
	assert result.warnings[0]["code"] == "NO_RESULTS"
	assert result.provider_metadata["searches"][0]["found"] == 0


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
		IndianKanoonAuthoritySettings(api_token="secret-token", fragment_hydration_limit=0)
	)

	result = await provider.search(query=_query("section 5"), request_id="trace-1")

	assert [item["document_id"] for item in result.results] == ["sc-high-cited", "hc-low-cited"]
	assert result.results[0]["authority_signal"]["relevance_rank"] == 1
	assert result.results[0]["authority_signal"]["relevance_score"] > result.results[1]["authority_signal"]["relevance_score"]


@pytest.mark.asyncio
async def test_indian_kanoon_provider_retries_rate_limit_then_succeeds_with_recovered_warning(monkeypatch):
	calls: list[dict[str, Any]] = []
	status_codes = [429, 200]

	class _Response:
		def __init__(self, status_code: int):
			self.status_code = status_code

		def json(self):
			return {
				"docs": [
					{
						"tid": "doc-1",
						"title": "A v B",
						"docsource": "Supreme Court",
						"cites": ["(2020) 1 SCC 1"],
					}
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
			calls.append({"url": url, "headers": headers, "params": params})
			return _Response(status_codes.pop(0))

	monkeypatch.setattr("mcp_server.adapters.indian_kanoon.provider.httpx.AsyncClient", _Client)
	provider = IndianKanoonAuthorityProvider(
		IndianKanoonAuthoritySettings(
			api_token="secret-token",
			max_retries=1,
			retry_base_delay_seconds=0,
			fragment_hydration_limit=0,
		)
	)

	result = await provider.search(query=_query("section 5"), request_id="trace-1")

	assert len(calls) == 2
	assert result.status == "completed"
	assert result.results[0]["document_id"] == "doc-1"
	assert result.warnings == [
		{
			"code": "PROVIDER_RATE_LIMITED",
			"message": "Legal authority provider rate limit was reached",
			"retryable": True,
			"recovered": True,
		}
	]


@pytest.mark.asyncio
async def test_indian_kanoon_provider_returns_structured_failure_when_retries_exhausted(monkeypatch):
	calls: list[dict[str, Any]] = []

	class _Response:
		status_code = 500

		def json(self):
			return {"error": "server error"}

	class _Client:
		def __init__(self, *args, **kwargs):
			pass

		async def __aenter__(self):
			return self

		async def __aexit__(self, *args):
			return None

		async def post(self, url, *, headers, params):
			calls.append({"url": url, "headers": headers, "params": params})
			return _Response()

	monkeypatch.setattr("mcp_server.adapters.indian_kanoon.provider.httpx.AsyncClient", _Client)
	provider = IndianKanoonAuthorityProvider(
		IndianKanoonAuthoritySettings(api_token="secret-token", max_retries=1, retry_base_delay_seconds=0)
	)

	result = await provider.search(query=_query("section 5"), request_id="trace-1")

	assert len(calls) == 2
	assert result.status == "failed"
	assert result.results == []
	assert result.warnings == [
		{
			"code": "PROVIDER_UNAVAILABLE",
			"message": "Legal authority provider returned a server error",
			"retryable": True,
		}
	]
	assert "secret-token" not in str(result).lower()
	assert "traceback" not in str(result).lower()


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
