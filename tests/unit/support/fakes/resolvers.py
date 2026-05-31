from typing import Any

from mcp_server.executor.resolvers.input_resolver_base import InputResolverBase


class FakeDocumentResolver(InputResolverBase):
	"""Hydrates an explicit document_id into deterministic text."""

	def __init__(self, content: str = "This is mock document content."):
		self._content = content

	@property
	def resolver_type(self) -> str:
		return "document"

	@property
	def input_field(self) -> str:
		return "document_id"

	@property
	def output_field(self) -> str:
		return "document_text"

	async def _resolve_impl(self, input_value: Any, context: dict[str, Any]) -> str:
		return self._content


class FakeMultiDocumentResolver(InputResolverBase):
	"""Hydrates explicit document_ids and asserts execution token budget is carried."""

	@property
	def resolver_type(self) -> str:
		return "multi_document"

	@property
	def input_field(self) -> str:
		return "document_ids"

	@property
	def output_field(self) -> str:
		return "document_texts"

	async def _resolve_impl(self, input_value: Any, context: dict[str, Any]) -> list[dict[str, str]]:
		assert context["token_budget"] == 800
		return [
			{"document_id": doc_id, "content": "ORDER: respondent shall file reply in two weeks."}
			for doc_id in input_value
		]


class FailingDocumentResolver(FakeDocumentResolver):
	"""Raises a configured error from the resolver implementation."""

	def __init__(self, error: Exception):
		super().__init__()
		self._error = error

	async def _resolve_impl(self, input_value: Any, context: dict[str, Any]) -> str:
		raise self._error
