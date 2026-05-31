import pytest

from mcp_server.retrieval import document_search as document_search_module
from scripts.seed_tools import TOOLS
from tests.unit.support.fakes.corpus import RecordingDocumentCorpus
from tests.unit.support.fakes.document_search import make_document_search_handler
from tests.unit.support.fakes.logging import RecordingLogger


@pytest.mark.asyncio
async def test_document_search_logs_layer_hit_counts(monkeypatch):
	fake_logger=RecordingLogger()
	monkeypatch.setattr(document_search_module, "logger", fake_logger)

	handler=make_document_search_handler()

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
	corpus = RecordingDocumentCorpus()
	handler=make_document_search_handler(corpus)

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
