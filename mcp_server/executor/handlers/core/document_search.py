# mcp_server/executor/handlers/core/document_search.py
"""
Document Search Handler
=======================

Searches user's uploaded documents via MongoDB.

Phase 1: Keyword/regex search on document_chunks collection.
Phase 2: Atlas Vector Search with embeddings (future).

Queries business-service.document_chunks (cross-database read).
"""

import re
from typing import Dict, Any, List

from mcp_server.executor.handlers.base import BaseNativeHandler
from shared_layer.logging import StructuredLogger, log_operation

logger=StructuredLogger.get_logger("mcp-server.handlers.document-search")


class DocumentSearchHandler(BaseNativeHandler):
	"""
	Document search handler — queries real chunks from MongoDB.
	
	The db injected here is the business-service database,
	NOT the mcp-server database. Chunks live in business-service.document_chunks.
	"""
	
	@property
	def slug(self) -> str:
		return "document_search"
	
	@log_operation(component="DocumentSearchHandler")
	async def execute(self, context: Dict[str, Any], input_data: Dict[str, Any]) -> Dict[str, Any]:
		"""
		Search documents for a business.
		
		Args:
			context: Must contain business_id
			input_data: query (str), top_k (int, default 10), filters (dict, optional)
		
		Returns:
			Search results with chunk content and metadata
		"""
		business_id=context.get("business_id")
		query=input_data.get("query", "")
		top_k=input_data.get("top_k", 10)
		filters=input_data.get("filters", {})
		
		if not business_id:
			return {"results": [], "total": 0, "query": query, "error": "business_id required"}
		
		if not query:
			return {"results": [], "total": 0, "query": query, "error": "query is empty"}
		
		logger.info("Executing document search",
					business_id=business_id, query=query[:100], top_k=top_k)
		
		results=await self._search_chunks(business_id, query, top_k, filters)
		
		logger.info("Document search complete",
					business_id=business_id, results_count=len(results))
		
		return {
			"results": results,
			"total": len(results),
			"query": query,
			"business_id": business_id,
		}

	async def _search_chunks(
		self, business_id: str, query: str, top_k: int, filters: Dict[str, Any]
	) -> List[Dict[str, Any]]:
		"""
		Search document_chunks collection using keyword matching.
		
		Strategy:
		1. Build a regex from query keywords (case-insensitive)
		2. Filter by business_id (tenant isolation)
		3. Sort by relevance (number of keyword matches)
		4. Return top_k results with content + metadata
		"""
		collection=self._db["document_chunks"]
		
		# Build keyword regex — split query into words, match any
		keywords=[w for w in re.split(r'\s+', query.strip()) if len(w) >= 3]
		if not keywords:
			keywords=[query.strip()]
		
		# Escape regex special chars in keywords
		escaped=[re.escape(k) for k in keywords]
		pattern="|".join(escaped)
		
		# MongoDB query: business_id + content matches any keyword
		mongo_filter: Dict[str, Any]={
			"business_id": business_id,
			"content": {"$regex": pattern, "$options": "i"},
		}
		
		# Apply additional filters (e.g., document_type)
		if filters.get("document_id"):
			mongo_filter["document_id"]=filters["document_id"]
		if filters.get("document_type"):
			mongo_filter["document_type"]=filters["document_type"]
		
		# Fetch more than top_k so we can rank
		fetch_limit=top_k * 3
		cursor=collection.find(
			mongo_filter,
			{
				"_id": 1,
				"document_id": 1,
				"content": 1,
				"chunk_index": 1,
				"heading": 1,
				"page_number": 1,
				"document_filename": 1,
				"document_type": 1,
			}
		).limit(fetch_limit)
		
		chunks=await cursor.to_list(length=fetch_limit)
		
		if not chunks:
			logger.debug("No chunks matched", business_id=business_id, pattern=pattern[:100])
			return []
		
		# Rank by keyword hit count
		scored=[]
		for chunk in chunks:
			content=chunk.get("content", "")
			hits=sum(
				1 for kw in keywords
				if re.search(re.escape(kw), content, re.IGNORECASE)
			)
			scored.append((hits, chunk))
		
		# Sort descending by hits, take top_k
		scored.sort(key=lambda x: x[0], reverse=True)
		top=scored[:top_k]
		
		results=[]
		for hits, chunk in top:
			results.append({
				"document_id": chunk.get("document_id", ""),
				"chunk_id": str(chunk.get("_id", "")),
				"chunk_text": chunk.get("content", ""),
				"chunk_index": chunk.get("chunk_index", 0),
				"heading": chunk.get("heading", ""),
				"page_number": chunk.get("page_number"),
				"filename": chunk.get("document_filename", ""),
				"document_type": chunk.get("document_type", ""),
				"score": round(hits / max(len(keywords), 1), 2),
			})
		
		return results
