"""Document Search Handler — Hybrid Search."""

from typing import Any, Dict, List, Optional

from mcp_server.retrieval.embeddings.protocols import EmbeddingProviderProtocol
from mcp_server.retrieval.protocols import DocumentCorpusProtocol
from mcp_server.executor.handlers.native_handler_base import NativeToolHandlerBase
from shared_layer.logging import log_operation

from .observability import current_logger, query_log_meta
from .scoring import normalize_limit, optional_text, optional_text_list
from .scope_resolver import ScopeResolverMixin
from .search_strategies import SearchStrategiesMixin
from .signals import (
	is_overview_query,
	is_scoped_multi_document_coverage_query,
	is_scoped_multi_document_overview,
)


class DocumentSearchHandler(ScopeResolverMixin, SearchStrategiesMixin, NativeToolHandlerBase):
	"""
	Hybrid document search: vector -> text -> lexical -> overview fallback.

	Injected with a document corpus boundary. The concrete Business Service
	corpus adapter is owned by DI, not by retrieval runtime code.
	"""

	def __init__(
		self,
		*,
		corpus: DocumentCorpusProtocol,
		embedding_provider: EmbeddingProviderProtocol,
		vector_store: Any = None,
	):
		super().__init__(vector_store=vector_store)
		self._corpus = corpus
		self._embedding_provider = embedding_provider
		self._text_index_available: Optional[bool] = None

	@property
	def slug(self) -> str:
		return "document_search"

	@log_operation(component="DocumentSearchHandler")
	async def execute(self, context: Dict[str, Any], input_data: Dict[str, Any]) -> Dict[str, Any]:
		"""Execute hybrid document search."""
		query = str(input_data.get("query") or "").strip()
		limit = normalize_limit(input_data.get("limit", 10))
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

		if document_id:
			document_id = await self._resolve_document_scope_id(
				business_id=business_id,
				document_id=document_id,
			)
			if not document_id:
				current_logger().info(
					"Document-scoped search has no accessible document",
					business_id=business_id,
					**query_log_meta(query),
				)
				return {
					"results": [],
					"total": 0,
					**query_log_meta(query),
					"search_strategy": "none",
					"document_scoped": True,
					"document_count": 0,
				}
		if document_ids_supplied and not explicit_document_ids:
			current_logger().info("Document-list-scoped search has no documents", business_id=business_id, **query_log_meta(query))
			return {"results": [], "total": 0, **query_log_meta(query), "search_strategy": "none",
					"document_list_scoped": True, "document_count": 0}
		if explicit_document_ids:
			explicit_document_ids = await self._resolve_document_scope_ids(
				business_id=business_id,
				document_ids=explicit_document_ids,
			)
			if document_ids_supplied and not explicit_document_ids:
				current_logger().info(
					"Document-list-scoped search resolved to no accessible documents",
					business_id=business_id,
					**query_log_meta(query),
				)
				return {
					"results": [],
					"total": 0,
					**query_log_meta(query),
					"search_strategy": "none",
					"document_list_scoped": True,
					"document_count": 0,
				}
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
		coverage_requested = is_scoped_multi_document_coverage_query(query, scoped_document_ids)
		results: List[Dict[str, Any]] = []
		strategy_used = "none"
		search_metrics = {
			"vector_hit_count": 0,
			"text_hit_count": 0,
			"lexical_hit_count": 0,
			"overview_hit_count": 0,
			"coverage_hit_count": 0,
			"vector_top_score": None,
			"text_top_score": None,
			"lexical_top_score": None,
			"overview_requested": is_overview,
			"coverage_requested": coverage_requested,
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
				business_id, limit, document_id=document_id, document_ids=scoped_document_ids
			)
			search_metrics["overview_hit_count"] = len(overview_results)
			if overview_results:
				results.extend(overview_results)
				strategy_used = "overview"
				current_logger().info("Overview search returned results", count=len(overview_results), **query_log_meta(query))

		if not is_overview:
			vector_results = await self._vector_search(
				query, business_id, limit, document_id=document_id, document_ids=scoped_document_ids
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
					query, business_id, remaining, seen_ids,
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
					query, business_id, remaining, seen_ids,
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
					business_id, limit, document_id=document_id, document_ids=scoped_document_ids
				)
				search_metrics["overview_hit_count"] = len(overview_results)
				if overview_results:
					results.extend(overview_results)
					strategy_used = "overview"
					current_logger().info("Overview fallback returned results", count=len(overview_results))

			if coverage_requested and scoped_document_ids:
				covered_document_ids = {str(result.get("document_id") or "").strip() for result in results}
				missing_document_ids = [
					doc_id for doc_id in scoped_document_ids
					if str(doc_id or "").strip() and doc_id not in covered_document_ids
				]
				if missing_document_ids:
					seen_ids = {r["document_id"] + str(r["chunk_index"]) for r in results}
					coverage_results = await self._coverage_search(
						query, business_id, missing_document_ids, seen_ids=seen_ids
					)
					search_metrics["coverage_hit_count"] = len(coverage_results)
					if coverage_results:
						results = _merge_coverage_results(results, coverage_results, limit)
						strategy_used = "hybrid_coverage" if strategy_used != "none" else "coverage"
						current_logger().info(
							"Coverage search topped up scoped documents",
							count=len(coverage_results),
							missing_document_count=len(missing_document_ids),
							**query_log_meta(query),
						)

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


def _merge_coverage_results(
	results: List[Dict[str, Any]],
	coverage_results: List[Dict[str, Any]],
	limit: int,
) -> List[Dict[str, Any]]:
	"""Preserve targeted ranking while guaranteeing coverage top-ups fit."""
	if not coverage_results:
		return results[:limit]
	coverage_keys = {
		(result.get("document_id", ""), result.get("chunk_index", 0))
		for result in coverage_results
	}
	base_limit = max(0, limit - len(coverage_keys))
	merged: List[Dict[str, Any]] = []
	seen_keys: set[tuple[Any, Any]] = set()
	for result in results[:base_limit]:
		key = (result.get("document_id", ""), result.get("chunk_index", 0))
		if key in seen_keys:
			continue
		seen_keys.add(key)
		merged.append(result)
	for result in coverage_results:
		key = (result.get("document_id", ""), result.get("chunk_index", 0))
		if key in seen_keys:
			continue
		seen_keys.add(key)
		merged.append(result)
	for result in results[base_limit:]:
		if len(merged) >= limit:
			break
		key = (result.get("document_id", ""), result.get("chunk_index", 0))
		if key in seen_keys or key in coverage_keys:
			continue
		seen_keys.add(key)
		merged.append(result)
	return merged[:limit]
