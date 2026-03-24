# mcp_server/executor/handlers/core/document_search.py
"""
Document Search Handler — Hybrid Search
========================================

Searches user's uploaded documents using a 3-layer hybrid strategy:

1. Vector search ($vectorSearch) — semantic similarity via embeddings
   Handles: "cases" matching "case file", "disputes" matching "contract breach"
   Requires: Atlas Vector Search index on embedding field

2. Text search ($text) — MongoDB full-text with stemming
   Handles: exact keyword matches with linguistic awareness
   Requires: Text index on content + filename + heading

3. Overview fallback — returns first chunks from all documents
   Handles: broad queries like "show me everything", "what do I have"

Results are merged and deduplicated. Vector results are weighted higher
because they capture semantic meaning, not just keyword overlap.

Prerequisites:
  - Atlas Vector Search index "vector_index" on document_chunks.embedding
  - Text index on content, document_filename, heading
  - OPENAI_API_KEY env var (for query embedding, must match stored embeddings)

Queries business-service.document_chunks (cross-database read).
"""

import os
import re
from typing import Dict, Any, List, Optional

from mcp_server.executor.handlers.base import BaseNativeHandler
from shared_layer.logging import StructuredLogger, log_operation

logger=StructuredLogger.get_logger("mcp-server.handlers.document-search")

# Embedding config — must match the model used by file processor
_EMBEDDING_MODEL="text-embedding-3-small"
_EMBEDDING_DIMS=1536
_VECTOR_INDEX_NAME="vector_index"

# Words that signal the user wants an overview, not a targeted search
_OVERVIEW_SIGNALS={"all", "everything", "list", "summary", "overview", "show", "what", "which", "every", "each", "my",
	"cases", "documents", "files", "matters", "dealing", "handling", "working", }

# Singleton OpenAI client (lazy init)
_openai_client=None


def _get_openai_client():
	"""Lazy-init singleton OpenAI client."""
	global _openai_client
	if _openai_client is None:
		import openai
		api_key=os.environ.get("OPENAI_API_KEY", "")
		if not api_key:
			raise RuntimeError("OPENAI_API_KEY is required for document search embeddings")
		_openai_client=openai.OpenAI(api_key=api_key)
	return _openai_client


def _embed_query(query: str) -> List[float]:
	"""Generate embedding for a search query using OpenAI."""
	client=_get_openai_client()
	response=client.embeddings.create(model=_EMBEDDING_MODEL, input=query)
	return response.data[0].embedding


def _is_overview_query(query: str) -> bool:
	"""Detect if the query is asking for a broad overview rather than a specific search."""
	words=set(re.findall(r'\w+', query.lower()))
	overlap=words & _OVERVIEW_SIGNALS
	# If more than half the words are overview signals, it's an overview query
	# OR if the query is very short and contains overview words
	if len(words) <= 4 and len(overlap) >= 2:
		return True
	if len(overlap) >= 3:
		return True
	return False


def _format_chunk(doc: Dict[str, Any], score: float, source: str) -> Dict[str, Any]:
	"""Format a chunk document into a search result."""
	return {"content": doc.get("content", ""), "filename": doc.get("document_filename", "unknown"),
		"document_id": doc.get("document_id", ""), "heading": doc.get("heading", ""),
		"page_number": doc.get("page_number"), "chunk_index": doc.get("chunk_index", 0), "score": round(score, 4),
		"source": source, }


