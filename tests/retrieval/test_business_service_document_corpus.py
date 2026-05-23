import pytest

from mcp_server.adapters.business_service.document_corpus import BusinessServiceDocumentCorpus
from mcp_server.adapters.business_service.document_metadata_reader import BusinessServiceDocumentMetadataReader


class _AsyncCursor:
	def __init__(self, docs):
		self._docs = list(docs)
		self.sort_calls = []
		self.limit_value = None

	def sort(self, *args):
		self.sort_calls.append(args)
		return self

	def limit(self, value):
		self.limit_value = value
		return self

	async def to_list(self, length=None):
		if length is None:
			return list(self._docs)
		return list(self._docs[:length])


class _FakeCollection:
	def __init__(self, docs=None, indexes=None):
		self.docs = list(docs or [])
		self.indexes = indexes or {}
		self.find_one_calls = []
		self.find_calls = []
		self.aggregate_calls = []
		self.last_cursor = None

	async def find_one(self, query, projection=None):
		self.find_one_calls.append((query, projection))
		for doc in self.docs:
			if all(_matches(doc, key, value) for key, value in query.items()):
				return dict(doc)
		return None

	def find(self, query, projection=None):
		self.find_calls.append((query, projection))
		cursor = _AsyncCursor([doc for doc in self.docs if all(_matches(doc, key, value) for key, value in query.items())])
		self.last_cursor = cursor
		return cursor

	def aggregate(self, pipeline):
		self.aggregate_calls.append(pipeline)
		return _AsyncCursor(self.docs)

	async def index_information(self):
		return self.indexes


class _FakeDb:
	def __init__(self, **collections):
		self.collections = collections

	def __getitem__(self, name):
		return self.collections[name]


def _matches(doc, key, expected):
	if key == "$or":
		return any(all(_matches(doc, sub_key, sub_value) for sub_key, sub_value in clause.items()) for clause in expected)
	if key == "$text":
		return True
	if isinstance(expected, dict) and "$in" in expected:
		return doc.get(key) in expected["$in"]
	if isinstance(expected, dict) and "$regex" in expected:
		return True
	return doc.get(key) == expected


def test_metadata_reader_numeric_alias_regex_stays_vertical_agnostic():
	pattern = BusinessServiceDocumentMetadataReader._alias_regex(
		identifier="document 02",
		query_hint="vendor agreement 02",
	)

	assert pattern == r"^0*2(?=[_ .-]|$)"
	assert not any(term in pattern.lower() for term in ("vendor", "agreement", "contract", "case", "financial", "hr"))
	assert BusinessServiceDocumentMetadataReader._alias_regex(identifier="2", query_hint="vendor agreement 02") is None
	assert BusinessServiceDocumentMetadataReader._alias_regex(identifier="2", query_hint="document 02") == r"^0*2(?=[_ .-]|$)"


@pytest.mark.asyncio
async def test_corpus_scopes_chunk_reads_to_business_unless_system_mode():
	chunks = _FakeCollection([{"document_id": "doc-1", "business_id": "biz-1", "chunk_index": 0}])
	corpus = BusinessServiceDocumentCorpus(_FakeDb(documents=_FakeCollection(), document_chunks=chunks))

	await corpus.get_document_chunks(document_id="doc-1", business_id="biz-1", limit=25)
	await corpus.get_document_chunks(document_id="doc-1", business_id="biz-1", system_mode=True, limit=25)

	assert chunks.find_calls[0][0] == {"document_id": "doc-1", "business_id": "biz-1"}
	assert chunks.find_calls[1][0] == {"document_id": "doc-1"}
	assert chunks.last_cursor.sort_calls[-1] == ("chunk_index", 1)
	assert chunks.last_cursor.limit_value == 25


@pytest.mark.asyncio
async def test_corpus_vector_search_preserves_scope_and_candidate_budget():
	chunks = _FakeCollection([{"document_id": "doc-a", "business_id": "biz-1", "score": 0.9}])
	corpus = BusinessServiceDocumentCorpus(
		_FakeDb(documents=_FakeCollection(), document_chunks=chunks),
		vector_index_name="custom_vector_index",
	)

	await corpus.vector_search_chunks(
		query_embedding=[0.1, 0.2],
		business_id="biz-1",
		limit=3,
		document_ids=["doc-a", "doc-b"],
		num_candidates=50,
	)

	vector_stage = chunks.aggregate_calls[0][0]["$vectorSearch"]
	assert vector_stage["index"] == "custom_vector_index"
	assert vector_stage["numCandidates"] == 50
	assert vector_stage["limit"] == 3
	assert vector_stage["filter"] == {"business_id": "biz-1", "document_id": {"$in": ["doc-a", "doc-b"]}}


@pytest.mark.asyncio
async def test_corpus_resolves_document_id_from_business_scoped_metadata():
	documents = _FakeCollection([
		{"_id": "mongo-doc", "document_id": "doc-canonical", "business_id": "biz-1", "filename": "Lease.pdf"}
	])
	corpus = BusinessServiceDocumentCorpus(_FakeDb(documents=documents, document_chunks=_FakeCollection()))

	resolved = await corpus.resolve_document_id(business_id="biz-1", identifier="doc-canonical")

	assert resolved == "doc-canonical"
	assert documents.find_one_calls[0][0] == {"document_id": "doc-canonical", "business_id": "biz-1"}


@pytest.mark.asyncio
async def test_corpus_does_not_echo_unresolved_document_ids():
	documents = _FakeCollection([
		{"_id": "mongo-doc", "document_id": "doc-canonical", "business_id": "biz-2", "filename": "Lease.pdf"}
	])
	corpus = BusinessServiceDocumentCorpus(_FakeDb(documents=documents, document_chunks=_FakeCollection()))

	resolved = await corpus.resolve_document_ids(business_id="biz-1", identifiers=["doc-canonical"])

	assert resolved == []
	assert documents.find_one_calls[0][0] == {"document_id": "doc-canonical", "business_id": "biz-1"}


@pytest.mark.asyncio
async def test_corpus_lists_project_document_ids_without_exposing_document_collection():
	documents = _FakeCollection([
		{"_id": "mongo-a", "document_id": "doc-a", "business_id": "biz-1", "project_id": "proj-1"},
		{"_id": "mongo-b", "document_id": "doc-b", "business_id": "biz-1", "project_id": "proj-1"},
		{"_id": "mongo-c", "document_id": "doc-c", "business_id": "biz-2", "project_id": "proj-1"},
	])
	corpus = BusinessServiceDocumentCorpus(_FakeDb(documents=documents, document_chunks=_FakeCollection()))

	document_ids = await corpus.list_project_document_ids(business_id="biz-1", project_id="proj-1")

	assert document_ids == ["doc-a", "doc-b"]
	assert documents.find_calls[0][0] == {"business_id": "biz-1", "project_id": "proj-1"}


@pytest.mark.asyncio
async def test_corpus_text_index_detection_is_owned_by_adapter():
	chunks = _FakeCollection(indexes={"content_text": {"key": [("content", "text")]}})
	corpus = BusinessServiceDocumentCorpus(_FakeDb(documents=_FakeCollection(), document_chunks=chunks))

	assert await corpus.has_text_index() is True
