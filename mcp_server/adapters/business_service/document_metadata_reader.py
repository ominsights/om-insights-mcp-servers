"""Business Service document metadata read model for the corpus adapter."""

import re
from typing import Any, Dict, List, Optional


class BusinessServiceDocumentMetadataReader:
	"""Owns Business Service `documents` collection lookups for MCP retrieval."""

	def __init__(self, documents: Any) -> None:
		self._documents = documents

	async def find_document(
		self,
		*,
		business_id: Optional[str],
		identifier: str,
		system_mode: bool = False,
		query_hint: str = "",
		projection: Optional[Dict[str, int]] = None,
	) -> Optional[Dict[str, Any]]:
		"""Find one document by canonical ID, Mongo ID, filename, or safe alias."""
		identifier = str(identifier or "").strip()
		if not identifier:
			return None

		projection = projection or None
		for key in ("document_id", "_id"):
			document = await self._documents.find_one(
				self._document_query({key: identifier}, business_id=business_id, system_mode=system_mode),
				projection,
			)
			if document:
				return document

		if business_id:
			document = await self._documents.find_one(
				{"filename": identifier, "business_id": business_id},
				projection,
			)
			if document:
				return document

			alias_pattern = self._alias_regex(identifier=identifier, query_hint=query_hint)
			if alias_pattern:
				return await self._documents.find_one(
					{"filename": {"$regex": alias_pattern, "$options": "i"}, "business_id": business_id},
					projection,
				)

		return None

	async def find_document_by_filename_patterns(
		self,
		*,
		business_id: str,
		patterns: List[str],
		projection: Optional[Dict[str, int]] = None,
	) -> Optional[Dict[str, Any]]:
		"""Find one tenant-scoped document whose filename matches one pattern."""
		for pattern in patterns:
			document = await self._documents.find_one(
				{"business_id": business_id, "filename": {"$regex": pattern, "$options": "i"}},
				projection,
			)
			if document:
				return document
		return None

	async def resolve_document_id(self, *, business_id: str, identifier: str) -> str:
		"""Resolve a user-facing identifier to the chunk document_id."""
		document = await self.find_document(
			business_id=business_id,
			identifier=identifier,
			projection={"_id": 1, "document_id": 1},
		)
		if not document:
			return identifier
		return self._canonical_document_id(document, identifier)

	async def resolve_document_ids(self, *, business_id: str, identifiers: List[str]) -> List[str]:
		"""Resolve many user-facing identifiers, preserving order and uniqueness."""
		resolved: List[str] = []
		seen = set()
		for value in identifiers:
			document_id = await self.resolve_document_id(business_id=business_id, identifier=value)
			if document_id and document_id not in seen:
				seen.add(document_id)
				resolved.append(document_id)
		return resolved

	async def list_project_document_ids(
		self,
		*,
		business_id: str,
		project_id: str,
		document_id: Optional[str] = None,
	) -> List[str]:
		"""Return document IDs belonging to one project and tenant."""
		query = {"business_id": business_id, "project_id": project_id}
		if document_id:
			query["document_id"] = document_id
		cursor = self._documents.find(query, {"document_id": 1, "_id": 1})
		document_ids: List[str] = []
		seen = set()
		for document in await self._to_list(cursor):
			resolved_id = self._canonical_document_id(document, "")
			if resolved_id and resolved_id not in seen:
				seen.add(resolved_id)
				document_ids.append(resolved_id)
		return document_ids

	@staticmethod
	def _document_query(base: Dict[str, Any], *, business_id: Optional[str], system_mode: bool) -> Dict[str, Any]:
		query = dict(base)
		if business_id and not system_mode:
			query["business_id"] = business_id
		return query

	@staticmethod
	def _canonical_document_id(document: Dict[str, Any], fallback: str) -> str:
		return str(document.get("document_id") or document.get("_id") or fallback)

	@staticmethod
	async def _to_list(cursor: Any) -> List[Dict[str, Any]]:
		if hasattr(cursor, "to_list"):
			return await cursor.to_list(length=None)
		results = []
		async for document in cursor:
			results.append(document)
		return results

	@staticmethod
	def _alias_regex(*, identifier: str, query_hint: Optional[str]) -> Optional[str]:
		"""Build a filename regex for explicit numeric document aliases.

		This intentionally avoids domain vocabulary. MCP may hydrate explicit
		identifiers, but it must not infer a business domain from query text.
		"""
		raw = (identifier or "").strip()
		if not raw:
			return None

		query = (query_hint or "").lower()
		number: Optional[int] = None
		matched_reference = False
		match = re.search(
			r"\b(file|document|record|item|material|packet)\s+0*(\d{1,3})\b",
			f"{raw} {query}",
			flags=re.I,
		)
		if match:
			number = int(match.group(2))
			matched_reference = True
		elif raw.isdigit():
			number = int(raw)

		if number is None:
			return None

		if raw.isdigit() and not matched_reference:
			return None
		return rf"^0*{number}(?=[_ .-]|$)"
