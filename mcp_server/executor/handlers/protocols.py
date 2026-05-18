"""Native handler contracts.

Used by: HandlerRegistry and NativeExecutor.
Implemented by: document_search and future native handlers.
"""

from typing import Any, Dict, List, Optional, Protocol, runtime_checkable


@runtime_checkable
class NativeToolProtocol(Protocol):
	"""Contract for a native Python tool handler."""

	@property
	def slug(self) -> str:
		"""Handler identifier matching tool.implementation.handler."""
		...

	async def execute(self, context: Dict[str, Any], input_data: Dict[str, Any]) -> Dict[str, Any]:
		"""Execute the handler with enriched input."""
		...


@runtime_checkable
class HandlerRegistryProtocol(Protocol):
	"""Registry contract for native handlers."""

	def register(self, handler: NativeToolProtocol) -> None:
		"""Register a handler."""
		...

	def get(self, slug: str) -> Optional[NativeToolProtocol]:
		"""Return a handler by slug."""
		...

	def list_handlers(self) -> List[str]:
		"""Return registered handler slugs."""
		...
