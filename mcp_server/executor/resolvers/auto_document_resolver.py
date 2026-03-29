# mcp_server/executor/resolvers/auto_document_resolver.py
"""
Auto Document Resolver
======================

Auto-resolves document_id when not provided by searching document_chunks
for the most relevant match based on the user's query.

Search strategy (ordered by quality):
1. Semantic search — MongoDB Atlas $vectorSearch on embeddings (best accuracy)
2. Text search — MongoDB $text index on content (fallback if semantic fails)
3. Regex search — $regex on content (last resort, no index needed)

Activates ONLY when:
- document_id is NOT in input_data
- query IS present in input_data

SECURITY: Enforces business_id for tenant isolation.
"""

import os
from typing import Dict, Any, List, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.exceptions import ResolverError
from mcp_server.executor.resolvers.base import BaseResolver
from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.auto-document-resolver")

# Embedding config — must match the model used by file processor
_EMBEDDING_MODEL = "text-embedding-3-small"
_EMBEDDING_DIMS = 1536
_VECTOR_INDEX_NAME = "vector_index"

# Minimum scores to accept a match
_SEMANTIC_SCORE_THRESHOLD = 0.65  # cosine similarity (0-1, higher = better)
_TEXT_SCORE_THRESHOLD = 0.5       # MongoDB text search score


