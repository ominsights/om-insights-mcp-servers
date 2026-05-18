# mcp_server/executor/resolvers/document_resolver.py
"""
Document Resolver
=================

Resolves document_id → document_text for template tools.

SECURITY: Enforces business_id for tenant isolation.
- User requests MUST include business_id
- System/internal tools can use system_mode=True in context
"""

import hashlib
import re
from typing import Dict, Any, Optional, List

from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.adapters.business_service.document_corpus import BusinessServiceDocumentCorpus
from mcp_server.adapters.business_service.protocols import DocumentCorpusProtocol
from mcp_server.exceptions import ResolverError
from mcp_server.executor.resolvers.input_resolver_base import InputResolverBase
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.document-resolver")


def _safe_text_meta(prefix: str, value: Optional[str]) -> Dict[str, Any]:
	"""Return non-raw metadata for potentially user-controlled text."""
	text = str(value or "")
	return {
		f"{prefix}_hash": hashlib.sha256(text.encode("utf-8")).hexdigest()[:16],
		f"{prefix}_length": len(text),
	}


class DocumentResolver(InputResolverBase):
	"""
	Resolves document_id to document content.
	
	Fetches document chunks from MongoDB and concatenates them
	into full document text for template tools.
	
	Collections used:
	- documents: Document metadata (for access control)
	- document_chunks: Actual content chunks
	"""
	
	def __init__(
		self,
		db: Optional[AsyncIOMotorDatabase] = None,
		corpus: Optional[DocumentCorpusProtocol] = None,
		max_chunks: int = 100,
		max_content_length: int = 100_000,  # ~25k tokens
	):
		"""
		Initialize document resolver.
		
		Args:
			db: MongoDB database connection
			max_chunks: Maximum chunks to fetch per document
			max_content_length: Maximum total content length (chars)
		"""
		if corpus is None and db is None:
			raise ValueError("DocumentResolver requires db or corpus")
		self._corpus=corpus or BusinessServiceDocumentCorpus(db)  # type: ignore[arg-type]
		self._max_chunks=max_chunks
		self._max_content_length=max_content_length
	
	@property
	def resolver_type(self) -> str:
		return "document"
	
	@property
	def input_field(self) -> str:
		return "document_id"
	
	@property
	def output_field(self) -> str:
		return "document_text"
	
	async def _resolve_impl(self, input_value: Any, context: Dict[str, Any]) -> str:
		"""
		Fetch document content from MongoDB.
		
		Args:
			input_value: document_id string (internal doc_xxx ID or filename)
			context: Execution context with business_id
		
		Returns:
			Full document text content
		
		Raises:
			ResolverError: If business_id missing (security) or document not found
		"""
		document_id=str(input_value)
		business_id=context.get("business_id")
		system_mode=context.get("system_mode", False)
		
		# SECURITY: Enforce business_id for tenant isolation
		if not business_id and not system_mode:
			raise ResolverError(message="business_id required for document access", resolver_type=self.resolver_type,
								input_field=self.input_field, error_code="MISSING_BUSINESS_ID",
								details=_safe_text_meta("document_id", document_id))
		
		# 1. Verify document exists and user has access
		document=await self._get_document(
			document_id,
			business_id,
			system_mode,
			context_query=str(context.get("query", "") or ""),
		)
		if not document:
			raise ResolverError(message="Document not found or access denied",
								resolver_type=self.resolver_type, input_field=self.input_field,
								error_code="DOCUMENT_NOT_FOUND",
								details={**_safe_text_meta("document_id", document_id), "business_id": business_id})
		
		# Use the resolved internal _id for chunk lookup (handles filename→ID resolution)
		resolved_id = str(document.get("_id", document_id))
		resolved_filename = document.get("filename") or document_id
		
		# 2. Fetch document chunks under the same tenant scope used for metadata access.
		chunks=await self._get_chunks(resolved_id, business_id=business_id, system_mode=system_mode)
		if not chunks:
			raise ResolverError(message="No content found for document",
								resolver_type=self.resolver_type, input_field=self.input_field, error_code="NO_CONTENT",
								details=_safe_text_meta("document_id", resolved_id))
		
		# 3. Concatenate chunks into full text
		content=self._concatenate_chunks(chunks)
		context.setdefault("resolved_documents", [])
		context["resolved_documents"].append({
			"document_id": resolved_id,
			"filename": resolved_filename,
			"resolver": self.resolver_type,
		})
		
		logger.info("Resolved document", document_id=resolved_id, business_id=business_id, chunks_count=len(chunks),
					content_length=len(content))
		
		return content
	
	async def _get_document(
		self,
		document_id: str,
		business_id: Optional[str],
		system_mode: bool = False,
		context_query: str = "",
	) -> Optional[Dict[str, Any]]:
		"""
		Get document metadata and verify access.
		
		Supports both internal document IDs (doc_xxx) and filenames.
		When a filename is passed (e.g. "case_file_1_property_dispute.docx"),
		falls back to a filename lookup so the LLM doesn't need to know
		internal IDs.
		
		Access control:
		- If business_id provided, document must belong to that business
		- If system_mode=True, allow access without business_id check
		"""
		query={"_id": document_id}
		
		# Add business_id filter unless in system mode
		if business_id and not system_mode:
			query["business_id"]=business_id
		
		document=await self._corpus.documents.find_one(query)
		
		# Fallback: if not found by _id, try matching by filename.
		# The LLM often passes the filename (from document_filenames in the request)
		# instead of the internal doc_xxx ID.
		if not document and business_id:
			filename_query={"filename": document_id, "business_id": business_id}
			document=await self._corpus.documents.find_one(filename_query)
			if document:
				logger.info("Resolved document by filename fallback",
							extra={**_safe_text_meta("filename", document_id), "resolved_id": document.get("_id"),
								   "business_id": business_id})

		if not document and business_id:
			alias_query=self._alias_regex(document_id=document_id, original_query=context_query)
			if alias_query:
				document=await self._corpus.documents.find_one(
					{"business_id": business_id, "filename": {"$regex": alias_query, "$options": "i"}}
				)
				if document:
					logger.info(
						"Resolved document by alias fallback",
						extra={
							**_safe_text_meta("document_id_alias", document_id),
							**_safe_text_meta("query_hint", context_query),
							"resolved_id": document.get("_id"),
							"business_id": business_id,
						},
					)
		
		return document

	@staticmethod
	def _alias_regex(*, document_id: str, original_query: Optional[str]) -> Optional[str]:
		"""Build a filename regex for numeric or numbered document aliases."""
		raw=(document_id or "").strip()
		if not raw:
			return None

		query=(original_query or "").lower()
		number: Optional[int]=None
		match=re.search(r"\b(case\s+file|file|document|report|statement|packet|agreement|contract)\s+0*(\d{1,2})\b",
						query, flags=re.I)
		if match:
			number=int(match.group(2))
		elif raw.isdigit():
			number=int(raw)

		if number is None:
			return None

		if "case file" in query:
			return rf"^case[_ -]?file[_ -]?0*{number}(?=[_ .-]|$)"
		if any(token in query for token in ("vendor", "agreement", "contract")):
			return rf"^{number:02d}[_ -].*(vendor|agreement|contract)"
		if any(token in query for token in ("financial", "statement")):
			return rf"^{number:02d}[_ -].*(financial|statement)"
		if any(token in query for token in ("policy", "incident", "hr")):
			return rf"^{number:02d}[_ -].*(policy|incident|hr)"
		if raw.isdigit():
			return None
		return rf"^0*{number}[_ -]"
	
	async def _get_chunks(
		self,
		document_id: str,
		*,
		business_id: Optional[str],
		system_mode: bool,
	) -> List[Dict[str, Any]]:
		"""
		Fetch document chunks ordered by chunk_index.
		"""
		query={"document_id": document_id}
		if business_id and not system_mode:
			query["business_id"]=business_id
		cursor=self._corpus.document_chunks.find(query).sort("chunk_index", 1).limit(self._max_chunks)
		
		chunks=await cursor.to_list(length=self._max_chunks)
		return chunks
	
	def _concatenate_chunks(self, chunks: List[Dict[str, Any]]) -> str:
		"""
		Concatenate chunks into full document text.
		
		Respects max_content_length to avoid context bloat.
		"""
		parts=[]
		total_length=0
		
		for chunk in chunks:
			content=chunk.get("content", "")
			
			# Check if adding this chunk would exceed limit
			if total_length + len(content) > self._max_content_length:
				# Add truncated content
				remaining=self._max_content_length - total_length
				if remaining > 100:  # Only add if meaningful
					parts.append(content[:remaining])
					parts.append("\n\n[Document truncated due to length...]")
				break
			
			parts.append(content)
			total_length+=len(content)
		
		return "\n\n".join(parts)


