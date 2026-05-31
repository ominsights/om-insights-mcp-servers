import pytest

from mcp_server.retrieval import document_search as document_search_module
from scripts.seed_tools import TOOLS
from tests.unit.support.fakes.corpus import RecordingDocumentCorpus
from tests.unit.support.fakes.document_search import make_document_search_handler
from tests.unit.support.fakes.logging import RecordingLogger


@pytest.mark.asyncio
async def test_document_search_project_scope_limits_search_to_project_documents(monkeypatch):
	handler=make_document_search_handler()
	seen={}

	async def fake_resolve_project_document_ids(*, business_id, project_id, document_id=None):
		seen["project_lookup"]=(business_id, project_id, document_id)
		return ["doc-a", "doc-b"]

	async def fake_vector_search(query, business_id, limit, document_id=None, document_ids=None):
		seen["document_ids"]=document_ids
		return [{
			"content": "Scoped evidence",
			"filename": "Project Agreement.pdf",
			"document_id": "doc-a",
			"heading": "",
			"page_number": 1,
			"chunk_index": 0,
			"score": 0.91,
			"source": "vector",
		}]

	monkeypatch.setattr(handler, "_resolve_project_document_ids", fake_resolve_project_document_ids)
	monkeypatch.setattr(handler, "_vector_search", fake_vector_search)

	result=await handler.execute(
		context={"business_id": "biz-123"},
		input_data={"query": "payment terms", "project_id": "proj-1"},
	)

	assert seen["project_lookup"] == ("biz-123", "proj-1", None)
	assert seen["document_ids"] == ["doc-a", "doc-b"]
	assert result["project_scoped"] is True
	assert result["project_id"] == "proj-1"
	assert result["project_document_count"] == 2
	assert result["results"][0]["document_id"] == "doc-a"

@pytest.mark.asyncio
async def test_document_search_document_ids_scope_limits_search_to_exact_documents(monkeypatch):
	handler=make_document_search_handler()
	seen={}

	async def fake_resolve_document_scope_ids(*, business_id, document_ids):
		seen["scope_lookup"]=(business_id, document_ids)
		return document_ids

	async def fake_vector_search(query, business_id, limit, document_id=None, document_ids=None):
		seen["document_id"]=document_id
		seen["document_ids"]=document_ids
		return [{
			"content": "Matter-scoped evidence",
			"filename": "Order.pdf",
			"document_id": "doc-a",
			"heading": "",
			"page_number": 1,
			"chunk_index": 0,
			"score": 0.91,
			"source": "vector",
		}]

	monkeypatch.setattr(handler, "_resolve_document_scope_ids", fake_resolve_document_scope_ids)
	monkeypatch.setattr(handler, "_vector_search", fake_vector_search)

	result=await handler.execute(
		context={"business_id": "biz-123"},
		input_data={"query": "next hearing date", "document_ids": ["doc-a", "doc-b"]},
	)

	assert seen["scope_lookup"] == ("biz-123", ["doc-a", "doc-b"])
	assert seen["document_id"] is None
	assert seen["document_ids"] == ["doc-a", "doc-b"]
	assert result["document_list_scoped"] is True
	assert result["document_count"] == 2
	assert result["document_ids"] == ["doc-a", "doc-b"]
	assert result["results"][0]["document_id"] == "doc-a"

@pytest.mark.asyncio
async def test_document_search_accepts_filename_for_document_scope(monkeypatch):
	handler=make_document_search_handler()
	seen={}

	async def fake_vector_search(query, business_id, limit, document_id=None, document_ids=None):
		seen["document_id"]=document_id
		return [{
			"content": "Lease facts",
			"filename": "Lease Packet.docx",
			"document_id": "doc-lease",
			"heading": "",
			"page_number": 1,
			"chunk_index": 0,
			"score": 0.9,
			"source": "vector",
		}]

	monkeypatch.setattr(handler, "_vector_search", fake_vector_search)

	result=await handler.execute(
		context={"business_id": "biz-123"},
		input_data={"query": "rent grace period", "document_id": "Lease Packet.docx"},
	)

	assert seen["document_id"] == "doc-lease"
	assert result["document_scoped"] is True
	assert result["document_id"] == "doc-lease"
	assert result["results"][0]["document_id"] == "doc-lease"


