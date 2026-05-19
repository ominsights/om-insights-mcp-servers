"""Embedding provider error types."""


class EmbeddingProviderError(RuntimeError):
	"""Provider call failed before a usable embedding was returned."""

	def __init__(self, message: str, *, provider: str, model: str, retryable: bool = False) -> None:
		super().__init__(message)
		self.provider = provider
		self.model = model
		self.retryable = retryable


class EmbeddingProviderUnavailable(EmbeddingProviderError):
	"""Provider is temporarily unavailable because its circuit is open."""
