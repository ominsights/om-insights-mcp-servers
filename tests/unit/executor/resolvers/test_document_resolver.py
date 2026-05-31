import pytest

from mcp_server.di.containers.resolvers import create_input_resolver_registry
from mcp_server.executor.resolvers.document_resolver import DocumentResolver, MultiDocumentResolver


class FakeCorpus:
	def __init__(self):
		self.chunk_calls=[]
		self.document = None

	async def find_document(self, **kwargs):
		return self.document

	async def get_document_chunks(self, **kwargs):
		self.chunk_calls.append(kwargs)
		return [{"document_id": kwargs["document_id"], "content": "Direction text"}]


@pytest.mark.asyncio
async def test_document_resolver_chunk_lookup_preserves_business_scope():
	corpus = FakeCorpus()
	resolver = DocumentResolver(corpus=corpus)

	chunks = await resolver._get_chunks("doc-a", business_id="biz-1", system_mode=False)

	assert chunks == [{"document_id": "doc-a", "content": "Direction text"}]
	assert corpus.chunk_calls == [{
		"document_id": "doc-a",
		"business_id": "biz-1",
		"system_mode": False,
		"limit": 100,
	}]


@pytest.mark.asyncio
async def test_document_resolver_chunk_lookup_allows_system_mode_without_business_scope():
	corpus = FakeCorpus()
	resolver = DocumentResolver(corpus=corpus)

	await resolver._get_chunks("doc-a", business_id=None, system_mode=True)

	assert corpus.chunk_calls == [{
		"document_id": "doc-a",
		"business_id": None,
		"system_mode": True,
		"limit": 100,
	}]


@pytest.mark.asyncio
async def test_document_resolver_uses_canonical_document_id_for_chunk_lookup():
	corpus = FakeCorpus()
	corpus.document = {"_id": "mongo-doc-a", "document_id": "doc-a", "filename": "Case File.pdf"}
	resolver = DocumentResolver(corpus=corpus)

	result = await resolver._resolve_impl("Case File.pdf", {"business_id": "biz-1", "query": "summarize this"})

	assert result == "Direction text"
	assert corpus.chunk_calls == [{
		"document_id": "doc-a",
		"business_id": "biz-1",
		"system_mode": False,
		"limit": 100,
	}]


def test_input_resolver_registry_does_not_guess_document_scope_from_query():
	corpus = FakeCorpus()
	registry = create_input_resolver_registry(
		document_resolver=DocumentResolver(corpus=corpus),
		multi_document_resolver=MultiDocumentResolver(corpus=corpus),
	)

	assert registry.get_applicable_resolvers({"query": "Summarize this document"}) == []
	assert [r.resolver_type for r in registry.get_applicable_resolvers({"document_id": "doc-a"})] == ["document"]
	assert [r.resolver_type for r in registry.get_applicable_resolvers({"document_ids": ["doc-a"]})] == [
		"multi_document"
	]
