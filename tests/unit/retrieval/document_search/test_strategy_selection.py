import pytest

from mcp_server.retrieval import document_search as document_search_module
from scripts.seed_tools import TOOLS
from tests.unit.support.fakes.corpus import RecordingDocumentCorpus
from tests.unit.support.fakes.document_search import make_document_search_handler
from tests.unit.support.fakes.logging import RecordingLogger


@pytest.mark.asyncio
async def test_document_search_uses_overview_for_scoped_multi_document_summary(monkeypatch):
	handler=make_document_search_handler()
	seen={}

	async def fake_resolve_document_scope_ids(*, business_id, document_ids):
		return document_ids

	async def fail_targeted_search(*_args, **_kwargs):
		raise AssertionError("Scoped multi-document summaries should use overview before targeted search")

	async def fake_overview_search(business_id, limit, document_id=None, document_ids=None):
		seen["document_ids"]=document_ids
		return [
			{
				"content": "General A intro",
				"filename": "General A.pdf",
				"document_id": "doc-a",
				"heading": "",
				"page_number": 1,
				"chunk_index": 0,
				"score": 1.0,
				"source": "overview",
			},
			{
				"content": "General B intro",
				"filename": "General B.pdf",
				"document_id": "doc-b",
				"heading": "",
				"page_number": 1,
				"chunk_index": 0,
				"score": 1.0,
				"source": "overview",
			},
		]

	monkeypatch.setattr(handler, "_resolve_document_scope_ids", fake_resolve_document_scope_ids)
	monkeypatch.setattr(handler, "_vector_search", fail_targeted_search)
	monkeypatch.setattr(handler, "_text_search", fail_targeted_search)
	monkeypatch.setattr(handler, "_lexical_search", fail_targeted_search)
	monkeypatch.setattr(handler, "_overview_search", fake_overview_search)

	result=await handler.execute(
		context={"business_id": "biz-123"},
		input_data={
			"query": "I also have other docs can you summarize them as well",
			"document_ids": ["doc-a", "doc-b"],
		},
	)

	assert seen["document_ids"] == ["doc-a", "doc-b"]
	assert result["search_strategy"] == "overview"
	assert result["document_list_scoped"] is True
	assert [item["document_id"] for item in result["results"]] == ["doc-a", "doc-b"]