class AutoDocumentResolver(BaseResolver):
	"""
	Auto-resolves document_id when not provided.

	Search order: semantic (vector) → text ($text index) → regex (fallback).
	Scoped to business_id for tenant isolation.
	"""

	def __init__(self, db: AsyncIOMotorDatabase, openai_api_key: str = None):
		self._db = db
		self._openai_api_key = openai_api_key or os.environ.get("OPENAI_API_KEY", "")

	@property
	def resolver_type(self) -> str:
		return "auto_document"

	@property
	def input_field(self) -> str:
		return "query"

	@property
	def output_field(self) -> str:
		return "document_id"

	def can_resolve(self, input_data: Dict[str, Any]) -> bool:
		has_query = "query" in input_data and input_data["query"]
		has_document_id = "document_id" in input_data and input_data["document_id"]
		return has_query and not has_document_id

	async def resolve(self, input_data: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
		"""Only resolve if the tool's schema actually has document_id as a field."""
		if not self.can_resolve(input_data):
			return input_data
		# Check if the tool actually needs document_id
		tool_fields = context.get("tool_schema_fields", [])
		if tool_fields and "document_id" not in tool_fields:
			logger.debug("Skipping auto-document resolver — tool does not use document_id",
				tool_slug=context.get("tool_slug"))
			return input_data
		return await super().resolve(input_data, context)

	async def _resolve_impl(self, input_value: Any, context: Dict[str, Any]) -> str:
		query = str(input_value)
		business_id = context.get("business_id")
		system_mode = context.get("system_mode", False)

		if not business_id and not system_mode:
			raise ResolverError(
				message="business_id required for auto document resolution",
				resolver_type=self.resolver_type,
				input_field=self.input_field,
				error_code="MISSING_BUSINESS_ID",
				details={"query": query},
			)

		# 1. Try semantic search (best accuracy)
		result = await self._semantic_search(query, business_id)
		search_method = "semantic"

		# 2. Fall back to text search
		if not result:
			logger.warning("Semantic search failed or no match, falling back to text search",
				business_id=business_id, query=query[:80])
			result = await self._text_search(query, business_id)
			search_method = "text"

		# 3. Last resort: regex
		if not result:
			logger.warning("Text search failed, falling back to regex search",
				business_id=business_id, query=query[:80])
			result = await self._regex_search(query, business_id)
			search_method = "regex"

		if not result:
			raise ResolverError(
				message="Could not find a relevant document. Please select a document manually or upload the relevant file.",
				resolver_type=self.resolver_type,
				input_field=self.input_field,
				error_code="NO_MATCHING_DOCUMENT",
				details={"query": query, "business_id": business_id},
			)

		document_id = result["document_id"]
		score = result.get("score", 0)
		filename = await self._get_document_filename(document_id, business_id)

		logger.info("Auto-resolved document",
			document_id=document_id, filename=filename, business_id=business_id,
			search_method=search_method, score=round(score, 4), query=query[:100])

		context["auto_resolved_document"] = {
			"document_id": document_id,
			"filename": filename,
			"auto_resolved": True,
			"search_method": search_method,
			"score": score,
		}

		return document_id

	# ─── SEMANTIC SEARCH (Vector) ────────────────────────────────────────

	async def _semantic_search(self, query: str, business_id: str) -> Optional[Dict[str, Any]]:
		"""Search using MongoDB Atlas $vectorSearch on embeddings."""
		try:
			# Generate query embedding
			query_embedding = await self._get_embedding(query)
			if not query_embedding:
				return None

			pipeline = [
				{
					"$vectorSearch": {
						"index": _VECTOR_INDEX_NAME,
						"path": "embedding",
						"queryVector": query_embedding,
						"numCandidates": 50,
						"limit": 3,
						"filter": {"business_id": business_id},
					}
				},
				{
					"$project": {
						"document_id": 1,
						"chunk_index": 1,
						"score": {"$meta": "vectorSearchScore"},
					}
				},
			]

			cursor = self._db["document_chunks"].aggregate(pipeline)
			results = await cursor.to_list(length=3)

			if results and results[0].get("score", 0) >= _SEMANTIC_SCORE_THRESHOLD:
				return results[0]

			if results:
				logger.debug("Semantic search results below threshold",
					top_score=results[0].get("score", 0),
					threshold=_SEMANTIC_SCORE_THRESHOLD,
					business_id=business_id)

			return None

		except Exception as e:
			logger.warning("Semantic search failed", error=str(e), business_id=business_id)
			return None

	async def _get_embedding(self, text: str) -> Optional[List[float]]:
		"""Generate embedding for query text using OpenAI API."""
		try:
			import openai
			client = openai.AsyncOpenAI(api_key=self._openai_api_key)
			response = await client.embeddings.create(
				model=_EMBEDDING_MODEL,
				input=text,
			)
			return response.data[0].embedding
		except Exception as e:
			logger.warning("Failed to generate query embedding", error=str(e))
			return None

	# ─── TEXT SEARCH ($text index) ───────────────────────────────────────

	async def _text_search(self, query: str, business_id: str) -> Optional[Dict[str, Any]]:
		"""Search using MongoDB $text index on content field."""
		try:
			pipeline = [
				{"$match": {"$text": {"$search": query}, "business_id": business_id}},
				{"$addFields": {"score": {"$meta": "textScore"}}},
				{"$sort": {"score": -1}},
				{"$limit": 1},
				{"$project": {"document_id": 1, "score": 1, "chunk_index": 1}},
			]
			cursor = self._db["document_chunks"].aggregate(pipeline)
			results = await cursor.to_list(length=1)

			if results and results[0].get("score", 0) > _TEXT_SCORE_THRESHOLD:
				return results[0]
			return None
		except Exception as e:
			logger.debug("Text search failed", error=str(e), business_id=business_id)
			return None

	# ─── REGEX SEARCH (last resort) ─────────────────────────────────────

	async def _regex_search(self, query: str, business_id: str) -> Optional[Dict[str, Any]]:
		"""Fallback regex search on content field."""
		try:
			import re
			# Use individual words for broader matching
			words = [w for w in query.split() if len(w) > 3]
			if not words:
				words = query.split()[:3]
			pattern = "|".join(re.escape(w) for w in words[:5])

			chunk = await self._db["document_chunks"].find_one(
				{"business_id": business_id, "content": {"$regex": pattern, "$options": "i"}},
				{"document_id": 1, "chunk_index": 1},
			)
			if chunk:
				chunk["score"] = 0.3  # low confidence indicator
			return chunk
		except Exception as e:
			logger.warning("Regex search failed", error=str(e), business_id=business_id)
			return None

	# ─── HELPERS ─────────────────────────────────────────────────────────

	async def _get_document_filename(self, document_id: str, business_id: str) -> Optional[str]:
		try:
			doc = await self._db["documents"].find_one(
				{"_id": document_id, "business_id": business_id}, {"filename": 1})
			return doc.get("filename") if doc else None
		except Exception as e:
			logger.warning("Failed to fetch document filename",
				document_id=document_id, error=str(e))
			return None
