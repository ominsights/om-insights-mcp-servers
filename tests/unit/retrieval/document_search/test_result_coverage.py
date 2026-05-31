import pytest

from mcp_server.retrieval import document_search as document_search_module
from scripts.seed_tools import TOOLS
from tests.unit.support.fakes.corpus import RecordingDocumentCorpus
from tests.unit.support.fakes.document_search import make_document_search_handler
from tests.unit.support.fakes.logging import RecordingLogger


@pytest.mark.asyncio
async def test_document_search_tops_up_missing_docs_for_scoped_comparison(monkeypatch):
	handler=make_document_search_handler()
	seen={}

	async def fake_resolve_document_scope_ids(*, business_id, document_ids):
		return document_ids

	async def fake_vector_search(query, business_id, limit, document_id=None, document_ids=None):
		return [{
			"content": "Doc A ranked hit",
			"filename": "A.pdf",
			"document_id": "doc-a",
			"heading": "",
			"page_number": 1,
			"chunk_index": 0,
			"score": 0.91,
			"source": "vector",
		}]

	async def fake_coverage_search(query, business_id, missing_document_ids, seen_ids=None):
		seen["missing_document_ids"] = missing_document_ids
		return [
			{
				"content": f"Coverage hit for {document_id}",
				"filename": f"{document_id}.pdf",
				"document_id": document_id,
				"heading": "",
				"page_number": 1,
				"chunk_index": 0,
				"score": 0.5,
				"source": "lexical_coverage",
			}
			for document_id in missing_document_ids
		]

	monkeypatch.setattr(handler, "_resolve_document_scope_ids", fake_resolve_document_scope_ids)
	monkeypatch.setattr(handler, "_vector_search", fake_vector_search)
	monkeypatch.setattr(handler, "_coverage_search", fake_coverage_search)

	result=await handler.execute(
		context={"business_id": "biz-123"},
		input_data={
			"query": "Compare renewal terms across these records",
			"document_ids": ["doc-a", "doc-b", "doc-c"],
		},
	)

	assert seen["missing_document_ids"] == ["doc-b", "doc-c"]
	assert result["search_strategy"] == "hybrid_coverage"
	assert [item["document_id"] for item in result["results"]] == ["doc-a", "doc-b", "doc-c"]
