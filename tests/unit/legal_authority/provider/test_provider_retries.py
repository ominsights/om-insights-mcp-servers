from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from mcp_server.adapters.indian_kanoon.provider import IndianKanoonAuthorityProvider
from mcp_server.config.settings import IndianKanoonAuthoritySettings


FIXTURES_DIR = Path(__file__).parents[1] / "provider" / "fixtures"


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
			document_hydration_limit=0,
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

def _query(text: str, *, alternative_queries: list[str] | None = None, result_limit: int | None = None):
	from mcp_server.services.legal_authority.models import LegalAuthorityQuery

	return LegalAuthorityQuery(primary_query=text, alternative_queries=alternative_queries or [], result_limit=result_limit)

