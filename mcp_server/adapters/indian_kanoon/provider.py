"""Indian Kanoon legal authority provider adapter."""

from __future__ import annotations

from typing import Any

import httpx

from mcp_server.adapters.indian_kanoon.client import IndianKanoonClient
from mcp_server.adapters.indian_kanoon.normalizer import IndianKanoonResultNormalizer
from mcp_server.adapters.indian_kanoon.warnings import provider_warning
from mcp_server.config.settings import IndianKanoonAuthoritySettings
from mcp_server.services.legal_authority.models import (
	LegalAuthorityProviderError,
	LegalAuthorityProviderResponse,
	LegalAuthorityQuery,
)
from mcp_server.services.legal_authority.protocols import LegalAuthorityProviderProtocol
from mcp_server.services.legal_authority.ranking import rank_authority_results


class IndianKanoonAuthorityProvider(LegalAuthorityProviderProtocol):
	"""Adapter that turns Indian Kanoon API payloads into authority results."""

	def __init__(
		self,
		settings: IndianKanoonAuthoritySettings,
		*,
		client: IndianKanoonClient | None = None,
		normalizer: IndianKanoonResultNormalizer | None = None,
	):
		self._settings = settings
		self._client = client or IndianKanoonClient(settings)
		self._normalizer = normalizer or IndianKanoonResultNormalizer(settings)
		self._public_base_url = settings.public_base_url.rstrip("/")

	@property
	def provider_name(self) -> str:
		return "indian_kanoon"

	async def search(self, query: LegalAuthorityQuery, *, request_id: str) -> LegalAuthorityProviderResponse:
		if not self._settings.api_token.strip():
			return LegalAuthorityProviderResponse(
				status="failed",
				results=[],
				warnings=[provider_warning("PROVIDER_NOT_CONFIGURED", "Legal authority provider is not configured")],
				provider_metadata={"provider": self.provider_name, "queries_attempted": []},
			)

		queries = self._queries(query)
		result_limit = self._result_limit(query.result_limit)
		results: list[dict[str, Any]] = []
		warnings: list[dict[str, Any]] = []
		queries_attempted: list[str] = []
		search_diagnostics: list[dict[str, Any]] = []
		seen_ids: set[str] = set()

		async with httpx.AsyncClient(timeout=self._settings.timeout_seconds) as http_client:
			for query_index, search_text in enumerate(queries):
				if len(results) >= result_limit:
					break
				queries_attempted.append(search_text)
				try:
					raw, retry_warnings = await self._client.search_raw(http_client, search_text, request_id=request_id)
					warnings.extend(retry_warnings)
				except LegalAuthorityProviderError as exc:
					warnings.append(provider_warning(exc.code, exc.message, retryable=exc.retryable))
					if not exc.retryable:
						break
					continue

				search_diagnostics.append(self._normalizer.search_diagnostics(raw, query=search_text, query_index=query_index))
				for rank, item in enumerate(self._normalizer.raw_docs(raw), start=1):
					normalized = self._normalizer.normalize_result(
						item,
						search_query=search_text,
						query_index=query_index,
						rank=rank,
					)
					document_id = str(normalized.get("document_id") or "")
					if document_id and document_id != "unknown" and document_id in seen_ids:
						continue
					if document_id and document_id != "unknown":
						seen_ids.add(document_id)
					results.append(normalized)
					if len(results) >= result_limit:
						break

			results = rank_authority_results(results)
			if results and self._settings.fragment_hydration_limit > 0:
				await self._hydrate_fragments(
					http_client,
					results=results,
					queries=queries,
					warnings=warnings,
					request_id=request_id,
				)
				results = rank_authority_results(results)
			if results and self._settings.document_hydration_limit > 0:
				await self._hydrate_documents(
					http_client,
					results=results,
					queries=queries,
					warnings=warnings,
					request_id=request_id,
				)
				results = rank_authority_results(results)

		status = self._status(results, warnings)
		if not results and not warnings:
			warnings.append(provider_warning("NO_RESULTS", "No legal authority results were returned"))
		return LegalAuthorityProviderResponse(
			status=status,
			results=results,
			warnings=warnings,
			provider_metadata={
				"provider": self.provider_name,
				"queries_attempted": queries_attempted,
				"result_limit": result_limit,
				"search_max_cites": self._settings.search_max_cites,
				"fragment_hydration_limit": self._settings.fragment_hydration_limit,
				"document_hydration_limit": self._settings.document_hydration_limit,
				"document_hydration_max_docsize_chars": self._settings.document_hydration_max_docsize_chars,
				"document_excerpt_max_chars": self._settings.document_excerpt_max_chars,
				"document_max_cites": self._settings.document_max_cites,
				"document_max_cited_by": self._settings.document_max_cited_by,
				"searches": search_diagnostics,
				"source_endpoints": self._source_endpoints(results),
				"attribution": {
					"required": True,
					"label": "Indian Kanoon",
					"url": self._public_base_url,
				},
			},
		)

	async def _hydrate_fragments(
		self,
		http_client: httpx.AsyncClient,
		*,
		results: list[dict[str, Any]],
		queries: list[str],
		warnings: list[dict[str, Any]],
		request_id: str,
	) -> None:
		hydration_count = min(len(results), self._settings.fragment_hydration_limit)
		for result in results[:hydration_count]:
			document_id = self._string(result.get("provider_document_id") or result.get("document_id"))
			search_text = str((result.get("search") or {}).get("query") or queries[0])
			if not document_id or document_id == "unknown":
				continue
			try:
				fragment_raw, retry_warnings = await self._client.fragment_raw(
					http_client,
					document_id,
					search_text,
					request_id=request_id,
				)
				warnings.extend(retry_warnings)
			except LegalAuthorityProviderError as exc:
				warnings.append(provider_warning(
					exc.code,
					f"{exc.message} while hydrating authority fragment",
					retryable=exc.retryable,
					document_id=document_id,
				))
				continue
			self._normalizer.apply_fragment(result, fragment_raw, query=search_text)

	async def _hydrate_documents(
		self,
		http_client: httpx.AsyncClient,
		*,
		results: list[dict[str, Any]],
		queries: list[str],
		warnings: list[dict[str, Any]],
		request_id: str,
	) -> None:
		hydration_count = min(len(results), self._settings.document_hydration_limit)
		for result in results[:hydration_count]:
			document_id = self._string(result.get("provider_document_id") or result.get("document_id"))
			search_text = str((result.get("search") or {}).get("query") or queries[0])
			if not document_id or document_id == "unknown":
				continue
			docsize = self._optional_int((result.get("document_metrics") or {}).get("docsize_chars"))
			if docsize and docsize > self._settings.document_hydration_max_docsize_chars:
				verification = result.setdefault("verification", {})
				verification["document_hydration_skipped"] = True
				verification["document_hydration_skip_reason"] = "docsize_exceeds_limit"
				verification["document_hydration_max_docsize_chars"] = self._settings.document_hydration_max_docsize_chars
				continue
			try:
				document_raw, retry_warnings = await self._client.document_raw(
					http_client,
					document_id,
					request_id=request_id,
				)
				warnings.extend(retry_warnings)
			except LegalAuthorityProviderError as exc:
				warnings.append(provider_warning(
					exc.code,
					f"{exc.message} while hydrating authority document excerpt",
					retryable=exc.retryable,
					document_id=document_id,
				))
				continue
			self._normalizer.apply_document(result, document_raw, query=search_text)

	def _queries(self, query: LegalAuthorityQuery) -> list[str]:
		queries = [query.primary_query, *query.alternative_queries]
		normalized = []
		seen = set()
		for item in queries:
			text = str(item or "").strip()
			dedupe_key = " ".join(text.lower().split())
			if not text or dedupe_key in seen:
				continue
			seen.add(dedupe_key)
			normalized.append(text[:500])
		return normalized[:3] or [query.primary_query[:500]]

	def _result_limit(self, requested: int | None) -> int:
		if requested is None:
			return self._settings.result_limit
		return min(max(int(requested or 1), 1), self._settings.result_limit)

	@staticmethod
	def _status(results: list[dict[str, Any]], warnings: list[dict[str, Any]]) -> str:
		unrecovered_warnings = [warning for warning in warnings if not warning.get("recovered")]
		if results and not unrecovered_warnings:
			return "completed"
		if results:
			return "partial"
		if warnings:
			return "failed"
		return "no_results"

	@staticmethod
	def _source_endpoints(results: list[dict[str, Any]]) -> list[str]:
		endpoints = ["search"]
		if any((item.get("verification") or {}).get("fragment_accessed") for item in results):
			endpoints.append("docfragment")
		if any((item.get("verification") or {}).get("full_document_accessed") for item in results):
			endpoints.append("doc")
		return endpoints

	@staticmethod
	def _string(value: Any) -> str | None:
		text = str(value or "").strip()
		return text or None

	@staticmethod
	def _optional_int(value: Any) -> int | None:
		try:
			return int(value)
		except (TypeError, ValueError):
			return None
