"""Business Service document chunk read/search model for the corpus adapter."""

import re
from typing import Any, Dict, List, Optional


class BusinessServiceDocumentChunkReader:
	"""Owns Business Service `document_chunks` reads for MCP retrieval."""

	def __init__(self, chunks: Any, *, vector_index_name: str = "vector_index") -> None:
		self._chunks = chunks
		self._vector_index_name = vector_index_name

	async def get_document_chunks(
		self,
		*,
		document_id: str,
		business_id: Optional[str],
		system_mode: bool = False,
		limit: int = 100,
	) -> List[Dict[str, Any]]:
		"""Return ordered chunks for one document."""
		query = {"document_id": document_id}
		if business_id and not system_mode:
			query["business_id"] = business_id
		cursor = self._chunks.find(query).sort("chunk_index", 1).limit(limit)
		return await self._to_list(cursor, limit)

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
		vector_filter = {"business_id": business_id}
		self._apply_document_scope(vector_filter, document_id=document_id, document_ids=document_ids)
		pipeline = [
			{
				"$vectorSearch": {
					"index": self._vector_index_name,
					"path": "embedding",
					"queryVector": query_embedding,
					"numCandidates": num_candidates if num_candidates is not None else limit * 10,
					"limit": limit,
					"filter": vector_filter,
				}
			},
			{
				"$project": {
					"content": 1,
					"document_filename": 1,
					"document_id": 1,
					"heading": 1,
					"page_number": 1,
					"chunk_index": 1,
					"score": {"$meta": "vectorSearchScore"},
				}
			},
		]
		return await self._to_list(self._chunks.aggregate(pipeline), limit)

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
		match_filter = {"business_id": business_id, "$text": {"$search": query}}
		self._apply_document_scope(match_filter, document_id=document_id, document_ids=document_ids)
		cursor = self._chunks.find(
			match_filter,
			{
				"score": {"$meta": "textScore"},
				"content": 1,
				"document_filename": 1,
				"document_id": 1,
				"heading": 1,
				"page_number": 1,
				"chunk_index": 1,
			},
		).sort([("score", {"$meta": "textScore"})]).limit(limit)
		return await self._to_list(cursor, limit)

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
		or_clauses = []
		if len(phrase) >= 4:
			escaped_phrase = re.escape(phrase)
			for field in ("content", "document_filename", "heading"):
				or_clauses.append({field: {"$regex": escaped_phrase, "$options": "i"}})
		if tokens:
			token_pattern = "|".join(re.escape(token) for token in tokens)
			for field in ("content", "document_filename", "heading"):
				or_clauses.append({field: {"$regex": token_pattern, "$options": "i"}})
		if not or_clauses:
			return []
		match_filter = {"business_id": business_id, "$or": or_clauses}
		self._apply_document_scope(match_filter, document_id=document_id, document_ids=document_ids)
		lookup_limit = max(limit * 20, 40)
		cursor = self._chunks.find(
			match_filter,
			{
				"content": 1,
				"document_filename": 1,
				"document_id": 1,
				"heading": 1,
				"page_number": 1,
				"chunk_index": 1,
			},
		).limit(lookup_limit)
		return await self._to_list(cursor, lookup_limit)

	async def overview_chunks(
		self,
		*,
		business_id: str,
		limit: int,
		document_id: Optional[str] = None,
		document_ids: Optional[List[str]] = None,
	) -> List[Dict[str, Any]]:
		"""Return first chunks for overview-style retrieval."""
		match_filter = {"business_id": business_id, "chunk_index": 0}
		self._apply_document_scope(match_filter, document_id=document_id, document_ids=document_ids)
		pipeline = [
			{"$match": match_filter},
			{"$sort": {"document_filename": 1}},
			{"$limit": limit},
			{
				"$project": {
					"content": 1,
					"document_filename": 1,
					"document_id": 1,
					"heading": 1,
					"page_number": 1,
					"chunk_index": 1,
				}
			},
		]
		return await self._to_list(self._chunks.aggregate(pipeline), limit)

	async def find_chunk_by_content_regex(
		self,
		*,
		business_id: str,
		pattern: str,
		projection: Optional[Dict[str, int]] = None,
	) -> Optional[Dict[str, Any]]:
		"""Find one chunk matching a content regex."""
		return await self._chunks.find_one(
			{"business_id": business_id, "content": {"$regex": pattern, "$options": "i"}},
			projection,
		)

	async def has_text_index(self) -> bool:
		"""Return whether the chunk source has a Mongo text index."""
		indexes = await self._chunks.index_information()
		return any(
			any(key_type == "text" for _, key_type in spec.get("key", []))
			for spec in indexes.values()
		)

	@staticmethod
	def _apply_document_scope(
		filter_doc: Dict[str, Any],
		*,
		document_id: Optional[str] = None,
		document_ids: Optional[List[str]] = None,
	) -> None:
		if document_ids:
			filter_doc["document_id"] = document_ids[0] if len(document_ids) == 1 else {"$in": document_ids}
		elif document_id:
			filter_doc["document_id"] = document_id

	@staticmethod
	async def _to_list(cursor: Any, limit: int) -> List[Dict[str, Any]]:
		if hasattr(cursor, "to_list"):
			return await cursor.to_list(length=limit)
		results = []
		async for document in cursor:
			results.append(document)
			if len(results) >= limit:
				break
		return results