class DocumentSearchHandler(BaseNativeHandler):
	"""
	Hybrid document search: vector → text → overview fallback.

	Injected with business-service DB (has document_chunks collection).
	"""
	
	@property
	def slug(self) -> str:
		return "document_search"
	
	@log_operation(component="DocumentSearchHandler")
	async def execute(self, context: Dict[str, Any], input_data: Dict[str, Any]) -> Dict[str, Any]:
		"""
		Execute hybrid document search.

		Args:
			context: {"business_id": str, "user_id": str}
			input_data: {"query": str, "limit": int (optional), "document_id": str (optional)}

		Returns:
			{"results": [...], "total": int, "query": str, "search_strategy": str}
		"""
		query=input_data.get("query", "").strip()
		limit=input_data.get("limit", 10)
		business_id=context.get("business_id")
		# Optional: scope search to a single document's chunks
		document_id=input_data.get("document_id")
		
		if not query:
			return {"results": [], "total": 0, "query": query, "search_strategy": "none",
					"message": "Empty query provided"}
		
		if not business_id:
			return {"results": [], "total": 0, "query": query, "search_strategy": "none",
					"message": "No business context available"}
		
		chunks_col=self._db["document_chunks"]
		
		# Decide strategy based on query type
		is_overview=_is_overview_query(query)
		
		results: List[Dict[str, Any]]=[]
		strategy_used="none"
		
		if document_id:
			logger.info("Document-scoped search", document_id=document_id, query=query[:80], business_id=business_id)
		
		# ── Fast path: overview queries go straight to overview ─────────────
		# Queries like "what cases am I dealing with?" or "show me everything"
		# benefit from seeing the first chunk of each document, not random
		# keyword matches scattered across chunks.
		if is_overview:
			overview_results=await self._overview_search(chunks_col, business_id, limit, document_id=document_id)
			if overview_results:
				results.extend(overview_results)
				strategy_used="overview"
				logger.info("Overview search returned results", count=len(overview_results), query=query[:80])
		
		if not is_overview:
			# ── Layer 1: Vector search (semantic) ──────────────────────────
			vector_results=await self._vector_search(chunks_col, query, business_id, limit, document_id=document_id)
			if vector_results:
				results.extend(vector_results)
				strategy_used="vector"
				logger.info("Vector search returned results", count=len(vector_results), query=query[:80])
			
			# ── Layer 2: Text search (keyword) ─────────────────────────────
			if len(results) < limit:
				remaining=limit - len(results)
				seen_ids={r["document_id"] + str(r["chunk_index"]) for r in results}
				text_results=await self._text_search(chunks_col, query, business_id, remaining, seen_ids, document_id=document_id)
				if text_results:
					results.extend(text_results)
					strategy_used="hybrid" if strategy_used=="vector" else "text"
					logger.info("Text search returned results", count=len(text_results), query=query[:80])
			
			# ── Layer 3: Overview fallback (if targeted search found nothing)
			if not results:
				overview_results=await self._overview_search(chunks_col, business_id, limit, document_id=document_id)
				if overview_results:
					results.extend(overview_results)
					strategy_used="overview"
					logger.info("Overview fallback returned results", count=len(overview_results))
		
		# Trim to limit
		results=results[:limit]
		
		logger.info("Document search complete", strategy=strategy_used, total=len(results), query=query[:80],
					business_id=business_id, document_id=document_id)
		
		return {"results": results, "total": len(results), "query": query, "search_strategy": strategy_used,
				**({
					"document_scoped": True, "document_id": document_id} if document_id else {}), }
	
	async def _vector_search(self, collection, query: str, business_id: str, limit: int,
			document_id: Optional[str] = None) -> List[Dict[str, Any]]:
		"""
		Layer 1: Atlas Vector Search using $vectorSearch aggregation.

		Generates an embedding for the query, then runs cosine similarity
		against stored chunk embeddings, filtered by business_id (and optionally document_id).
		"""
		try:
			query_embedding=_embed_query(query)
		except Exception as e:
			logger.warning("Failed to generate query embedding, skipping vector search", error=str(e))
			return []
		
		# Build filter — always scope to business, optionally scope to document
		vector_filter={"business_id": business_id}
		if document_id:
			vector_filter["document_id"]=document_id
		
		pipeline=[{"$vectorSearch": {"index": _VECTOR_INDEX_NAME, "path": "embedding", "queryVector": query_embedding,
			"numCandidates": limit * 10, "limit": limit, "filter": vector_filter, }}, {
			"$project": {"content": 1, "document_filename": 1, "document_id": 1, "heading": 1, "page_number": 1,
				"chunk_index": 1, "score": {"$meta": "vectorSearchScore"}, }}, ]
		
		try:
			results=[]
			async for doc in collection.aggregate(pipeline):
				score=doc.pop("score", 0.0)
				results.append(_format_chunk(doc, score, "vector"))
			return results
		except Exception as e:
			# Vector index might not exist (M0 free tier, local dev)
			logger.warning("Vector search failed, falling through to text search", error=str(e))
			return []
	
	async def _text_search(self, collection, query: str, business_id: str, limit: int,
			seen_ids: Optional[set] = None, document_id: Optional[str] = None) -> List[Dict[str, Any]]:
		"""
		Layer 2: MongoDB $text search with stemming.

		Uses the text index on content, document_filename, heading.
		Deduplicates against already-seen chunks from vector search.
		"""
		seen_ids=seen_ids or set()
		
		try:
			match_filter={"business_id": business_id, "$text": {"$search": query}}
			if document_id:
				match_filter["document_id"]=document_id
			
			cursor=collection.find(match_filter,
				{"score": {"$meta": "textScore"}, "content": 1, "document_filename": 1, "document_id": 1, "heading": 1,
				 "page_number": 1, "chunk_index": 1}, ).sort([("score", {"$meta": "textScore"})]).limit(
				limit + len(seen_ids))
			
			results=[]
			async for doc in cursor:
				chunk_key=doc.get("document_id", "") + str(doc.get("chunk_index", 0))
				if chunk_key in seen_ids:
					continue
				score=doc.pop("score", 0.0)
				# Normalize text score to 0-1 range (text scores can be > 1)
				normalized_score=min(score / 10.0, 1.0)
				results.append(_format_chunk(doc, normalized_score, "text"))
				if len(results) >= limit:
					break
			return results
		except Exception as e:
			logger.warning("Text search failed", error=str(e))
			return []
	
	async def _overview_search(self, collection, business_id: str, limit: int,
			document_id: Optional[str] = None) -> List[Dict[str, Any]]:
		"""
		Layer 3: Overview fallback — returns first chunk from each document.

		Used for broad queries like "what cases am I dealing with?" or
		"show me everything". Groups by document and returns the first
		chunk (chunk_index=0) which typically contains the document title/intro.
		When document_id is specified, returns all low-index chunks from that document.
		"""
		try:
			match_filter={"business_id": business_id, "chunk_index": 0}
			if document_id:
				match_filter["document_id"]=document_id
			
			pipeline=[{"$match": match_filter}, {"$sort": {"document_filename": 1}},
				{"$limit": limit}, {
					"$project": {"content": 1, "document_filename": 1, "document_id": 1, "heading": 1, "page_number": 1,
						"chunk_index": 1, }}, ]
			
			results=[]
			async for doc in collection.aggregate(pipeline):
				results.append(_format_chunk(doc, 1.0, "overview"))
			return results
		except Exception as e:
			logger.warning("Overview search failed", error=str(e))
			return []