# mcp_server/executor/resolvers/auto_document_resolver.py
"""
Auto Document Resolver
======================

Auto-resolves document_id when not provided by searching document_chunks
for the most relevant match based on the user's query.

QUERY INTENT CLASSIFICATION (added March 2026):
Before searching, the resolver classifies the query into one of three intents:
  - TARGETED: Query is about a specific document/case/contract → resolve to best match
  - BROAD: Query is about all documents or the full portfolio → skip resolution entirely
  - AMBIGUOUS: Could go either way → resolve but require high confidence

This prevents the resolver from forcing a single-document scope on queries that
are inherently cross-document ("what cases do I have?", "compare my contracts").

The classification uses a lightweight signal-based approach (no LLM call) inspired
by how retrieval systems distinguish between navigational and informational queries.

Search strategy for TARGETED queries (ordered by quality):
1. Semantic search — MongoDB Atlas $vectorSearch on embeddings (best accuracy)
2. Text search — MongoDB $text index on content (fallback if semantic fails)
3. Regex search — $regex on content (last resort, no index needed)

Activates ONLY when:
- document_id is NOT in input_data
- query IS present in input_data
- Query intent is NOT classified as BROAD

SECURITY: Enforces business_id for tenant isolation.
"""

import hashlib
import re
from enum import Enum
from typing import Dict, Any, List, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.adapters.business_service.document_corpus import BusinessServiceDocumentCorpus
from mcp_server.adapters.business_service.protocols import DocumentCorpusProtocol
from mcp_server.exceptions import ResolverError
from mcp_server.executor.embeddings import embed_text
from mcp_server.executor.resolvers.input_resolver_base import InputResolverBase
from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.auto-document-resolver")

_VECTOR_INDEX_NAME = "vector_index"

# Minimum scores to accept a match
_SEMANTIC_SCORE_THRESHOLD = 0.65  # cosine similarity (0-1, higher = better)
_TEXT_SCORE_THRESHOLD = 0.5       # MongoDB text search score

# Higher threshold for ambiguous queries — only resolve if we're confident
_AMBIGUOUS_SEMANTIC_THRESHOLD = 0.78


