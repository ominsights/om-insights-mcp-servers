"""Concrete search strategies for document_search."""

from typing import Any, Dict, List, Optional

from .observability import current_logger
from .scoring import format_chunk, lexical_score, lexical_terms


class SearchStrategiesMixin:
	async def _vector_search(self, query: str, business_id: str, limit: int,
			document_id: Optional[str] = None, document_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
		"""Layer 1: Atlas Vector Search using $vectorSearch aggregation."""
		try:
			query_embedding = await self._embedding_provider.embed_text(query)
		except Exception as e:
			current_logger().warning("Failed to generate query embedding, skipping vector search", error=str(e),
									 embedding_provider=self._embedding_provider.provider,
									 embedding_model=self._embedding_provider.model)
			return []

		try:
			results = []
			for doc in await self._corpus.vector_search_chunks(
				query_embedding=query_embedding,
				business_id=business_id,
				limit=limit,
				document_id=document_id,
				document_ids=document_ids,
			):
				score = doc.pop("score", 0.0)
				results.append(format_chunk(doc, score, "vector"))
			return results
		except Exception as e:
			current_logger().warning("Vector search failed, falling through to text search", error=str(e))
			return []

	async def _text_search(self, query: str, business_id: str, limit: int,
			seen_ids: Optional[set] = None, document_id: Optional[str] = None,
			document_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
		"""Layer 2: MongoDB $text search with stemming."""
		seen_ids = seen_ids or set()
		if not await self._has_text_index():
			current_logger().debug("Skipping text search because no text index is available", business_id=business_id)
			return []

		try:
			results = []
			for doc in await self._corpus.text_search_chunks(
				query=query,
				business_id=business_id,
				limit=limit + len(seen_ids),
				document_id=document_id,
				document_ids=document_ids,
			):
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

	async def _has_text_index(self) -> bool:
		if self._text_index_available is not None:
			return self._text_index_available
		try:
			self._text_index_available = await self._corpus.has_text_index()
		except Exception as e:
			current_logger().warning("Failed to inspect text indexes", error=str(e))
			self._text_index_available = False
			return False
		return self._text_index_available

	async def _lexical_search(self, query: str, business_id: str, limit: int,
			seen_ids: Optional[set] = None, document_id: Optional[str] = None,
			document_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
		"""Layer 2b: Regex lexical fallback."""
		seen_ids = seen_ids or set()
		phrase, tokens = lexical_terms(query)
		if not phrase:
			return []

		try:
			scored = []
			for doc in await self._corpus.lexical_candidate_chunks(
				business_id=business_id,
				limit=limit,
				phrase=phrase,
				tokens=tokens,
				document_id=document_id,
				document_ids=document_ids,
			):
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

	async def _overview_search(self, business_id: str, limit: int,
			document_id: Optional[str] = None, document_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
		"""Layer 3: Overview fallback, returning first chunks from matching documents."""
		try:
			results = []
			for doc in await self._corpus.overview_chunks(
				business_id=business_id,
				limit=limit,
				document_id=document_id,
				document_ids=document_ids,
			):
				results.append(format_chunk(doc, 1.0, "overview"))
			return results
		except Exception as e:
			current_logger().warning("Overview search failed", error=str(e))
			return []

	async def _coverage_search(self, query: str, business_id: str, missing_document_ids: List[str],
			seen_ids: Optional[set] = None) -> List[Dict[str, Any]]:
		"""Return one best-effort chunk for each missing scoped document."""
		seen_ids = seen_ids or set()
		results: List[Dict[str, Any]] = []
		for document_id in missing_document_ids:
			hits = await self._lexical_search(
				query, business_id, 1, seen_ids=seen_ids, document_id=document_id
			)
			if not hits:
				hits = await self._text_search(
					query, business_id, 1, seen_ids=seen_ids, document_id=document_id
				)
			if not hits:
				hits = await self._overview_search(
					business_id, 1, document_id=document_id
				)
			for hit in hits[:1]:
				chunk_key = hit.get("document_id", "") + str(hit.get("chunk_index", 0))
				if chunk_key in seen_ids:
					continue
				hit["source"] = f"{hit.get('source') or 'unknown'}_coverage"
				seen_ids.add(chunk_key)
				results.append(hit)
		return results
