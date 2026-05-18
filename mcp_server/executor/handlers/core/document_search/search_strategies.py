"""Concrete search strategies for document_search."""

import os
import re
from typing import Any, Dict, List, Optional

from mcp_server.executor.retrieval.embedding_runtime import embed_text, embedding_model

from .observability import current_logger
from .scoring import apply_document_scope, format_chunk, lexical_score, lexical_terms

# Embedding config must match the model used by file processor in prod.
VECTOR_INDEX_NAME = os.getenv("VECTOR_INDEX_NAME", "vector_index")


def embed_query(query: str) -> List[float]:
	"""Generate an embedding for a search query with the configured provider."""
	return embed_text(query)


class SearchStrategiesMixin:
	async def _vector_search(self, collection, query: str, business_id: str, limit: int,
			document_id: Optional[str] = None, document_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
		"""Layer 1: Atlas Vector Search using $vectorSearch aggregation."""
		try:
			query_embedding = embed_query(query)
		except Exception as e:
			current_logger().warning("Failed to generate query embedding, skipping vector search", error=str(e),
									 embedding_model=embedding_model())
			return []

		vector_filter = {"business_id": business_id}
		apply_document_scope(vector_filter, document_id=document_id, document_ids=document_ids)

		pipeline = [{"$vectorSearch": {"index": VECTOR_INDEX_NAME, "path": "embedding", "queryVector": query_embedding,
			"numCandidates": limit * 10, "limit": limit, "filter": vector_filter}}, {
			"$project": {"content": 1, "document_filename": 1, "document_id": 1, "heading": 1, "page_number": 1,
				"chunk_index": 1, "score": {"$meta": "vectorSearchScore"}}}]

		try:
			results = []
			async for doc in collection.aggregate(pipeline):
				score = doc.pop("score", 0.0)
				results.append(format_chunk(doc, score, "vector"))
			return results
		except Exception as e:
			current_logger().warning("Vector search failed, falling through to text search", error=str(e))
			return []

	async def _text_search(self, collection, query: str, business_id: str, limit: int,
			seen_ids: Optional[set] = None, document_id: Optional[str] = None,
			document_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
		"""Layer 2: MongoDB $text search with stemming."""
		seen_ids = seen_ids or set()
		if not await self._has_text_index(collection):
			current_logger().debug("Skipping text search because no text index is available", business_id=business_id)
			return []

		try:
			match_filter = {"business_id": business_id, "$text": {"$search": query}}
			apply_document_scope(match_filter, document_id=document_id, document_ids=document_ids)
			cursor = collection.find(
				match_filter,
				{"score": {"$meta": "textScore"}, "content": 1, "document_filename": 1, "document_id": 1, "heading": 1,
				 "page_number": 1, "chunk_index": 1},
			).sort([("score", {"$meta": "textScore"})]).limit(limit + len(seen_ids))

			results = []
			async for doc in cursor:
				chunk_key = doc.get("document_id", "") + str(doc.get("chunk_index", 0))
				if chunk_key in seen_ids:
					continue
				score = doc.pop("score", 0.0)
				normalized_score = min(score / 10.0, 1.0)
				results.append(format_chunk(doc, normalized_score, "text"))
				if len(results) >= limit:
					break
			return results
		except Exception as e:
			if "text index required" in str(e).lower():
				self._text_index_available = False
				current_logger().info("Text search disabled after detecting missing text index", business_id=business_id)
				return []
			current_logger().warning("Text search failed", error=str(e))
			return []

	async def _has_text_index(self, collection) -> bool:
		if self._text_index_available is not None:
			return self._text_index_available
		try:
			indexes = await collection.index_information()
		except Exception as e:
			current_logger().warning("Failed to inspect text indexes", error=str(e))
			self._text_index_available = False
			return False
		self._text_index_available = any(
			any(key_type == "text" for _, key_type in spec.get("key", []))
			for spec in indexes.values()
		)
		return self._text_index_available

	async def _lexical_search(self, collection, query: str, business_id: str, limit: int,
			seen_ids: Optional[set] = None, document_id: Optional[str] = None,
			document_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
		"""Layer 2b: Regex lexical fallback."""
		seen_ids = seen_ids or set()
		phrase, tokens = lexical_terms(query)
		if not phrase:
			return []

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
		apply_document_scope(match_filter, document_id=document_id, document_ids=document_ids)

		try:
			cursor = collection.find(
				match_filter,
				{"content": 1, "document_filename": 1, "document_id": 1, "heading": 1, "page_number": 1, "chunk_index": 1},
			).limit(max(limit * 20, 40))
			scored = []
			async for doc in cursor:
				chunk_key = doc.get("document_id", "") + str(doc.get("chunk_index", 0))
				if chunk_key in seen_ids:
					continue
				score = lexical_score(doc, phrase, tokens)
				if score <= 0:
					continue
				scored.append((score, doc))
			scored.sort(key=lambda item: (-item[0], item[1].get("chunk_index", 0), item[1].get("document_filename", "")))
			return [format_chunk(doc, score, "lexical") for score, doc in scored[:limit]]
		except Exception as e:
			current_logger().warning("Lexical fallback search failed", error=str(e))
			return []

	async def _overview_search(self, collection, business_id: str, limit: int,
			document_id: Optional[str] = None, document_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
		"""Layer 3: Overview fallback, returning first chunks from matching documents."""
		try:
			match_filter = {"business_id": business_id, "chunk_index": 0}
			apply_document_scope(match_filter, document_id=document_id, document_ids=document_ids)
			pipeline = [{"$match": match_filter}, {"$sort": {"document_filename": 1}},
				{"$limit": limit}, {
					"$project": {"content": 1, "document_filename": 1, "document_id": 1, "heading": 1, "page_number": 1,
						"chunk_index": 1}}]

			results = []
			async for doc in collection.aggregate(pipeline):
				results.append(format_chunk(doc, 1.0, "overview"))
			return results
		except Exception as e:
			current_logger().warning("Overview search failed", error=str(e))
			return []
