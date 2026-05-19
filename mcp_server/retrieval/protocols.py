"""Retrieval capability contracts."""

from typing import Any, Dict, List, Optional, Protocol, runtime_checkable


@runtime_checkable
class DocumentCorpusProtocol(Protocol):
	"""Read-only document corpus contract used by retrieval and resolvers.

	The concrete implementation may read Business Service MongoDB today, an
	HTTP retrieval provider tomorrow, or a dedicated evidence graph later. MCP
	runtime code must not reach through this protocol to raw collections.
	"""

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
		...

	async def find_document_by_filename_patterns(
		self,
		*,
		business_id: str,
		patterns: List[str],
		projection: Optional[Dict[str, int]] = None,
	) -> Optional[Dict[str, Any]]:
		"""Find one tenant-scoped document whose filename matches one pattern."""
		...

	async def resolve_document_id(self, *, business_id: str, identifier: str) -> str:
		"""Resolve a user-facing document identifier to the chunk document_id."""
		...

	async def resolve_document_ids(self, *, business_id: str, identifiers: List[str]) -> List[str]:
		"""Resolve many user-facing document identifiers, preserving order."""
		...

	async def list_project_document_ids(
		self,
		*,
		business_id: str,
		project_id: str,
		document_id: Optional[str] = None,
	) -> List[str]:
		"""Return document IDs belonging to one project and tenant."""
		...

	async def get_document_chunks(
		self,
		*,
		document_id: str,
		business_id: Optional[str],
		system_mode: bool = False,
		limit: int = 100,
	) -> List[Dict[str, Any]]:
		"""Return ordered chunks for one document."""
		...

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
		...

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
		...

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
		...

	async def overview_chunks(
		self,
		*,
		business_id: str,
		limit: int,
		document_id: Optional[str] = None,
		document_ids: Optional[List[str]] = None,
	) -> List[Dict[str, Any]]:
		"""Return first chunks for overview-style retrieval."""
		...

	async def find_chunk_by_content_regex(
		self,
		*,
		business_id: str,
		pattern: str,
		projection: Optional[Dict[str, int]] = None,
	) -> Optional[Dict[str, Any]]:
		"""Find one chunk matching a content regex."""
		...

	async def has_text_index(self) -> bool:
		"""Return whether the corpus chunk source has a text index."""
		...
