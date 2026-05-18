"""Document and project scope resolution for document search."""

from typing import List, Optional

from mcp_server.retrieval.protocols import DocumentCorpusProtocol

from .observability import current_logger
from .scoring import optional_text


class ScopeResolverMixin:
	_corpus: DocumentCorpusProtocol

	@staticmethod
	def _canonical_document_id(document: dict, fallback: str) -> str:
		"""Return the ID used by document_chunks.document_id."""
		return str(document.get("document_id") or document.get("_id") or fallback)

	async def _resolve_document_scope_id(self, *, business_id: str, document_id: str) -> str:
		"""Accept either internal document IDs or filenames for document-scoped search."""
		try:
			documents = self._corpus.documents
			document = await documents.find_one(
				{"document_id": document_id, "business_id": business_id},
				{"_id": 1, "document_id": 1},
			)
			if document:
				return self._canonical_document_id(document, document_id)

			document = await documents.find_one(
				{"_id": document_id, "business_id": business_id},
				{"_id": 1, "document_id": 1},
			)
			if document:
				return self._canonical_document_id(document, document_id)

			document = await documents.find_one(
				{"filename": document_id, "business_id": business_id},
				{"_id": 1, "document_id": 1},
			)
			if document:
				resolved_id = self._canonical_document_id(document, document_id)
				current_logger().info("Resolved document search scope by filename",
									  business_id=business_id, document_id=resolved_id)
				return resolved_id
		except Exception as error:
			current_logger().warning("Document scope resolution failed; using provided value",
									 business_id=business_id, error=str(error))
		return document_id

	async def _resolve_document_scope_ids(self, *, business_id: str, document_ids: List[str]) -> List[str]:
		resolved = []
		seen = set()
		for value in document_ids:
			document_id = await self._resolve_document_scope_id(
				business_id=business_id,
				document_id=value,
			)
			if document_id and document_id not in seen:
				seen.add(document_id)
				resolved.append(document_id)
		return resolved

	async def _resolve_project_document_ids(self, *, business_id: str, project_id: str,
											document_id: Optional[str] = None) -> List[str]:
		"""Resolve project scope to document IDs because chunks are not denormalized with project_id."""
		query = {"business_id": business_id, "project_id": project_id}
		if document_id:
			query["document_id"] = document_id
		try:
			documents = self._corpus.documents
			cursor = documents.find(query, {"document_id": 1, "_id": 1})
			document_ids = []
			seen = set()
			async for doc in cursor:
				doc_id = optional_text(doc.get("document_id") or doc.get("_id"))
				if doc_id and doc_id not in seen:
					seen.add(doc_id)
					document_ids.append(doc_id)
			return document_ids
		except Exception as e:
			current_logger().warning("Project document scope lookup failed", business_id=business_id, project_id=project_id,
									 document_id=document_id, error=str(e))
			return []
