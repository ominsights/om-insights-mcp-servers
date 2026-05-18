"""Business Service adapter contracts for MCP.

MCP currently reads the Business Service document corpus directly from MongoDB
for low-latency retrieval. Keep that access behind this adapter boundary so a
future search service or vector store can replace the storage path.
"""

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class DocumentCorpusProtocol(Protocol):
	"""Document metadata and chunk collection boundary used by retrieval/resolvers."""

	@property
	def documents(self) -> Any:
		"""Return the document metadata collection/source."""
		...

	@property
	def document_chunks(self) -> Any:
		"""Return the document chunk collection/source."""
		...
