from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from mcp_server.adapters.indian_kanoon.provider import IndianKanoonAuthorityProvider
from mcp_server.config.settings import IndianKanoonAuthoritySettings


FIXTURES_DIR = Path(__file__).parents[1] / "provider" / "fixtures"


@pytest.mark.asyncio
async def test_indian_kanoon_provider_missing_token_returns_safe_failed_result():
	provider = IndianKanoonAuthorityProvider(IndianKanoonAuthoritySettings(api_token=""))

	result = await provider.search(query=_query("lease termination"), request_id="trace-1")

	assert result.status == "failed"
	assert result.results == []
	assert result.warnings[0]["code"] == "PROVIDER_NOT_CONFIGURED"
	assert "token" not in str(result.warnings).lower()

@pytest.mark.asyncio
async def test_indian_kanoon_provider_keeps_search_results_when_document_hydration_fails(monkeypatch):
	calls: list[str] = []

	class _Response:
		def __init__(self, status_code: int):
			self.status_code = status_code

		def json(self):
			return {
				"docs": [
					{
						"tid": "doc-1",
						"title": "A v B",
						"headline": "Useful search snippet",
						"docsource": "Supreme Court",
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
			calls.append(url)
			return _Response(500 if "/doc/" in url else 200)

	monkeypatch.setattr("mcp_server.adapters.indian_kanoon.provider.httpx.AsyncClient", _Client)
	provider = IndianKanoonAuthorityProvider(
		IndianKanoonAuthoritySettings(
			api_token="secret-token",
			fragment_hydration_limit=0,
			document_hydration_limit=1,
			max_retries=0,
		)
	)

	result = await provider.search(query=_query("specific performance"), request_id="trace-1")

	assert result.status == "partial"
	assert result.results[0]["document_id"] == "doc-1"
	assert result.results[0]["document_excerpt"] is None
	assert result.warnings[0]["code"] == "PROVIDER_UNAVAILABLE"
	assert result.warnings[0]["document_id"] == "doc-1"
	assert "secret-token" not in str(result).lower()
	assert any("/doc/doc-1/" in url for url in calls)

@pytest.mark.asyncio
async def test_indian_kanoon_provider_skips_oversized_documents_before_full_fetch(monkeypatch):
	calls: list[str] = []

	class _Response:
		status_code = 200

		def json(self):
			return {
				"docs": [
					{
						"tid": "huge-doc",
						"title": "Huge Authority",
						"headline": "Search snippet",
						"docsource": "Supreme Court",
						"docsize": "999999",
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
			calls.append(url)
			return _Response()

	monkeypatch.setattr("mcp_server.adapters.indian_kanoon.provider.httpx.AsyncClient", _Client)
	provider = IndianKanoonAuthorityProvider(
		IndianKanoonAuthoritySettings(
			api_token="secret-token",
			fragment_hydration_limit=0,
			document_hydration_limit=1,
			document_hydration_max_docsize_chars=10000,
		)
	)

	result = await provider.search(query=_query("specific performance"), request_id="trace-1")

	assert result.status == "completed"
	assert result.results[0]["verification"]["document_hydration_skipped"] is True
	assert result.results[0]["verification"]["document_hydration_skip_reason"] == "docsize_exceeds_limit"
	assert not any("/doc/huge-doc/" in url for url in calls)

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
	provider = IndianKanoonAuthorityProvider(
		IndianKanoonAuthoritySettings(api_token="secret-token", document_hydration_limit=0)
	)

	result = await provider.search(query=_query("delay condonation"), request_id="trace-1")

	assert result.status == "completed"
	assert result.results[0]["document_id"] == "unknown"
	assert result.results[0]["title"] == "Untitled authority"
	assert result.results[0]["court"] is None
	assert result.results[0]["citations"] == []
	assert "secret-token" not in str(result).lower()
	assert calls[0]["headers"]["Authorization"] == "Token secret-token"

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
	provider = IndianKanoonAuthorityProvider(
		IndianKanoonAuthoritySettings(api_token="secret-token", document_hydration_limit=0)
	)

	result = await provider.search(query=_query("rare issue"), request_id="trace-1")

	assert result.status == "no_results"
	assert result.results == []
	assert result.warnings[0]["code"] == "NO_RESULTS"
	assert result.provider_metadata["searches"][0]["found"] == 0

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

def _query(text: str, *, alternative_queries: list[str] | None = None, result_limit: int | None = None):
	from mcp_server.services.legal_authority.models import LegalAuthorityQuery

	return LegalAuthorityQuery(primary_query=text, alternative_queries=alternative_queries or [], result_limit=result_limit)

