import pytest

from mcp_server.executor.handlers.core import document_search as document_search_module
from scripts.seed_tools import TOOLS


class _FakeLogger:
	def __init__(self):
		self.records=[]

	def info(self, message, **kwargs):
		self.records.append(("info", message, kwargs))

	def debug(self, message, **kwargs):
		self.records.append(("debug", message, kwargs))

	def warning(self, message, **kwargs):
		self.records.append(("warning", message, kwargs))


class _FakeDocuments:
	def __init__(self):
		self.queries=[]

	async def find_one(self, query, projection=None):
		self.queries.append((query, projection))
		if query.get("filename") == "Lease Packet.docx":
			return {"_id": "doc-lease"}
		return None


def test_seeded_document_search_schema_declares_project_id():
	document_search=next(tool for tool in TOOLS if tool["slug"] == "document_search")

	assert "project_id" in document_search["input_schema"]["properties"]


@pytest.mark.asyncio
async def test_document_search_logs_layer_hit_counts(monkeypatch):
	fake_logger=_FakeLogger()
	monkeypatch.setattr(document_search_module, "logger", fake_logger)

	handler=document_search_module.DocumentSearchHandler(db={"document_chunks": object()})

	async def fake_vector_search(collection, query, business_id, limit, document_id=None, document_ids=None):
		return []

	async def fake_text_search(collection, query, business_id, limit, seen_ids=None, document_id=None, document_ids=None):
		return []

	async def fake_lexical_search(collection, query, business_id, limit, seen_ids=None, document_id=None, document_ids=None):
		return [{
			"content": "Chronology excerpt",
			"filename": "05_HR_Policy_and_Incident_Review_Packet.docx",
			"document_id": "doc-hr-1",
			"heading": "",
			"page_number": 1,
			"chunk_index": 0,
			"score": 0.44,
			"source": "lexical",
		}]

	async def fake_overview_search(collection, business_id, limit, document_id=None, document_ids=None):
		return []

	monkeypatch.setattr(handler, "_vector_search", fake_vector_search)
	monkeypatch.setattr(handler, "_text_search", fake_text_search)
	monkeypatch.setattr(handler, "_lexical_search", fake_lexical_search)
	monkeypatch.setattr(handler, "_overview_search", fake_overview_search)

	result=await handler.execute(
		context={"business_id": "biz-123"},
		input_data={"query": "Explain me the order of events in this case."},
	)

	assert result["search_strategy"] == "lexical"
	final_log=next(
		record for record in fake_logger.records
		if record[0] == "info" and record[1] == "Document search complete"
	)
	log_fields=final_log[2]
	assert log_fields["vector_hit_count"] == 0
	assert log_fields["text_hit_count"] == 0
	assert log_fields["lexical_hit_count"] == 1
	assert log_fields["overview_hit_count"] == 0
	assert log_fields["overview_requested"] is False


@pytest.mark.asyncio
async def test_document_search_project_scope_limits_search_to_project_documents(monkeypatch):
	handler=document_search_module.DocumentSearchHandler(db={"document_chunks": object()})
	seen={}

	async def fake_resolve_project_document_ids(*, business_id, project_id, document_id=None):
		seen["project_lookup"]=(business_id, project_id, document_id)
		return ["doc-a", "doc-b"]

	async def fake_vector_search(collection, query, business_id, limit, document_id=None, document_ids=None):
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
async def test_document_search_project_scope_returns_empty_when_project_has_no_documents(monkeypatch):
	handler=document_search_module.DocumentSearchHandler(db={"document_chunks": object()})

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


@pytest.mark.asyncio
async def test_document_search_accepts_filename_for_document_scope(monkeypatch):
	documents=_FakeDocuments()
	handler=document_search_module.DocumentSearchHandler(db={
		"document_chunks": object(),
		"documents": documents,
	})
	seen={}

	async def fake_vector_search(collection, query, business_id, limit, document_id=None, document_ids=None):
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
