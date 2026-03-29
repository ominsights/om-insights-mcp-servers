# mcp_server/executor/resolvers/auto_document_resolver.py
"""
Auto Document Resolver
======================

Auto-resolves document_id when not provided by searching document_chunks
for the most relevant match based on the user's query.

Activates ONLY when:
- document_id is NOT in input_data
- query IS present in input_data

Uses MongoDB text search ($text) with fallback to $regex on the content field.
Scoped to business_id for tenant isolation.

SECURITY: Enforces business_id for tenant isolation.
"""

from typing import Dict, Any, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.exceptions import ResolverError
from mcp_server.executor.resolvers.base import BaseResolver
from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.auto-document-resolver")

# Minimum text search score to accept a match
DEFAULT_SCORE_THRESHOLD = 0.5


class AutoDocumentResolver(BaseResolver):
	"""
	Auto-resolves document_id when not provided, using text search on document_chunks.

	When a tool requires document_id but the user didn't select one,
	this resolver searches document_chunks for the most relevant chunk
	matching the user's query and injects the corresponding document_id.

	Collections used:
	- document_chunks: chunk content for text search
	- documents: document metadata (for filename in response metadata)
	"""

	def __init__(
		self,
		db: AsyncIOMotorDatabase,
		score_threshold: float = DEFAULT_SCORE_THRESHOLD,
	):
		"""
		Initialize auto document resolver.

		Args:
			db: MongoDB database connection (business-service DB with document_chunks)
			score_threshold: Minimum text search score to accept a match
		"""
		self._db = db
		self._score_threshold = score_threshold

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
		"""
		Activate only when document_id is absent and query is present.

		Overrides base can_resolve because the default logic checks
		input_field present + output_field absent, which is exactly what
		we need — but we also need to ensure document_id isn't already
		provided (since output_field IS document_id, the base check handles this).
		"""
		has_query = "query" in input_data and input_data["query"]
		has_document_id = "document_id" in input_data and input_data["document_id"]
		return has_query and not has_document_id

	async def _resolve_impl(self, input_value: Any, context: Dict[str, Any]) -> str:
		"""
		Search document_chunks for the best match and return its document_id.

		Args:
			input_value: The user's query string
			context: Execution context with business_id

		Returns:
			document_id of the best matching document

		Raises:
			ResolverError: If business_id missing, or no match found
		"""
		query = str(input_value)
		business_id = context.get("business_id")
		system_mode = context.get("system_mode", False)

		# SECURITY: Enforce business_id for tenant isolation
		if not business_id and not system_mode:
			raise ResolverError(
				message="business_id required for auto document resolution",
				resolver_type=self.resolver_type,
				input_field=self.input_field,
				error_code="MISSING_BUSINESS_ID",
				details={"query": query},
			)

		# Try text search first, fall back to regex
		result = await self._text_search(query, business_id)
		if not result:
			result = await self._regex_search(query, business_id)

		if not result:
			raise ResolverError(
				message="Could not find a relevant document. Please select a document manually or upload the relevant file.",
				resolver_type=self.resolver_type,
				input_field=self.input_field,
				error_code="NO_MATCHING_DOCUMENT",
				details={"query": query, "business_id": business_id},
			)

		document_id = result["document_id"]

		# Fetch filename for metadata
		filename = await self._get_document_filename(document_id, business_id)

		logger.info(
			"Auto-resolved document",
			document_id=document_id,
			filename=filename,
			business_id=business_id,
			query=query[:100],
		)

		# Store auto-resolved metadata in context for downstream use
		context["auto_resolved_document"] = {
			"document_id": document_id,
			"filename": filename,
			"auto_resolved": True,
		}

		return document_id

	async def _text_search(
		self, query: str, business_id: str
	) -> Optional[Dict[str, Any]]:
		"""
		Search document_chunks using MongoDB $text index.

		Returns the top chunk with score above threshold, or None.
		"""
		try:
			pipeline = [
				{
					"$match": {
						"$text": {"$search": query},
						"business_id": business_id,
					}
				},
				{"$addFields": {"score": {"$meta": "textScore"}}},
				{"$sort": {"score": -1}},
				{"$limit": 1},
				{
					"$project": {
						"document_id": 1,
						"score": 1,
						"chunk_index": 1,
					}
				},
			]

			cursor = self._db["document_chunks"].aggregate(pipeline)
			results = await cursor.to_list(length=1)

			if results and results[0].get("score", 0) > self._score_threshold:
				return results[0]

			return None

		except Exception as e:
			# Text index might not exist — fall through to regex
			logger.debug(
				"Text search failed, will try regex fallback",
				error=str(e),
				business_id=business_id,
			)
			return None

	async def _regex_search(
		self, query: str, business_id: str
	) -> Optional[Dict[str, Any]]:
		"""
		Fallback: search document_chunks using $regex on content field.

		Less efficient than $text but works without a text index.
		Returns the first matching chunk, or None.
		"""
		try:
			chunk = await self._db["document_chunks"].find_one(
				{
					"business_id": business_id,
					"content": {"$regex": query, "$options": "i"},
				},
				{"document_id": 1, "chunk_index": 1},
			)
			return chunk
		except Exception as e:
			logger.warning(
				"Regex search failed",
				error=str(e),
				business_id=business_id,
			)
			return None

	async def _get_document_filename(
		self, document_id: str, business_id: str
	) -> Optional[str]:
		"""
		Fetch the filename for a document from the documents collection.
		"""
		try:
			doc = await self._db["documents"].find_one(
				{"_id": document_id, "business_id": business_id},
				{"filename": 1},
			)
			return doc.get("filename") if doc else None
		except Exception as e:
			logger.warning(
				"Failed to fetch document filename",
				document_id=document_id,
				error=str(e),
			)
			return None
