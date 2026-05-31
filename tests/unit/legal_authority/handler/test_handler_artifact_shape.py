from __future__ import annotations

import pytest

from mcp_server.services.legal_authority.handler import LegalAuthoritySearchHandler
from mcp_server.services.legal_authority.models import LegalAuthorityProviderResponse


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
	assert "schema_version" not in result["authority_results"]
	assert result["authority_results"]["results"][0]["document_id"] == "123"
	assert service.queries[0][0].primary_query == "specific performance limitation"
	assert service.queries[0][0].result_limit == 5

def _query(text: str, *, alternative_queries: list[str] | None = None, result_limit: int | None = None):
	from mcp_server.services.legal_authority.models import LegalAuthorityQuery

	return LegalAuthorityQuery(primary_query=text, alternative_queries=alternative_queries or [], result_limit=result_limit)

