"""Document and project scope resolution for document search."""

from typing import List, Optional

from mcp_server.retrieval.protocols import DocumentCorpusProtocol

from .observability import current_logger


class ScopeResolverMixin:
	_corpus: DocumentCorpusProtocol

	async def _resolve_document_scope_id(self, *, business_id: str, document_id: str) -> str:
		"""Accept either internal document IDs or filenames for document-scoped search."""
		try:
				resolved_id = await self._corpus.resolve_document_id(
					business_id=business_id,
					identifier=document_id,
				)
				if not resolved_id:
					return ""
				if resolved_id != document_id:
					current_logger().info("Resolved document search scope by filename",
										  business_id=business_id, document_id=resolved_id)
					return resolved_id
		except Exception as error:
			current_logger().warning("Document scope resolution failed; using provided value",
									 business_id=business_id, error=str(error))
		return document_id

	async def _resolve_document_scope_ids(self, *, business_id: str, document_ids: List[str]) -> List[str]:
		return await self._corpus.resolve_document_ids(
			business_id=business_id,
			identifiers=document_ids,
		)

	async def _resolve_project_document_ids(self, *, business_id: str, project_id: str,
											document_id: Optional[str] = None) -> List[str]:
		"""Resolve project scope to document IDs because chunks are not denormalized with project_id."""
		try:
			return await self._corpus.list_project_document_ids(
				business_id=business_id,
				project_id=project_id,
				document_id=document_id,
			)
		except Exception as e:
			current_logger().warning("Project document scope lookup failed", business_id=business_id, project_id=project_id,
									 document_id=document_id, error=str(e))
			return []
