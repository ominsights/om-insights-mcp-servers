"""Embedding provider contracts for retrieval."""

from typing import List, Protocol, runtime_checkable


@runtime_checkable
class EmbeddingProviderProtocol(Protocol):
	"""Managed query-embedding provider used by retrieval strategies."""

	@property
	def provider(self) -> str:
		"""Provider name, such as openai or bedrock."""
		...

	@property
	def model(self) -> str:
		"""Embedding model identifier."""
		...

	@property
	def dimensions(self) -> int:
		"""Expected embedding vector dimensions."""
		...

	def validate_runtime_contract(self) -> None:
		"""Fail fast when provider/model/dimensions drift from the corpus contract."""
		...

	async def probe(self) -> None:
		"""Optionally verify the provider with a tiny startup call."""
		...

	async def embed_text(self, text: str) -> List[float]:
		"""Return an embedding vector for query text."""
		...

	async def close(self) -> None:
		"""Close provider-owned SDK clients or pooled transports."""
		...
