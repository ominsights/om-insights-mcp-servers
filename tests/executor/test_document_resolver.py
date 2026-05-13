import pytest

from mcp_server.executor.resolvers.document_resolver import DocumentResolver


class FakeCursor:
    def __init__(self, docs):
        self._docs = docs
        self.sort_args = None
        self.limit_value = None

    def sort(self, *args):
        self.sort_args = args
        return self

    def limit(self, value):
        self.limit_value = value
        return self

    async def to_list(self, length):
        return self._docs[:length]


class FakeCollection:
    def __init__(self, docs):
        self.docs = docs
        self.last_query = None

    def find(self, query):
        self.last_query = query
        return FakeCursor(self.docs)


class FakeDb:
    def __init__(self):
        self.document_chunks = FakeCollection([{"document_id": "doc-a", "content": "Direction text"}])

    def __getitem__(self, name):
        if name == "document_chunks":
            return self.document_chunks
        raise KeyError(name)


@pytest.mark.asyncio
async def test_document_resolver_chunk_lookup_preserves_business_scope():
    db = FakeDb()
    resolver = DocumentResolver(db=db)

    chunks = await resolver._get_chunks("doc-a", business_id="biz-1", system_mode=False)

    assert chunks == [{"document_id": "doc-a", "content": "Direction text"}]
    assert db.document_chunks.last_query == {"document_id": "doc-a", "business_id": "biz-1"}


@pytest.mark.asyncio
async def test_document_resolver_chunk_lookup_allows_system_mode_without_business_scope():
    db = FakeDb()
    resolver = DocumentResolver(db=db)

    await resolver._get_chunks("doc-a", business_id=None, system_mode=True)

    assert db.document_chunks.last_query == {"document_id": "doc-a"}
