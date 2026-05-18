"""Business Service Mongo-backed document corpus adapter."""

from typing import Any

from mcp_server.retrieval.protocols import DocumentCorpusProtocol


class BusinessServiceDocumentCorpus(DocumentCorpusProtocol):
	"""Read-only adapter over Business Service documents and document_chunks."""

	def __init__(self, db: Any):
		self._db = db

	@property
	def documents(self) -> Any:
		return self._db["documents"]

	@property
	def document_chunks(self) -> Any:
		return self._db["document_chunks"]