def _query_log_meta(query: str) -> dict:
	"""Return safe observability fields for a user query — never the raw text."""
	query_text = str(query or "")
	return {
		"query_hash": hashlib.sha256(query_text.encode("utf-8")).hexdigest()[:16],
		"query_length": len(query_text),
		"query_token_est": max(1, len(query_text) // 4),
	}


def _text_log_meta(prefix: str, value: Optional[str]) -> dict:
	"""Return non-raw metadata for potentially user-controlled text."""
	text = str(value or "")
	return {
		f"{prefix}_hash": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
		f"{prefix}_length": len(text),
	}


# ═══════════════════════════════════════════════════════════════════════════════
# QUERY INTENT CLASSIFICATION
# ═══════════════════════════════════════════════════════════════════════════════

class QueryIntent(Enum):
	"""
	Query intent for document resolution.

	TARGETED: User wants info from a specific document.
	  "Explain the Raj and Mehta case" → find that case file
	  "What's the termination clause?" → find the contract

	BROAD: User wants a cross-document view. Resolving to one doc is WRONG.
	  "What documents do I have?" → show all documents
	  "List all my cases" → overview of everything
	  "Compare my contracts" → needs multiple documents

	AMBIGUOUS: Could be either. Resolve only with high confidence.
	  "What are the risks?" → could be about a specific case or general
	  "Help me understand" → depends on context
	"""
	TARGETED = "targeted"
	BROAD = "broad"
	AMBIGUOUS = "ambiguous"


# Signals that indicate a BROAD (cross-document) query
_BROAD_SIGNALS = {
	"all", "everything", "every", "each", "list", "show", "overview",
	"summary", "summarize", "compare", "comparison", "across",
	"portfolio", "inventory", "catalog", "collection",
	# Generic document-type plurals (vertical-agnostic)
	"cases", "documents", "files", "matters", "records", "reports",
	"filings", "statements", "invoices", "contracts", "agreements",
}

# Patterns that strongly indicate BROAD intent (vertical-agnostic)
_BROAD_PATTERNS = [
	r"\bwhat\s+(documents?|files?|cases?|contracts?|records?|reports?)\s+(do\s+i|have\s+i)\b",
	r"\blist\s+(all|my|the)\b",
	r"\bshow\s+(me\s+)?(all|everything|my)\b",
	r"\bhow\s+many\s+(documents?|files?|cases?|records?|reports?)\b",
	r"\ball\s+(my|the|of)\s+(documents?|files?|cases?|records?|reports?)\b",
	r"\bcompare\b.*\b(documents?|contracts?|cases?|reports?|filings?)\b",
	r"\bacross\s+(all|my|the)\b",
	r"\b(uploaded|my)\s+documents\b",  # "uploaded documents", "my documents" = cross-document
]

# Signals that indicate a TARGETED (single-document) query
_TARGETED_SIGNALS = {
	"this", "that", "specific", "particular",
}

# Named entity patterns that suggest a specific document
_TARGETED_PATTERNS = [
	r"\b(case|contract|agreement|document|file|report|statement|invoice)\s+(file\s+)?\d+\b",  # "case file 3", "invoice 42"
	r"\bthe\s+[\w\s]{1,40}\s+(case|contract|agreement|dispute|lease|report|filing|document|file)\b",  # "the Raj and Mehta case", "the annual report"
	r"\bthis\s+(case|contract|agreement|document|file|report)\b",  # "this case", "this contract"
]


def classify_query_intent(query: str) -> QueryIntent:
	"""
	Classify query intent for document resolution.

	Uses a lightweight signal-based approach — no LLM call needed.
	The classification determines whether the auto-document resolver should:
	- TARGETED: Search for the best matching document (normal behavior)
	- BROAD: Skip resolution entirely (let the tool handle cross-document search)
	- AMBIGUOUS: Search but require higher confidence threshold

	Returns:
		QueryIntent enum value
	"""
	query_lower = query.lower().strip()
	words = set(re.findall(r'\w+', query_lower))

	# ── MULTI-DOCUMENT DETECTION ─────────────────────────────────────────
	# If the query references multiple distinct documents, it's inherently
	# cross-document. Resolving to a single doc would lose the others.
	# Detect via "cross-reference", "and the [other doc]", multiple doc-type
	# nouns separated by connectors.
	if _is_multi_document_query(query_lower):
		return QueryIntent.BROAD

	# Check for BROAD patterns first (regex-based, more precise)
	for pattern in _BROAD_PATTERNS:
		if re.search(pattern, query_lower):
			return QueryIntent.BROAD

	# Check for TARGETED patterns (named entities, specific references)
	for pattern in _TARGETED_PATTERNS:
		if re.search(pattern, query, re.IGNORECASE):
			return QueryIntent.TARGETED

	# Filename detection: if the query contains what looks like a filename
	# (e.g., "report.pdf", "Yaswanth Muppalla.docx"), it's clearly targeted
	if re.search(r'\b\w+\.(pdf|docx?|xlsx?|csv|txt|pptx?|rtf)\b', query_lower):
		return QueryIntent.TARGETED

	# Signal-based classification
	broad_count = len(words & _BROAD_SIGNALS)
	targeted_count = len(words & _TARGETED_SIGNALS)

	# Short queries with broad signals are almost always broad
	if len(words) <= 5 and broad_count >= 2:
		return QueryIntent.BROAD

	# Strong broad signal
	if broad_count >= 3:
		return QueryIntent.BROAD

	# Targeted signal present — if broad signals are weak (1 word like "summary"
	# which is ambiguous on its own), favor TARGETED
	if targeted_count >= 1 and broad_count <= 1:
		return QueryIntent.TARGETED

	# Default: ambiguous — resolve with higher confidence threshold
	return QueryIntent.AMBIGUOUS


def _is_multi_document_query(query_lower: str) -> bool:
	"""
	Detect if a query references multiple distinct documents.

	Looks for patterns like:
	- "cross-reference X with Y"
	- "the agreement ... and the board minutes"
	- "compare the contract with the report"
	- Multiple document-type nouns connected by "and", "with", "against"

	This is the key insight: a query that names 2+ specific documents
	should NOT be resolved to a single document. It needs cross-document
	search or multi-document analysis.
	"""
	# Document-type nouns (vertical-agnostic), with optional plural
	doc_types = (
		r"(?:agreements?|contracts?|leases?|documents?|files?|reports?|statements?|"
		r"minutes|memos?|emails?|letters?|notices?|invoices?|filings?|briefs?|"
		r"packets?|records?|certificates?|deeds?|orders?|petitions?|affidavits?)"
	)

	# Pattern: "cross-reference" anywhere in query
	if re.search(r"\bcross[\s-]?referenc", query_lower):
		return True

	# Pattern: "[doc_type] ... (and|with|against|versus) ... [doc_type]"
	# e.g., "the agreement ... and the board minutes"
	# Use a bounded gap (up to 80 chars) to avoid false positives on very long queries
	multi_doc_pattern = (
		rf"\bthe\s+[\w\s]{{1,40}}{doc_types}\b"
		rf"[\w\s,]{{1,80}}"
		rf"\b(?:and|with|against|versus)\s+(?:the|a)\s+[\w\s]{{1,40}}{doc_types}\b"
	)
	if re.search(multi_doc_pattern, query_lower):
		return True

	# Count distinct document-type mentions — if 3+, likely multi-document
	doc_mentions = re.findall(rf"\b{doc_types}\b", query_lower)
	# Deduplicate (e.g., "contract" mentioned twice is still one doc type)
	unique_doc_types = set(doc_mentions)
	if len(unique_doc_types) >= 3:
		return True

	return False


class AutoDocumentResolver(InputResolverBase):
	"""
	Auto-resolves document_id when not provided.

	Classifies query intent before searching:
	- BROAD queries skip resolution entirely (saves ~1s, avoids wrong scoping)
	- TARGETED queries search normally
	- AMBIGUOUS queries search with a higher confidence threshold

	Search order: semantic (vector) → text ($text index) → regex (fallback).
	Scoped to business_id for tenant isolation.
	"""

	def __init__(self, db: Optional[AsyncIOMotorDatabase] = None, corpus: Optional[DocumentCorpusProtocol] = None):
		if corpus is None and db is None:
			raise ValueError("AutoDocumentResolver requires db or corpus")
		self._corpus = corpus or BusinessServiceDocumentCorpus(db)  # type: ignore[arg-type]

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
		has_evidence_chunks = bool(input_data.get("evidence_chunks"))
		return has_query and not has_document_id and not has_evidence_chunks

	async def resolve(self, input_data: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
		"""Only resolve if the tool's schema actually has document_id as a field."""
		if context.get("tool_slug") == "document_search":
			logger.info(
				"Skipping auto-document resolver for document_search",
				business_id=context.get("business_id"),
			)
			return input_data
		if not self.can_resolve(input_data):
			if input_data.get("evidence_chunks") and not input_data.get("document_id"):
				logger.info(
					"Skipping auto-document resolver — evidence_chunks already supplied",
					tool_slug=context.get("tool_slug"),
					business_id=context.get("business_id"),
				)
			return input_data
		# Check if the tool actually needs document_id
		tool_fields = context.get("tool_schema_fields", [])
		if tool_fields and "document_id" not in tool_fields:
			logger.debug("Skipping auto-document resolver — tool does not use document_id",
				tool_slug=context.get("tool_slug"))
			return input_data

		# ── QUERY INTENT CLASSIFICATION ──────────────────────────────────
		# Classify BEFORE doing any expensive work (embedding, search).
		# BROAD queries skip resolution entirely — the downstream tool
		# (e.g., document_search) will handle cross-document retrieval.
		query = input_data.get("query", "")
		intent = classify_query_intent(query)

		if intent == QueryIntent.BROAD:
			logger.info("Query classified as BROAD — skipping auto-document resolution",
				**_query_log_meta(query), intent=intent.value,
				business_id=context.get("business_id"))
			# Store intent in context so downstream tools can adapt
			context["query_intent"] = intent.value
			return input_data

		# Store intent for downstream use (threshold adjustment for AMBIGUOUS)
		context["query_intent"] = intent.value

		# For AMBIGUOUS queries, wrap the resolution in a try/catch so that
		# low-confidence results gracefully skip instead of erroring
		try:
			result = await super().resolve(input_data, context)
			# If _resolve_impl returned None (ambiguous skip), return input unchanged
			if result.get(self.output_field) is None:
				logger.info("Ambiguous query — no confident match, skipping document resolution",
					**_query_log_meta(query), business_id=context.get("business_id"))
				# Remove the None value so downstream resolvers don't see it
				cleaned = {k: v for k, v in result.items() if v is not None or k != self.output_field}
				return cleaned
			return result
		except ResolverError as e:
			# For ambiguous queries, resolver errors are non-fatal — just skip
			if intent == QueryIntent.AMBIGUOUS:
				logger.info("Ambiguous query resolver error (non-fatal, skipping)",
					**_query_log_meta(query), business_id=context.get("business_id"),
					error_code=getattr(e, "error_code", "RESOLVER_ERROR"),
					resolver_type=getattr(e, "resolver_type", "unknown"))
				return input_data
			raise

	async def _resolve_impl(self, input_value: Any, context: Dict[str, Any]) -> str:
		query = str(input_value)
		business_id = context.get("business_id")
		system_mode = context.get("system_mode", False)
		intent = context.get("query_intent", QueryIntent.TARGETED.value)

		if not business_id and not system_mode:
			raise ResolverError(
				message="business_id required for auto document resolution",
				resolver_type=self.resolver_type,
				input_field=self.input_field,
				error_code="MISSING_BUSINESS_ID",
				details=_query_log_meta(query),
			)

		# Use higher threshold for ambiguous queries — only resolve if confident
		semantic_threshold = (
			_AMBIGUOUS_SEMANTIC_THRESHOLD if intent == QueryIntent.AMBIGUOUS.value
			else _SEMANTIC_SCORE_THRESHOLD
		)

		# 0. Deterministic alias resolution for numbered document references
		# like "case file 2" or "document 03". This is more reliable than
		# semantic search for explicit file-number requests.
		alias_result = await self._direct_alias_lookup(query, business_id)
		if alias_result:
			document_id = alias_result["document_id"]
			filename = alias_result.get("filename")
			score = alias_result.get("score", 1.0)
			logger.info("Auto-resolved document via alias",
				document_id=document_id, **_text_log_meta("filename", filename), business_id=business_id,
				search_method="alias", score=round(score, 4), **_query_log_meta(query), intent=intent)
			context["auto_resolved_document"] = {
				"document_id": document_id,
				"filename": filename,
				"auto_resolved": True,
				"search_method": "alias",
				"score": score,
			}
			return document_id

		# 1. Try semantic search (best accuracy)
		result = await self._semantic_search(query, business_id, threshold=semantic_threshold)
		search_method = "semantic"

		# 2. Fall back to text search (only for TARGETED, not AMBIGUOUS)
		if not result and intent == QueryIntent.TARGETED.value:
			logger.warning("Semantic search failed or no match, falling back to text search",
				business_id=business_id, **_query_log_meta(query))
			result = await self._text_search(query, business_id)
			search_method = "text"

		# 3. Last resort: regex (only for TARGETED)
		if not result and intent == QueryIntent.TARGETED.value:
			logger.warning("Text search failed, falling back to regex search",
				business_id=business_id, **_query_log_meta(query))
			result = await self._regex_search(query, business_id)
			search_method = "regex"

		# For AMBIGUOUS queries that didn't meet the higher threshold: don't error,
		# just skip resolution and let the tool handle it without document scoping
		if not result and intent == QueryIntent.AMBIGUOUS.value:
			logger.info("Ambiguous query did not meet confidence threshold — skipping document resolution",
				**_query_log_meta(query), business_id=business_id, threshold=semantic_threshold)
			# Don't raise — return None to signal "no document resolved"
			# The resolve() method in InputResolverBase will still set output_field,
			# but we need to prevent that. Raise a special skip signal.
			return None

		if not result:
			raise ResolverError(
				message="Could not find a relevant document. Please select a document manually or upload the relevant file.",
				resolver_type=self.resolver_type,
				input_field=self.input_field,
				error_code="NO_MATCHING_DOCUMENT",
				details={**_query_log_meta(query), "business_id": business_id},
			)

		document_id = result["document_id"]
		score = result.get("score", 0)
		filename = await self._get_document_filename(document_id, business_id)

		logger.info("Auto-resolved document",
			document_id=document_id, **_text_log_meta("filename", filename), business_id=business_id,
			search_method=search_method, score=round(score, 4), **_query_log_meta(query),
			intent=intent)

		context["auto_resolved_document"] = {
			"document_id": document_id,
			"filename": filename,
			"auto_resolved": True,
			"search_method": search_method,
			"score": score,
		}

		return document_id

	async def _direct_alias_lookup(self, query: str, business_id: str) -> Optional[Dict[str, Any]]:
		"""Resolve explicit numbered document references before semantic search."""
		number = self._extract_numbered_reference(query)
		if not number:
			return None

		patterns = self._alias_patterns(number, query)
		if not patterns:
			return None

		for pattern in patterns:
			doc = await self._corpus.documents.find_one(
				{"business_id": business_id, "filename": {"$regex": pattern, "$options": "i"}},
				{"_id": 1, "filename": 1},
			)
			if doc:
				return {
					"document_id": str(doc.get("_id")),
					"filename": doc.get("filename"),
					"score": 1.0,
				}
		return None

	@staticmethod
	def _extract_numbered_reference(query: str) -> Optional[int]:
		match = re.search(
			r"\b(case\s+file|file|document|report|statement|packet|agreement|contract)\s+0*(\d{1,2})\b",
			query,
			flags=re.I,
		)
		if not match:
			return None
		try:
			return int(match.group(2))
		except (TypeError, ValueError):
			return None

	@staticmethod
	def _alias_patterns(number: int, query: str) -> List[str]:
		query_lower = query.lower()
		normalized = f"{number:02d}"
		patterns: List[str] = []
		if "case file" in query_lower:
			patterns.append(rf"^case[_ -]?file[_ -]?0*{number}(?=[_ .-]|$)")
		if any(token in query_lower for token in ("vendor", "agreement", "contract")):
			patterns.append(rf"^{normalized}[_ -].*(vendor|agreement|contract)")
		if any(token in query_lower for token in ("financial", "statement")):
			patterns.append(rf"^{normalized}[_ -].*(financial|statement)")
		if any(token in query_lower for token in ("policy", "incident", "hr")):
			patterns.append(rf"^{normalized}[_ -].*(policy|incident|hr)")
		patterns.append(rf"^0*{number}[_ -]")
		return patterns

	# ─── SEMANTIC SEARCH (Vector) ────────────────────────────────────────

	async def _semantic_search(self, query: str, business_id: str,
							   threshold: float = None) -> Optional[Dict[str, Any]]:
		"""Search using MongoDB Atlas $vectorSearch on embeddings."""
		threshold = threshold or _SEMANTIC_SCORE_THRESHOLD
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

			cursor = self._corpus.document_chunks.aggregate(pipeline)
			results = await cursor.to_list(length=3)

			if results and results[0].get("score", 0) >= threshold:
				return results[0]

			if results:
				logger.debug("Semantic search results below threshold",
					top_score=results[0].get("score", 0),
					threshold=threshold,
					business_id=business_id)

			return None

		except Exception as e:
			logger.warning("Semantic search failed", error=str(e), business_id=business_id)
			return None

	async def _get_embedding(self, text: str) -> Optional[List[float]]:
		"""Generate embedding for query text using the configured provider."""
		try:
			return embed_text(text)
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
			cursor = self._corpus.document_chunks.aggregate(pipeline)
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
			# Use individual words for broader matching
			words = [w for w in query.split() if len(w) > 3]
			if not words:
				words = query.split()[:3]
			pattern = "|".join(re.escape(w) for w in words[:5])

			chunk = await self._corpus.document_chunks.find_one(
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
			doc = await self._corpus.documents.find_one(
				{"_id": document_id, "business_id": business_id}, {"filename": 1})
			return doc.get("filename") if doc else None
		except Exception as e:
			logger.warning("Failed to fetch document filename",
				document_id=document_id, error=str(e))
			return None
