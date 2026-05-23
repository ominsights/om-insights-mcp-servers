import pytest

from mcp_server.retrieval import document_search as document_search_module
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


class _FakeCorpus:
	def __init__(self):
		self.vector_calls=[]

	async def resolve_document_id(self, *, business_id, identifier):
		if identifier == "Lease Packet.docx":
			return "doc-lease"
		return identifier

	async def resolve_document_ids(self, *, business_id, identifiers):
		return list(identifiers)

	async def list_project_document_ids(self, *, business_id, project_id, document_id=None):
		return []

	async def vector_search_chunks(self, **kwargs):
		self.vector_calls.append(kwargs)
		return []


class _FakeEmbeddingProvider:
	provider = "test"
	model = "test-embedding"
	dimensions = 2

	async def embed_text(self, _text):
		return [0.1, 0.2]

	def validate_runtime_contract(self):
		return None

	async def probe(self):
		return None

	async def close(self):
		return None


def _handler(corpus=None):
	return document_search_module.DocumentSearchHandler(
		corpus=corpus or _FakeCorpus(),
		embedding_provider=_FakeEmbeddingProvider(),
	)


def test_seeded_document_search_schema_declares_project_id():
	document_search=next(tool for tool in TOOLS if tool["slug"] == "document_search")

	assert "project_id" in document_search["input_schema"]["properties"]
	assert "document_ids" in document_search["input_schema"]["properties"]
	assert document_search["input_schema"]["properties"]["limit"]["minimum"] == 1
	assert document_search["input_schema"]["properties"]["limit"]["maximum"] == 25


@pytest.mark.asyncio
async def test_document_search_logs_layer_hit_counts(monkeypatch):
	fake_logger=_FakeLogger()
	monkeypatch.setattr(document_search_module, "logger", fake_logger)

	handler=_handler()

	async def fake_vector_search(query, business_id, limit, document_id=None, document_ids=None):
		return []

	async def fake_text_search(query, business_id, limit, seen_ids=None, document_id=None, document_ids=None):
		return []

	async def fake_lexical_search(query, business_id, limit, seen_ids=None, document_id=None, document_ids=None):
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

	async def fake_overview_search(business_id, limit, document_id=None, document_ids=None):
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
async def test_document_search_uses_document_corpus_boundary(monkeypatch):
	corpus = _FakeCorpus()
	handler=_handler(corpus)

	async def fake_text_search(query, business_id, limit, seen_ids=None, document_id=None, document_ids=None):
		return []

	async def fake_lexical_search(query, business_id, limit, seen_ids=None, document_id=None, document_ids=None):
		return []

	async def fake_overview_search(business_id, limit, document_id=None, document_ids=None):
		return []

	monkeypatch.setattr(handler, "_text_search", fake_text_search)
	monkeypatch.setattr(handler, "_lexical_search", fake_lexical_search)
	monkeypatch.setattr(handler, "_overview_search", fake_overview_search)

	await handler.execute(context={"business_id": "biz-123"}, input_data={"query": "payment terms"})

	assert corpus.vector_calls[0]["business_id"] == "biz-123"
	assert corpus.vector_calls[0]["limit"] == 10


@pytest.mark.asyncio
async def test_document_search_tops_up_missing_docs_for_scoped_comparison(monkeypatch):
	handler=_handler()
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


@pytest.mark.asyncio
async def test_document_search_project_scope_limits_search_to_project_documents(monkeypatch):
	handler=_handler()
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
async def test_document_search_clamps_limit_for_runtime_safety(monkeypatch):
	handler=_handler()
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
async def test_document_search_document_ids_scope_limits_search_to_exact_documents(monkeypatch):
	handler=_handler()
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
async def test_document_search_uses_overview_for_scoped_multi_document_summary(monkeypatch):
	handler=_handler()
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


@pytest.mark.asyncio
async def test_document_search_empty_document_ids_scope_does_not_fall_back_to_all_documents(monkeypatch):
	handler=_handler()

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
	handler=_handler()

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
	handler=_handler()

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
	handler=_handler()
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
