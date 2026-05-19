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
from typing import Dict, Any, Optional, List

from mcp_server.retrieval.protocols import DocumentCorpusProtocol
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
	
	Data source:
	- DocumentCorpusProtocol: read-only corpus access and BS schema normalization
	"""
	
	def __init__(
		self,
		corpus: DocumentCorpusProtocol,
		max_chunks: int = 100,
		max_content_length: int = 100_000,  # ~25k tokens
	):
		"""
		Initialize document resolver.
		
		Args:
			corpus: Document corpus boundary injected by DI
			max_chunks: Maximum chunks to fetch per document
			max_content_length: Maximum total content length (chars)
		"""
		self._corpus=corpus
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
		
		# Use the canonical chunk document_id when present; fall back to _id for older records.
		resolved_id = str(document.get("document_id") or document.get("_id") or document_id)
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
		document=await self._corpus.find_document(
			business_id=business_id,
			identifier=document_id,
			system_mode=system_mode,
			query_hint=context_query,
		)
		if document and str(document.get("_id") or document.get("document_id") or "") != document_id:
			logger.info("Resolved document through corpus adapter",
						extra={**_safe_text_meta("document_identifier", document_id),
							   "resolved_id": document.get("_id") or document.get("document_id"),
							   "business_id": business_id})
		return document
	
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
		return await self._corpus.get_document_chunks(
			document_id=document_id,
			business_id=business_id,
			system_mode=system_mode,
			limit=self._max_chunks,
		)
	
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
		corpus: DocumentCorpusProtocol,
		max_documents: int = 5,
		max_chunks: int = 100,
		max_content_per_doc: int = 20_000,
	):
		self._corpus=corpus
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
