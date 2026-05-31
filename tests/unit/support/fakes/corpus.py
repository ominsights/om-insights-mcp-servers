from typing import Any


class RecordingDocumentCorpus:
	"""Document corpus fake that records retrieval calls without touching BS or MongoDB."""

	def __init__(self):
		self.vector_calls: list[dict[str, Any]] = []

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


class FakeEmbeddingProvider:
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