class MultiDocumentResolver(InputResolverBase):
	"""
	Resolves document_ids (list) to document_texts (list).
	
	For tools that need to compare or analyze multiple documents.
	"""
	
	def __init__(
		self,
		db: Optional[AsyncIOMotorDatabase] = None,
		corpus: Optional[DocumentCorpusProtocol] = None,
		max_documents: int = 5,
		max_chunks: int = 100,
		max_content_per_doc: int = 20_000,
	):
		if corpus is None and db is None:
			raise ValueError("MultiDocumentResolver requires db or corpus")
		self._corpus=corpus or BusinessServiceDocumentCorpus(db)  # type: ignore[arg-type]
		self._max_documents=max_documents
		self._max_chunks=max_chunks
		self._max_content_per_doc=max_content_per_doc

	def can_resolve(self, input_data: Dict[str, Any]) -> bool:
		has_input="document_ids" in input_data
		has_output=self.output_field in input_data and input_data[self.output_field]
		return has_input and not has_output
	
	@property
	def resolver_type(self) -> str:
		return "multi_document"
	
	@property
	def input_field(self) -> str:
		return "document_ids"
	
	@property
	def output_field(self) -> str:
		return "document_texts"
	
	async def _resolve_impl(self, input_value: Any, context: Dict[str, Any]) -> List[Dict[str, str]]:
		"""
		Fetch multiple documents.
		
		Returns list of {document_id, content} dicts.
		"""
		document_ids=list(input_value or [])[:self._max_documents]
		results=[]
		if not document_ids:
			return results

		per_doc_limit=self._content_limit_per_doc(context=context, document_count=len(document_ids))
		single_resolver=DocumentResolver(
			corpus=self._corpus,
			max_chunks=self._max_chunks,
			max_content_length=per_doc_limit,
		)
		
		for doc_id in document_ids:
			try:
				content=await single_resolver._resolve_impl(input_value=doc_id, context=context)
				results.append({"document_id": doc_id, "content": content})
			except Exception as e:
				logger.warning("Failed to resolve document",
							   extra={**_safe_text_meta("document_id", doc_id), "error_type": type(e).__name__})
				results.append({"document_id": doc_id, "content": f"[Error: {e}]"})
		
		return results

	def _content_limit_per_doc(self, *, context: Dict[str, Any], document_count: int) -> int:
		"""Keep resolved evidence proportional to the caller's token budget."""
		try:
			token_budget=int(context.get("token_budget") or 0)
		except (TypeError, ValueError):
			token_budget=0
		if token_budget <= 0:
			return self._max_content_per_doc
		total_char_budget=max(4_000, min(self._max_content_per_doc * max(document_count, 1), token_budget * 4))
		return max(1_200, total_char_budget // max(document_count, 1))
