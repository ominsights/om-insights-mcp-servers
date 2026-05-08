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
  - Query embedding provider/model must match stored chunk embeddings

Queries business-service.document_chunks (cross-database read).
"""

import os
import re
from typing import Dict, Any, List, Optional, Tuple

from mcp_server.executor.embeddings import embed_text, embedding_model
from mcp_server.executor.handlers.base import BaseNativeHandler
from shared_layer.logging import StructuredLogger, log_operation

logger=StructuredLogger.get_logger("mcp-server.handlers.document-search")

# Embedding config — must match the model used by file processor in prod.
_VECTOR_INDEX_NAME=os.getenv("VECTOR_INDEX_NAME", "vector_index")


def _query_log_meta(query: str) -> dict:
	"""Return safe observability fields for a user query — never the raw text."""
	import hashlib
	return {
		"query_hash": hashlib.sha256(query.encode("utf-8")).hexdigest()[:16],
		"query_length": len(query),
		"query_token_est": max(1, len(query) // 4),
	}

# Words that signal the user wants an overview, not a targeted search
# IMPORTANT: Only include words that STRONGLY indicate cross-document intent.
# Do NOT include generic words like "what", "my", "which" — they appear in
# targeted queries constantly ("what does my contract say about X?").
_OVERVIEW_SIGNALS={"all", "everything", "list", "overview", "every", "each",
	"documents", "docs", "files", "matters", }
_SCOPED_OVERVIEW_ACTIONS={"summarize", "summary", "overview", "explain", "describe"}
_SCOPED_OVERVIEW_REFERENTS={"all", "each", "every", "other", "them", "these", "those", "documents", "docs", "files"}
_LEXICAL_STOP_WORDS={"about", "after", "again", "against", "among", "around", "because", "before", "being",
	"between", "could", "every", "first", "found", "have", "into", "later", "need", "please", "regarding",
	"said", "should", "show", "tell", "than", "that", "their", "them", "then", "there", "these", "they",
	"this", "those", "what", "when", "where", "which", "while", "with", "would", "your", }

def _embed_query(query: str) -> List[float]:
	"""Generate an embedding for a search query with the configured provider."""
	return embed_text(query)


def _is_overview_query(query: str) -> bool:
	"""Detect if the query is asking for a broad overview rather than a specific search.
	
	Conservative: only triggers on clearly cross-document queries.
	When in doubt, prefer vector search over overview — vector search
	returns relevant results while overview returns first chunks which
	may not answer the question at all.
	"""
	words=set(re.findall(r'\w+', query.lower()))
	overlap=words & _OVERVIEW_SIGNALS
	# Short query with strong overview signals: "list all documents", "show everything"
	if len(words) <= 5 and len(overlap) >= 2:
		return True
	# Longer query needs very strong signal
	if len(overlap) >= 3:
		return True
	return False


def _is_scoped_multi_document_overview(query: str, document_ids: Optional[List[str]]) -> bool:
	"""Detect broad summary intent when the caller already provided a trusted document list."""
	if not document_ids or len(document_ids) <= 1:
		return False
	words=set(re.findall(r'\w+', query.lower()))
	has_document_reference=bool(words & _SCOPED_OVERVIEW_REFERENTS) or any(
		word.startswith("doc") for word in words
	)
	has_overview_action=bool(words & _SCOPED_OVERVIEW_ACTIONS)
	has_plural_reference=bool(words & _SCOPED_OVERVIEW_REFERENTS)
	return has_document_reference and (has_overview_action or has_plural_reference)


def _format_chunk(doc: Dict[str, Any], score: float, source: str) -> Dict[str, Any]:
	"""Format a chunk document into a search result."""
	return {"content": doc.get("content", ""), "filename": doc.get("document_filename", "unknown"),
		"document_id": doc.get("document_id", ""), "heading": doc.get("heading", ""),
		"page_number": doc.get("page_number"), "chunk_index": doc.get("chunk_index", 0), "score": round(score, 4),
		"source": source, }


def _lexical_terms(query: str) -> Tuple[str, List[str]]:
	"""Return a normalized phrase + significant tokens for regex fallback."""
	phrase=query.strip().lower()
	tokens=[]
	seen=set()
	for token in re.findall(r"[a-z0-9]+", phrase):
		if len(token) < 3 or token in _LEXICAL_STOP_WORDS or token in seen:
			continue
		seen.add(token)
		tokens.append(token)
	return phrase, tokens[:10]


def _lexical_score(doc: Dict[str, Any], phrase: str, tokens: List[str]) -> float:
	"""Score lexical matches conservatively so semantic hits still outrank them."""
	search_blob=" \n".join(str(doc.get(field, "") or "") for field in ("content", "document_filename", "heading")).lower()
	if not search_blob:
		return 0.0
	exact_phrase=bool(phrase and len(phrase) >= 4 and phrase in search_blob)
	token_overlap=sum(1 for token in tokens if token in search_blob)
	if not exact_phrase and token_overlap == 0:
		return 0.0
	base=0.72 if exact_phrase else 0.28
	score=base + min(token_overlap * 0.08, 0.32)
	# Prefer earlier chunks slightly when lexical scores tie.
	chunk_bonus=max(0.0, 0.04 - (doc.get("chunk_index", 0) * 0.002))
	return min(score + chunk_bonus, 0.96)


def _optional_text(value: Any) -> Optional[str]:
	if value is None:
		return None
	text=str(value).strip()
	return text or None


def _optional_text_list(value: Any) -> List[str]:
	if value is None:
		return []
	if isinstance(value, str):
		values=[value]
	else:
		try:
			values=list(value)
		except TypeError:
			values=[value]
	normalized=[]
	seen=set()
	for item in values:
		text=_optional_text(item)
		if text and text not in seen:
			seen.add(text)
			normalized.append(text)
	return normalized


def _apply_document_scope(match_filter: Dict[str, Any], *, document_id: Optional[str] = None,
						  document_ids: Optional[List[str]] = None) -> None:
	if document_ids:
		match_filter["document_id"]=document_ids[0] if len(document_ids) == 1 else {"$in": document_ids}
	elif document_id:
		match_filter["document_id"]=document_id


class DocumentSearchHandler(BaseNativeHandler):
	"""
	Hybrid document search: vector → text → overview fallback.

	Injected with business-service DB (has document_chunks collection).
	"""

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self._text_index_available: Optional[bool]=None
	
	@property
	def slug(self) -> str:
		return "document_search"
	
	@log_operation(component="DocumentSearchHandler")
	async def execute(self, context: Dict[str, Any], input_data: Dict[str, Any]) -> Dict[str, Any]:
		"""
		Execute hybrid document search.

		Args:
			context: {"business_id": str, "user_id": str}
			input_data: {
				"query": str,
				"limit": int (optional),
				"document_id": str (optional),
				"document_ids": list[str] (optional),
				"project_id": str (optional),
			}

		Returns:
			{"results": [...], "total": int, "query_hash": str, "query_length": int, "search_strategy": str}
		"""
		query=input_data.get("query", "").strip()
		limit=input_data.get("limit", 10)
		business_id=context.get("business_id")
		document_id=_optional_text(input_data.get("document_id"))
		document_ids_supplied="document_ids" in input_data
		explicit_document_ids=_optional_text_list(input_data.get("document_ids"))
		project_id=_optional_text(input_data.get("project_id"))
		
		if not query:
			return {"results": [], "total": 0, **_query_log_meta(query), "search_strategy": "none",
					"message": "Empty query provided"}
		
		if not business_id:
			return {"results": [], "total": 0, **_query_log_meta(query), "search_strategy": "none",
					"message": "No business context available"}
		
		chunks_col=self._db["document_chunks"]
		if document_id:
			document_id=await self._resolve_document_scope_id(
				business_id=business_id,
				document_id=document_id,
			)
		if document_ids_supplied and not explicit_document_ids:
			logger.info("Document-list-scoped search has no documents", business_id=business_id, **_query_log_meta(query))
			return {"results": [], "total": 0, **_query_log_meta(query), "search_strategy": "none",
					"document_list_scoped": True, "document_count": 0}
		if explicit_document_ids:
			explicit_document_ids=await self._resolve_document_scope_ids(
				business_id=business_id,
				document_ids=explicit_document_ids,
			)
			if document_id:
				explicit_document_ids=[doc_id for doc_id in explicit_document_ids if doc_id == document_id]
				if not explicit_document_ids:
					logger.info("Document and document-list scope intersection is empty", business_id=business_id,
								document_id=document_id, **_query_log_meta(query))
					return {"results": [], "total": 0, **_query_log_meta(query), "search_strategy": "none",
							"document_scoped": True, "document_id": document_id,
							"document_list_scoped": True, "document_count": 0}
		project_document_ids: Optional[List[str]]=None
		scoped_document_ids: Optional[List[str]]=explicit_document_ids or None
		if project_id:
			project_document_ids=await self._resolve_project_document_ids(
				business_id=business_id,
				project_id=project_id,
				document_id=document_id,
			)
			if explicit_document_ids:
				allowed=set(explicit_document_ids)
				project_document_ids=[doc_id for doc_id in project_document_ids if doc_id in allowed]
			if not project_document_ids:
				logger.info("Project-scoped search has no matching documents", business_id=business_id,
							project_id=project_id, document_id=document_id, **_query_log_meta(query))
				return {"results": [], "total": 0, **_query_log_meta(query), "search_strategy": "none",
						"project_scoped": True, "project_id": project_id, "project_document_count": 0,
						**({"document_id": document_id, "document_scoped": True} if document_id else {}),
						**({"document_list_scoped": True, "document_count": len(explicit_document_ids)} if explicit_document_ids else {})}
			scoped_document_ids=project_document_ids
		
		# Decide strategy based on query type
		is_overview=_is_overview_query(query) or _is_scoped_multi_document_overview(query, scoped_document_ids)
		
		results: List[Dict[str, Any]]=[]
		strategy_used="none"
		search_metrics={
			"vector_hit_count": 0,
			"text_hit_count": 0,
			"lexical_hit_count": 0,
			"overview_hit_count": 0,
			"vector_top_score": None,
			"text_top_score": None,
			"lexical_top_score": None,
			"overview_requested": is_overview,
		}
		
		if document_id:
			logger.info("Document-scoped search", document_id=document_id, **_query_log_meta(query), business_id=business_id)
		if explicit_document_ids:
			logger.info("Document-list-scoped search", document_count=len(explicit_document_ids),
						**_query_log_meta(query), business_id=business_id)
		if project_id:
			logger.info("Project-scoped search", project_id=project_id, project_document_count=len(project_document_ids or []),
						**_query_log_meta(query), business_id=business_id)
		
		# ── Fast path: overview queries go straight to overview ─────────────
		# Queries like "what cases am I dealing with?" or "show me everything"
		# benefit from seeing the first chunk of each document, not random
		# keyword matches scattered across chunks.
		if is_overview:
			overview_results=await self._overview_search(
				chunks_col, business_id, limit, document_id=document_id, document_ids=scoped_document_ids
			)
			search_metrics["overview_hit_count"]=len(overview_results)
			if overview_results:
				results.extend(overview_results)
				strategy_used="overview"
				logger.info("Overview search returned results", count=len(overview_results), **_query_log_meta(query))
		
		if not is_overview:
			# ── Layer 1: Vector search (semantic) ──────────────────────────
			vector_results=await self._vector_search(
				chunks_col, query, business_id, limit, document_id=document_id, document_ids=scoped_document_ids
			)
			search_metrics["vector_hit_count"]=len(vector_results)
			search_metrics["vector_top_score"]=vector_results[0]["score"] if vector_results else None
			if vector_results:
				results.extend(vector_results)
				strategy_used="vector"
				logger.info("Vector search returned results", count=len(vector_results), **_query_log_meta(query))
			else:
				logger.debug("Vector search returned no results", **_query_log_meta(query), business_id=business_id,
							 document_id=document_id)
			
			# ── Layer 2: Text search (keyword) ─────────────────────────────
			if len(results) < limit:
				remaining=limit - len(results)
				seen_ids={r["document_id"] + str(r["chunk_index"]) for r in results}
				text_results=await self._text_search(
					chunks_col, query, business_id, remaining, seen_ids,
					document_id=document_id, document_ids=scoped_document_ids
				)
				search_metrics["text_hit_count"]=len(text_results)
				search_metrics["text_top_score"]=text_results[0]["score"] if text_results else None
				if text_results:
					results.extend(text_results)
					strategy_used="hybrid" if strategy_used=="vector" else "text"
					logger.info("Text search returned results", count=len(text_results), **_query_log_meta(query))
				else:
					logger.debug("Text search returned no results", **_query_log_meta(query), business_id=business_id,
								 document_id=document_id)
			
			# ── Layer 2b: Regex lexical fallback ──────────────────────────
			# Covers exact chunk phrases and strong keyword matches when the
			# Atlas text index is missing or semantic embeddings are misaligned.
			if len(results) < limit:
				remaining=limit - len(results)
				seen_ids={r["document_id"] + str(r["chunk_index"]) for r in results}
				lexical_results=await self._lexical_search(
					chunks_col, query, business_id, remaining, seen_ids,
					document_id=document_id, document_ids=scoped_document_ids
				)
				search_metrics["lexical_hit_count"]=len(lexical_results)
				search_metrics["lexical_top_score"]=lexical_results[0]["score"] if lexical_results else None
				if lexical_results:
					results.extend(lexical_results)
					strategy_used="hybrid" if strategy_used in {"vector", "text"} else "lexical"
					logger.info("Lexical fallback returned results", count=len(lexical_results), **_query_log_meta(query))
				else:
					logger.debug("Lexical fallback returned no results", **_query_log_meta(query), business_id=business_id,
								 document_id=document_id)
			
			# ── Layer 3: Overview fallback (if targeted search found nothing)
			if not results:
				overview_results=await self._overview_search(
					chunks_col, business_id, limit, document_id=document_id, document_ids=scoped_document_ids
				)
				search_metrics["overview_hit_count"]=len(overview_results)
				if overview_results:
					results.extend(overview_results)
					strategy_used="overview"
					logger.info("Overview fallback returned results", count=len(overview_results))
		
		# Trim to limit
		results=results[:limit]
		
		logger.info("Document search complete", strategy=strategy_used, total=len(results), **_query_log_meta(query),
					business_id=business_id, document_id=document_id, project_id=project_id,
					document_scoped=bool(document_id), project_scoped=bool(project_id),
					project_document_count=len(project_document_ids or []),
					document_list_scoped=bool(explicit_document_ids),
					document_count=len(explicit_document_ids),
					**search_metrics)
		
		scope_metadata={}
		if document_id:
			scope_metadata.update({"document_scoped": True, "document_id": document_id})
		if explicit_document_ids:
			scope_metadata.update({"document_list_scoped": True, "document_count": len(explicit_document_ids),
								   "document_ids": explicit_document_ids})
		if project_id:
			scope_metadata.update({"project_scoped": True, "project_id": project_id,
								   "project_document_count": len(project_document_ids or [])})
		return {"results": results, "total": len(results), **_query_log_meta(query), "search_strategy": strategy_used,
				**scope_metadata, }

	async def _resolve_document_scope_id(self, *, business_id: str, document_id: str) -> str:
		"""Accept either internal document IDs or filenames for document-scoped search."""
		try:
			document=await self._db["documents"].find_one(
				{"_id": document_id, "business_id": business_id},
				{"_id": 1},
			)
			if document:
				return str(document.get("_id") or document_id)

			document=await self._db["documents"].find_one(
				{"filename": document_id, "business_id": business_id},
				{"_id": 1},
			)
			if document:
				resolved_id=str(document.get("_id") or document_id)
				logger.info("Resolved document search scope by filename",
							business_id=business_id, document_id=resolved_id)
				return resolved_id
		except Exception as error:
			logger.warning("Document scope resolution failed; using provided value",
						   business_id=business_id, error=str(error))
		return document_id

	async def _resolve_document_scope_ids(self, *, business_id: str, document_ids: List[str]) -> List[str]:
		resolved=[]
		seen=set()
		for value in document_ids:
			document_id=await self._resolve_document_scope_id(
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
		query={"business_id": business_id, "project_id": project_id}
		if document_id:
			query["document_id"]=document_id
		try:
			cursor=self._db["documents"].find(query, {"document_id": 1, "_id": 1})
			document_ids=[]
			seen=set()
			async for doc in cursor:
				doc_id=_optional_text(doc.get("document_id") or doc.get("_id"))
				if doc_id and doc_id not in seen:
					seen.add(doc_id)
					document_ids.append(doc_id)
			return document_ids
		except Exception as e:
			logger.warning("Project document scope lookup failed", business_id=business_id, project_id=project_id,
						   document_id=document_id, error=str(e))
			return []
	
	async def _vector_search(self, collection, query: str, business_id: str, limit: int,
			document_id: Optional[str] = None, document_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
		"""
		Layer 1: Atlas Vector Search using $vectorSearch aggregation.

		Generates an embedding for the query, then runs cosine similarity
		against stored chunk embeddings, filtered by business_id (and optionally document_id).
		"""
		try:
			query_embedding=_embed_query(query)
		except Exception as e:
			logger.warning("Failed to generate query embedding, skipping vector search", error=str(e),
						   embedding_model=embedding_model())
			return []
		
		# Build filter — always scope to business, optionally scope to document
		vector_filter={"business_id": business_id}
		_apply_document_scope(vector_filter, document_id=document_id, document_ids=document_ids)
		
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
			seen_ids: Optional[set] = None, document_id: Optional[str] = None,
			document_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
		"""
		Layer 2: MongoDB $text search with stemming.

		Uses the text index on content, document_filename, heading.
		Deduplicates against already-seen chunks from vector search.
		"""
		seen_ids=seen_ids or set()
		if not await self._has_text_index(collection):
			logger.debug("Skipping text search because no text index is available", business_id=business_id)
			return []
		
		try:
			match_filter={"business_id": business_id, "$text": {"$search": query}}
			_apply_document_scope(match_filter, document_id=document_id, document_ids=document_ids)
			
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
			if "text index required" in str(e).lower():
				self._text_index_available=False
				logger.info("Text search disabled after detecting missing text index", business_id=business_id)
				return []
			logger.warning("Text search failed", error=str(e))
			return []

	async def _has_text_index(self, collection) -> bool:
		if self._text_index_available is not None:
			return self._text_index_available
		try:
			indexes=await collection.index_information()
		except Exception as e:
			logger.warning("Failed to inspect text indexes", error=str(e))
			self._text_index_available=False
			return False
		self._text_index_available=any(
			any(key_type == "text" for _, key_type in spec.get("key", []))
			for spec in indexes.values()
		)
		return self._text_index_available

	async def _lexical_search(self, collection, query: str, business_id: str, limit: int,
			seen_ids: Optional[set] = None, document_id: Optional[str] = None,
			document_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
		"""
		Layer 2b: Regex lexical fallback.

		Used when vector search returns nothing useful and Atlas text search
		is unavailable or empty. This is intentionally conservative and ranks
		exact phrase matches above partial token overlap.
		"""
		seen_ids=seen_ids or set()
		phrase, tokens=_lexical_terms(query)
		if not phrase:
			return []
		
		or_clauses=[]
		if len(phrase) >= 4:
			escaped_phrase=re.escape(phrase)
			for field in ("content", "document_filename", "heading"):
				or_clauses.append({field: {"$regex": escaped_phrase, "$options": "i"}})
		
		if tokens:
			token_pattern="|".join(re.escape(token) for token in tokens)
			for field in ("content", "document_filename", "heading"):
				or_clauses.append({field: {"$regex": token_pattern, "$options": "i"}})
		
		if not or_clauses:
			return []
		
		match_filter={"business_id": business_id, "$or": or_clauses}
		_apply_document_scope(match_filter, document_id=document_id, document_ids=document_ids)
		
		try:
			cursor=collection.find(
				match_filter,
				{"content": 1, "document_filename": 1, "document_id": 1, "heading": 1, "page_number": 1, "chunk_index": 1},
			).limit(max(limit * 20, 40))
			scored=[]
			async for doc in cursor:
				chunk_key=doc.get("document_id", "") + str(doc.get("chunk_index", 0))
				if chunk_key in seen_ids:
					continue
				score=_lexical_score(doc, phrase, tokens)
				if score <= 0:
					continue
				scored.append((score, doc))
			scored.sort(key=lambda item: (-item[0], item[1].get("chunk_index", 0), item[1].get("document_filename", "")))
			return [_format_chunk(doc, score, "lexical") for score, doc in scored[:limit]]
		except Exception as e:
			logger.warning("Lexical fallback search failed", error=str(e))
			return []
	
	async def _overview_search(self, collection, business_id: str, limit: int,
			document_id: Optional[str] = None, document_ids: Optional[List[str]] = None) -> List[Dict[str, Any]]:
		"""
		Layer 3: Overview fallback — returns first chunk from each document.

		Used for broad queries like "what cases am I dealing with?" or
		"show me everything". Groups by document and returns the first
		chunk (chunk_index=0) which typically contains the document title/intro.
		When document_id is specified, returns all low-index chunks from that document.
		"""
		try:
			match_filter={"business_id": business_id, "chunk_index": 0}
			_apply_document_scope(match_filter, document_id=document_id, document_ids=document_ids)
			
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
