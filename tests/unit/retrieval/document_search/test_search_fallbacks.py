import pytest

from mcp_server.retrieval import document_search as document_search_module
from tests.unit.support.fakes.corpus import FakeEmbeddingProvider
from tests.unit.support.fakes.document_search import make_document_search_handler


class _FailingEmbeddingProvider(FakeEmbeddingProvider):
	async def embed_text(self, _text):
		raise RuntimeError("embedding provider unavailable")


class _FallbackCorpus:
	def __init__(self):
		self.vector_calls = []
		self.text_calls = []
		self.lexical_calls = []
		self.overview_calls = []
		self.text_index_checks = 0

	async def vector_search_chunks(self, **kwargs):
		self.vector_calls.append(kwargs)
		return []

	async def has_text_index(self):
		self.text_index_checks += 1
		return True

	async def text_search_chunks(self, **kwargs):
		self.text_calls.append(kwargs)
		return [
			{
				"content": "The tenant must pay renewal charges before possession.",
				"document_filename": "Lease.pdf",
				"document_id": "doc-lease",
				"heading": "Renewal",
				"page_number": 3,
				"chunk_index": 2,
				"score": 7.5,
			}
		]

	async def lexical_candidate_chunks(self, **kwargs):
		self.lexical_calls.append(kwargs)
		return []

	async def overview_chunks(self, **kwargs):
		self.overview_calls.append(kwargs)
		return []


class _MissingTextIndexCorpus(_FallbackCorpus):
	async def text_search_chunks(self, **kwargs):
		self.text_calls.append(kwargs)
		raise RuntimeError("text index required for $text query")

	async def lexical_candidate_chunks(self, **kwargs):
		self.lexical_calls.append(kwargs)
		return [
			{
				"content": "Renewal clause requires written notice.",
				"document_filename": "Lease.pdf",
				"document_id": "doc-lease",
				"heading": "Renewal",
				"page_number": 4,
				"chunk_index": 3,
			}
		]


@pytest.mark.asyncio
async def test_document_search_skips_vector_corpus_when_embedding_fails_and_uses_text_fallback():
	corpus = _FallbackCorpus()
	handler = document_search_module.DocumentSearchHandler(
		corpus=corpus,
		embedding_provider=_FailingEmbeddingProvider(),
	)

	result = await handler.execute(
		context={"business_id": "biz-123"},
		input_data={"query": "renewal charges", "limit": 5},
	)

	assert result["search_strategy"] == "text"
	assert result["results"][0]["source"] == "text"
	assert result["results"][0]["score"] == 0.75
	assert corpus.vector_calls == []
	assert corpus.text_calls[0]["business_id"] == "biz-123"
	assert corpus.text_calls[0]["limit"] == 5


@pytest.mark.asyncio
async def test_document_search_disables_text_layer_after_missing_index_and_keeps_lexical_fallback():
	corpus = _MissingTextIndexCorpus()
	handler = document_search_module.DocumentSearchHandler(
		corpus=corpus,
		embedding_provider=FakeEmbeddingProvider(),
	)

	first = await handler.execute(
		context={"business_id": "biz-123"},
		input_data={"query": "renewal clause", "limit": 5},
	)
	second = await handler.execute(
		context={"business_id": "biz-123"},
		input_data={"query": "renewal clause", "limit": 5},
	)

	assert first["search_strategy"] == "lexical"
	assert second["search_strategy"] == "lexical"
	assert handler._text_index_available is False
	assert corpus.text_index_checks == 1
	assert len(corpus.text_calls) == 1
	assert len(corpus.lexical_calls) == 2


@pytest.mark.asyncio
async def test_coverage_search_falls_back_lexical_then_text_then_overview_per_missing_document(monkeypatch):
	handler = make_document_search_handler()
	calls = []

	async def fake_lexical_search(query, business_id, limit, seen_ids=None, document_id=None, document_ids=None):
		calls.append(("lexical", document_id))
		if document_id == "doc-lexical":
			return [
				{
					"content": "Lexical hit",
					"filename": "Lexical.pdf",
					"document_id": document_id,
					"heading": "",
					"page_number": 1,
					"chunk_index": 0,
					"score": 0.8,
					"source": "lexical",
				}
			]
		return []

	async def fake_text_search(query, business_id, limit, seen_ids=None, document_id=None, document_ids=None):
		calls.append(("text", document_id))
		if document_id == "doc-text":
			return [
				{
					"content": "Text hit",
					"filename": "Text.pdf",
					"document_id": document_id,
					"heading": "",
					"page_number": 1,
					"chunk_index": 0,
					"score": 0.7,
					"source": "text",
				}
			]
		return []

	async def fake_overview_search(business_id, limit, document_id=None, document_ids=None):
		calls.append(("overview", document_id))
		return [
			{
				"content": "Overview hit",
				"filename": "Overview.pdf",
				"document_id": document_id,
				"heading": "",
				"page_number": 1,
				"chunk_index": 0,
				"score": 1.0,
				"source": "overview",
			}
		]

	monkeypatch.setattr(handler, "_lexical_search", fake_lexical_search)
	monkeypatch.setattr(handler, "_text_search", fake_text_search)
	monkeypatch.setattr(handler, "_overview_search", fake_overview_search)

	results = await handler._coverage_search(
		"compare terms",
		"biz-123",
		["doc-lexical", "doc-text", "doc-overview"],
		seen_ids=set(),
	)

	assert calls == [
		("lexical", "doc-lexical"),
		("lexical", "doc-text"),
		("text", "doc-text"),
		("lexical", "doc-overview"),
		("text", "doc-overview"),
		("overview", "doc-overview"),
	]
	assert [result["document_id"] for result in results] == ["doc-lexical", "doc-text", "doc-overview"]
	assert [result["source"] for result in results] == ["lexical_coverage", "text_coverage", "overview_coverage"]
