"""Business Service Mongo-backed document corpus adapter."""

from typing import Any, Dict, List, Optional

from mcp_server.adapters.business_service.document_chunk_reader import BusinessServiceDocumentChunkReader
from mcp_server.adapters.business_service.document_metadata_reader import BusinessServiceDocumentMetadataReader
from mcp_server.retrieval.protocols import DocumentCorpusProtocol


class BusinessServiceDocumentCorpus(DocumentCorpusProtocol):
	"""Read-only corpus facade over Business Service documents and chunks.

	This is the only MCP runtime adapter that knows the current Business Service
	document corpus is Mongo-backed. Retrieval and resolvers depend on the method
	contract so a future BS HTTP endpoint, vector DB, or evidence graph can
	replace this adapter without rewriting tool execution code.
	"""

	def __init__(
		self,
		db: Any,
		*,
		documents_collection: str = "documents",
		chunks_collection: str = "document_chunks",
		vector_index_name: str = "vector_index",
	) -> None:
		self._metadata = BusinessServiceDocumentMetadataReader(db[documents_collection])
		self._chunks = BusinessServiceDocumentChunkReader(
			db[chunks_collection],
			vector_index_name=vector_index_name,
		)

	async def find_document(
		self,
		*,
		business_id: Optional[str],
		identifier: str,
		system_mode: bool = False,
		query_hint: str = "",
		projection: Optional[Dict[str, int]] = None,
	) -> Optional[Dict[str, Any]]:
		"""Find one document by canonical ID, Mongo ID, filename, or safe alias."""
		return await self._metadata.find_document(
			business_id=business_id,
			identifier=identifier,
			system_mode=system_mode,
			query_hint=query_hint,
			projection=projection,
		)

	async def find_document_by_filename_patterns(
		self,
		*,
		business_id: str,
		patterns: List[str],
		projection: Optional[Dict[str, int]] = None,
	) -> Optional[Dict[str, Any]]:
		"""Find one tenant-scoped document whose filename matches one pattern."""
		return await self._metadata.find_document_by_filename_patterns(
			business_id=business_id,
			patterns=patterns,
			projection=projection,
		)

	async def resolve_document_id(self, *, business_id: str, identifier: str) -> str:
		"""Resolve a user-facing identifier to the chunk document_id."""
		return await self._metadata.resolve_document_id(
			business_id=business_id,
			identifier=identifier,
		)

	async def resolve_document_ids(self, *, business_id: str, identifiers: List[str]) -> List[str]:
		"""Resolve many user-facing identifiers, preserving order and uniqueness."""
		return await self._metadata.resolve_document_ids(
			business_id=business_id,
			identifiers=identifiers,
		)

	async def list_project_document_ids(
		self,
		*,
		business_id: str,
		project_id: str,
		document_id: Optional[str] = None,
	) -> List[str]:
		"""Return document IDs belonging to one project and tenant."""
		return await self._metadata.list_project_document_ids(
			business_id=business_id,
			project_id=project_id,
			document_id=document_id,
		)

	async def get_document_chunks(
		self,
		*,
		document_id: str,
		business_id: Optional[str],
		system_mode: bool = False,
		limit: int = 100,
	) -> List[Dict[str, Any]]:
		"""Return ordered chunks for one document."""
		return await self._chunks.get_document_chunks(
			document_id=document_id,
			business_id=business_id,
			system_mode=system_mode,
			limit=limit,
		)

	async def vector_search_chunks(
		self,
		*,
		query_embedding: List[float],
		business_id: str,
		limit: int,
		document_id: Optional[str] = None,
		document_ids: Optional[List[str]] = None,
		num_candidates: Optional[int] = None,
	) -> List[Dict[str, Any]]:
		"""Run vector search over chunks and return normalized chunk docs."""
		return await self._chunks.vector_search_chunks(
			query_embedding=query_embedding,
			business_id=business_id,
			limit=limit,
			document_id=document_id,
			document_ids=document_ids,
			num_candidates=num_candidates,
		)

	async def text_search_chunks(
		self,
		*,
		query: str,
		business_id: str,
		limit: int,
		document_id: Optional[str] = None,
		document_ids: Optional[List[str]] = None,
	) -> List[Dict[str, Any]]:
		"""Run text search over chunks and return normalized chunk docs."""
		return await self._chunks.text_search_chunks(
			query=query,
			business_id=business_id,
			limit=limit,
			document_id=document_id,
			document_ids=document_ids,
		)

	async def lexical_candidate_chunks(
		self,
		*,
		business_id: str,
		limit: int,
		phrase: str,
		tokens: List[str],
		document_id: Optional[str] = None,
		document_ids: Optional[List[str]] = None,
	) -> List[Dict[str, Any]]:
		"""Return candidate chunks for lexical fallback scoring."""
		return await self._chunks.lexical_candidate_chunks(
			business_id=business_id,
			limit=limit,
			phrase=phrase,
			tokens=tokens,
			document_id=document_id,
			document_ids=document_ids,
		)

	async def overview_chunks(
		self,
		*,
		business_id: str,
		limit: int,
		document_id: Optional[str] = None,
		document_ids: Optional[List[str]] = None,
	) -> List[Dict[str, Any]]:
		"""Return first chunks for overview-style retrieval."""
		return await self._chunks.overview_chunks(
			business_id=business_id,
			limit=limit,
			document_id=document_id,
			document_ids=document_ids,
		)

	async def find_chunk_by_content_regex(
		self,
		*,
		business_id: str,
		pattern: str,
		projection: Optional[Dict[str, int]] = None,
	) -> Optional[Dict[str, Any]]:
		"""Find one chunk matching a content regex."""
		return await self._chunks.find_chunk_by_content_regex(
			business_id=business_id,
			pattern=pattern,
			projection=projection,
		)

	async def has_text_index(self) -> bool:
		"""Return whether the chunk source has a Mongo text index."""
		return await self._chunks.has_text_index()