@pytest.mark.asyncio
async def test_document_and_document_list_scope_intersection_empty_does_not_search(monkeypatch):
	handler = make_document_search_handler()

	async def fake_resolve_document_scope_id(*, business_id, document_id):
		return "doc-a"

	async def fake_resolve_document_scope_ids(*, business_id, document_ids):
		return ["doc-b"]

	async def fail_search(*_args, **_kwargs):
		raise AssertionError("Search layers should not run when explicit scopes do not intersect")

	monkeypatch.setattr(handler, "_resolve_document_scope_id", fake_resolve_document_scope_id)
	monkeypatch.setattr(handler, "_resolve_document_scope_ids", fake_resolve_document_scope_ids)
	monkeypatch.setattr(handler, "_vector_search", fail_search)
	monkeypatch.setattr(handler, "_text_search", fail_search)
	monkeypatch.setattr(handler, "_lexical_search", fail_search)
	monkeypatch.setattr(handler, "_overview_search", fail_search)

	result = await handler.execute(
		context={"business_id": "biz-123"},
		input_data={"query": "payment terms", "document_id": "doc-a", "document_ids": ["doc-b"]},
	)

	assert result["total"] == 0
	assert result["search_strategy"] == "none"
	assert result["document_scoped"] is True
	assert result["document_list_scoped"] is True
	assert result["document_count"] == 0


@pytest.mark.asyncio
async def test_document_scope_resolution_failure_stays_narrow_to_supplied_identifier():
	class FailingResolverCorpus(RecordingDocumentCorpus):
		async def resolve_document_id(self, *, business_id, identifier):
			raise RuntimeError("metadata lookup unavailable")

		async def vector_search_chunks(self, **kwargs):
			self.vector_calls.append(kwargs)
			return [
				{
					"content": "Fallback remains scoped to supplied identifier.",
					"document_filename": "Lease Packet.docx",
					"document_id": kwargs["document_id"],
					"heading": "",
					"page_number": 1,
					"chunk_index": 0,
					"score": 0.9,
				}
			]

	corpus = FailingResolverCorpus()
	handler = make_document_search_handler(corpus=corpus)

	result = await handler.execute(
		context={"business_id": "biz-123"},
		input_data={"query": "rent grace period", "document_id": "Lease Packet.docx"},
	)

	assert corpus.vector_calls[0]["document_id"] == "Lease Packet.docx"
	assert corpus.vector_calls[0]["document_ids"] is None
	assert result["document_scoped"] is True
	assert result["document_id"] == "Lease Packet.docx"


@pytest.mark.asyncio
async def test_project_scope_resolution_failure_returns_empty_without_broad_search(monkeypatch):
	class FailingProjectCorpus(RecordingDocumentCorpus):
		async def list_project_document_ids(self, *, business_id, project_id, document_id=None):
			raise RuntimeError("project lookup unavailable")

	handler = make_document_search_handler(corpus=FailingProjectCorpus())

	async def fail_search(*_args, **_kwargs):
		raise AssertionError("Project lookup failure must not become broad workspace search")

	monkeypatch.setattr(handler, "_vector_search", fail_search)
	monkeypatch.setattr(handler, "_text_search", fail_search)
	monkeypatch.setattr(handler, "_lexical_search", fail_search)
	monkeypatch.setattr(handler, "_overview_search", fail_search)

	result = await handler.execute(
		context={"business_id": "biz-123"},
		input_data={"query": "payment schedule", "project_id": "proj-404"},
	)

	assert result["total"] == 0
	assert result["search_strategy"] == "none"
	assert result["project_scoped"] is True
	assert result["project_document_count"] == 0
