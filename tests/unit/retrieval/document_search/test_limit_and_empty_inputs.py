import pytest

from mcp_server.retrieval import document_search as document_search_module
from scripts.seed_tools import TOOLS
from tests.unit.support.fakes.corpus import RecordingDocumentCorpus
from tests.unit.support.fakes.document_search import make_document_search_handler
from tests.unit.support.fakes.logging import RecordingLogger


def test_seeded_document_search_schema_declares_project_id():
	document_search=next(tool for tool in TOOLS if tool["slug"] == "document_search")

	assert "project_id" in document_search["input_schema"]["properties"]
	assert "document_ids" in document_search["input_schema"]["properties"]
	assert document_search["input_schema"]["properties"]["limit"]["minimum"] == 1
	assert document_search["input_schema"]["properties"]["limit"]["maximum"] == 25


@pytest.mark.asyncio
async def test_document_search_empty_query_does_not_call_search_layers(monkeypatch):
	handler = make_document_search_handler()

	async def fail_search(*_args, **_kwargs):
		raise AssertionError("Search layers should not run for empty query")

	monkeypatch.setattr(handler, "_vector_search", fail_search)
	monkeypatch.setattr(handler, "_text_search", fail_search)
	monkeypatch.setattr(handler, "_lexical_search", fail_search)
	monkeypatch.setattr(handler, "_overview_search", fail_search)

	result = await handler.execute(context={"business_id": "biz-123"}, input_data={"query": "   "})

	assert result["total"] == 0
	assert result["search_strategy"] == "none"
	assert result["message"] == "Empty query provided"


@pytest.mark.asyncio
async def test_document_search_missing_business_id_does_not_call_search_layers(monkeypatch):
	handler = make_document_search_handler()

	async def fail_search(*_args, **_kwargs):
		raise AssertionError("Search layers should not run without business context")

	monkeypatch.setattr(handler, "_vector_search", fail_search)
	monkeypatch.setattr(handler, "_text_search", fail_search)
	monkeypatch.setattr(handler, "_lexical_search", fail_search)
	monkeypatch.setattr(handler, "_overview_search", fail_search)

	result = await handler.execute(context={}, input_data={"query": "payment terms"})

	assert result["total"] == 0
	assert result["search_strategy"] == "none"
	assert result["message"] == "No business context available"

@pytest.mark.asyncio
async def test_document_search_clamps_limit_for_runtime_safety(monkeypatch):
	handler=make_document_search_handler()
	seen={}

	async def fake_vector_search(query, business_id, limit, document_id=None, document_ids=None):
		seen["limit"]=limit
		return [
			{
				"content": f"Chunk {index}",
				"filename": "Large.pdf",
				"document_id": f"doc-{index}",
				"heading": "",
				"page_number": 1,
				"chunk_index": index,
				"score": 0.9,
				"source": "vector",
			}
			for index in range(limit + 5)
		]

	monkeypatch.setattr(handler, "_vector_search", fake_vector_search)

	result=await handler.execute(
		context={"business_id": "biz-123"},
		input_data={"query": "payment terms", "limit": 5000},
	)

	assert seen["limit"] == 25
	assert result["total"] == 25

@pytest.mark.asyncio
async def test_document_search_empty_document_ids_scope_does_not_fall_back_to_all_documents(monkeypatch):
	handler=make_document_search_handler()

	async def fail_search(*_args, **_kwargs):
		raise AssertionError("Search layers should not run when document_ids scope is explicitly empty")

	monkeypatch.setattr(handler, "_vector_search", fail_search)
	monkeypatch.setattr(handler, "_text_search", fail_search)
	monkeypatch.setattr(handler, "_lexical_search", fail_search)
	monkeypatch.setattr(handler, "_overview_search", fail_search)

	result=await handler.execute(
		context={"business_id": "biz-123"},
		input_data={"query": "next hearing date", "document_ids": []},
	)

	assert result["total"] == 0
	assert result["search_strategy"] == "none"
	assert result["document_list_scoped"] is True
	assert result["document_count"] == 0

@pytest.mark.asyncio
async def test_document_search_unresolved_document_ids_do_not_run_retrieval(monkeypatch):
	handler=make_document_search_handler()

	async def empty_resolved_scope(*, business_id, document_ids):
		return []

	async def fail_search(*_args, **_kwargs):
		raise AssertionError("Search layers should not run when explicit document_ids are inaccessible")

	monkeypatch.setattr(handler, "_resolve_document_scope_ids", empty_resolved_scope)
	monkeypatch.setattr(handler, "_vector_search", fail_search)
	monkeypatch.setattr(handler, "_text_search", fail_search)
	monkeypatch.setattr(handler, "_lexical_search", fail_search)
	monkeypatch.setattr(handler, "_overview_search", fail_search)

	result=await handler.execute(
		context={"business_id": "biz-123"},
		input_data={"query": "next hearing date", "document_ids": ["other-tenant-doc"]},
	)

	assert result["total"] == 0
	assert result["search_strategy"] == "none"
	assert result["document_list_scoped"] is True
	assert result["document_count"] == 0
	assert "document_ids" not in result

@pytest.mark.asyncio
async def test_document_search_project_scope_returns_empty_when_project_has_no_documents(monkeypatch):
	handler=make_document_search_handler()

	async def fake_resolve_project_document_ids(*, business_id, project_id, document_id=None):
		return []

	async def fail_search(*_args, **_kwargs):
		raise AssertionError("Search layers should not run when project scope resolves to no documents")

	monkeypatch.setattr(handler, "_resolve_project_document_ids", fake_resolve_project_document_ids)
	monkeypatch.setattr(handler, "_vector_search", fail_search)
	monkeypatch.setattr(handler, "_text_search", fail_search)
	monkeypatch.setattr(handler, "_lexical_search", fail_search)
	monkeypatch.setattr(handler, "_overview_search", fail_search)

	result=await handler.execute(
		context={"business_id": "biz-123"},
		input_data={"query": "payment terms", "project_id": "proj-empty"},
	)

	assert result["total"] == 0
	assert result["search_strategy"] == "none"
	assert result["project_scoped"] is True
	assert result["project_id"] == "proj-empty"
	assert result["project_document_count"] == 0
