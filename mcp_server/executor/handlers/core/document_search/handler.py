"""Document Search Handler — Hybrid Search."""

from typing import Any, Dict, List, Optional

from mcp_server.adapters.business_service.document_corpus import BusinessServiceDocumentCorpus
from mcp_server.adapters.business_service.protocols import DocumentCorpusProtocol
from mcp_server.executor.handlers.native_handler_base import NativeToolHandlerBase
from shared_layer.logging import log_operation

from .observability import current_logger, logger, query_log_meta
from .scoring import optional_text, optional_text_list
from .scope_resolver import ScopeResolverMixin
from .search_strategies import SearchStrategiesMixin
from .signals import is_overview_query, is_scoped_multi_document_overview


class DocumentSearchHandler(ScopeResolverMixin, SearchStrategiesMixin, NativeToolHandlerBase):
	"""
	Hybrid document search: vector -> text -> lexical -> overview fallback.

	Injected with a document corpus adapter; tests may pass a DB-like object
	that is immediately wrapped into the same adapter boundary.
	"""

	def __init__(self, *args, corpus: DocumentCorpusProtocol | None = None, **kwargs):
		super().__init__(*args, **kwargs)
		if corpus is None and self._db is None:
			raise ValueError("DocumentSearchHandler requires corpus or db")
		self._corpus = corpus or BusinessServiceDocumentCorpus(self._db)
		self._text_index_available: Optional[bool] = None

	@property
	def slug(self) -> str:
		return "document_search"

	@log_operation(component="DocumentSearchHandler")
	async def execute(self, context: Dict[str, Any], input_data: Dict[str, Any]) -> Dict[str, Any]:
		"""Execute hybrid document search."""
		query = input_data.get("query", "").strip()
		limit = input_data.get("limit", 10)
		business_id = context.get("business_id")
		document_id = optional_text(input_data.get("document_id"))
		document_ids_supplied = "document_ids" in input_data
		explicit_document_ids = optional_text_list(input_data.get("document_ids"))
		project_id = optional_text(input_data.get("project_id"))

		if not query:
			return {"results": [], "total": 0, **query_log_meta(query), "search_strategy": "none",
					"message": "Empty query provided"}
		if not business_id:
			return {"results": [], "total": 0, **query_log_meta(query), "search_strategy": "none",
					"message": "No business context available"}

		chunks_col = self._corpus.document_chunks
		if document_id:
			document_id = await self._resolve_document_scope_id(
				business_id=business_id,
				document_id=document_id,
			)
		if document_ids_supplied and not explicit_document_ids:
			current_logger().info("Document-list-scoped search has no documents", business_id=business_id, **query_log_meta(query))
			return {"results": [], "total": 0, **query_log_meta(query), "search_strategy": "none",
					"document_list_scoped": True, "document_count": 0}
		if explicit_document_ids:
			explicit_document_ids = await self._resolve_document_scope_ids(
				business_id=business_id,
				document_ids=explicit_document_ids,
			)
			if document_id:
				explicit_document_ids = [doc_id for doc_id in explicit_document_ids if doc_id == document_id]
				if not explicit_document_ids:
					current_logger().info("Document and document-list scope intersection is empty", business_id=business_id,
								document_id=document_id, **query_log_meta(query))
					return {"results": [], "total": 0, **query_log_meta(query), "search_strategy": "none",
							"document_scoped": True, "document_id": document_id,
							"document_list_scoped": True, "document_count": 0}
		project_document_ids: Optional[List[str]] = None
		scoped_document_ids: Optional[List[str]] = explicit_document_ids or None
		if project_id:
			project_document_ids = await self._resolve_project_document_ids(
				business_id=business_id,
				project_id=project_id,
				document_id=document_id,
			)
			if explicit_document_ids:
				allowed = set(explicit_document_ids)
				project_document_ids = [doc_id for doc_id in project_document_ids if doc_id in allowed]
			if not project_document_ids:
				current_logger().info("Project-scoped search has no matching documents", business_id=business_id,
							project_id=project_id, document_id=document_id, **query_log_meta(query))
				return {"results": [], "total": 0, **query_log_meta(query), "search_strategy": "none",
						"project_scoped": True, "project_id": project_id, "project_document_count": 0,
						**({"document_id": document_id, "document_scoped": True} if document_id else {}),
						**({"document_list_scoped": True, "document_count": len(explicit_document_ids)} if explicit_document_ids else {})}
			scoped_document_ids = project_document_ids

		is_overview = is_overview_query(query) or is_scoped_multi_document_overview(query, scoped_document_ids)
		results: List[Dict[str, Any]] = []
		strategy_used = "none"
		search_metrics = {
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
			current_logger().info("Document-scoped search", document_id=document_id, **query_log_meta(query), business_id=business_id)
		if explicit_document_ids:
			current_logger().info("Document-list-scoped search", document_count=len(explicit_document_ids),
						**query_log_meta(query), business_id=business_id)
		if project_id:
			current_logger().info("Project-scoped search", project_id=project_id, project_document_count=len(project_document_ids or []),
						**query_log_meta(query), business_id=business_id)

		if is_overview:
			overview_results = await self._overview_search(
				chunks_col, business_id, limit, document_id=document_id, document_ids=scoped_document_ids
			)
			search_metrics["overview_hit_count"] = len(overview_results)
			if overview_results:
				results.extend(overview_results)
				strategy_used = "overview"
				current_logger().info("Overview search returned results", count=len(overview_results), **query_log_meta(query))

		if not is_overview:
			vector_results = await self._vector_search(
				chunks_col, query, business_id, limit, document_id=document_id, document_ids=scoped_document_ids
			)
			search_metrics["vector_hit_count"] = len(vector_results)
			search_metrics["vector_top_score"] = vector_results[0]["score"] if vector_results else None
			if vector_results:
				results.extend(vector_results)
				strategy_used = "vector"
				current_logger().info("Vector search returned results", count=len(vector_results), **query_log_meta(query))
			else:
				current_logger().debug("Vector search returned no results", **query_log_meta(query), business_id=business_id,
							 document_id=document_id)

			if len(results) < limit:
				remaining = limit - len(results)
				seen_ids = {r["document_id"] + str(r["chunk_index"]) for r in results}
				text_results = await self._text_search(
					chunks_col, query, business_id, remaining, seen_ids,
					document_id=document_id, document_ids=scoped_document_ids
				)
				search_metrics["text_hit_count"] = len(text_results)
				search_metrics["text_top_score"] = text_results[0]["score"] if text_results else None
				if text_results:
					results.extend(text_results)
					strategy_used = "hybrid" if strategy_used == "vector" else "text"
					current_logger().info("Text search returned results", count=len(text_results), **query_log_meta(query))
				else:
					current_logger().debug("Text search returned no results", **query_log_meta(query), business_id=business_id,
								 document_id=document_id)

			if len(results) < limit:
				remaining = limit - len(results)
				seen_ids = {r["document_id"] + str(r["chunk_index"]) for r in results}
				lexical_results = await self._lexical_search(
					chunks_col, query, business_id, remaining, seen_ids,
					document_id=document_id, document_ids=scoped_document_ids
				)
				search_metrics["lexical_hit_count"] = len(lexical_results)
				search_metrics["lexical_top_score"] = lexical_results[0]["score"] if lexical_results else None
				if lexical_results:
					results.extend(lexical_results)
					strategy_used = "hybrid" if strategy_used in {"vector", "text"} else "lexical"
					current_logger().info("Lexical fallback returned results", count=len(lexical_results), **query_log_meta(query))
				else:
					current_logger().debug("Lexical fallback returned no results", **query_log_meta(query), business_id=business_id,
								 document_id=document_id)

			if not results:
				overview_results = await self._overview_search(
					chunks_col, business_id, limit, document_id=document_id, document_ids=scoped_document_ids
				)
				search_metrics["overview_hit_count"] = len(overview_results)
				if overview_results:
					results.extend(overview_results)
					strategy_used = "overview"
					current_logger().info("Overview fallback returned results", count=len(overview_results))

		results = results[:limit]
		current_logger().info("Document search complete", strategy=strategy_used, total=len(results), **query_log_meta(query),
					business_id=business_id, document_id=document_id, project_id=project_id,
					document_scoped=bool(document_id), project_scoped=bool(project_id),
					project_document_count=len(project_document_ids or []),
					document_list_scoped=bool(explicit_document_ids),
					document_count=len(explicit_document_ids),
					**search_metrics)

		scope_metadata = {}
		if document_id:
			scope_metadata.update({"document_scoped": True, "document_id": document_id})
		if explicit_document_ids:
			scope_metadata.update({"document_list_scoped": True, "document_count": len(explicit_document_ids),
								   "document_ids": explicit_document_ids})
		if project_id:
			scope_metadata.update({"project_scoped": True, "project_id": project_id,
								   "project_document_count": len(project_document_ids or [])})
		return {"results": results, "total": len(results), **query_log_meta(query), "search_strategy": strategy_used,
				**scope_metadata}
