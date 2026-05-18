"""Input resolver contracts.

Used by: TemplateExecutor, NativeExecutor, and InputResolverRegistry.
Implemented by: document and auto-document resolver modules.
"""

from typing import Any, Dict, List, Protocol, runtime_checkable


@runtime_checkable
class InputResolverProtocol(Protocol):
	"""Contract for enriching a tool input reference into executable data."""

	@property
	def resolver_type(self) -> str:
		"""Resolver identifier."""
		...

	@property
	def input_field(self) -> str:
		"""Input field consumed by this resolver."""
		...

	@property
	def output_field(self) -> str:
		"""Output field produced by this resolver."""
		...

	def can_resolve(self, input_data: Dict[str, Any]) -> bool:
		"""Return whether this resolver applies to the current input."""
		...

	async def resolve(self, input_data: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
		"""Return enriched input."""
		...


@runtime_checkable
class InputResolverRegistryProtocol(Protocol):
	"""Resolver chain contract."""

	def register(self, resolver: InputResolverProtocol) -> None:
		"""Register a resolver."""
		...

	def get_applicable_resolvers(self, input_data: Dict[str, Any]) -> List[InputResolverProtocol]:
		"""Return applicable resolvers."""
		...

	async def resolve_all(self, input_data: Dict[str, Any], context: Dict[str, Any]) -> tuple[Dict[str, Any], List[str]]:
		"""Apply all applicable resolvers."""
		...
