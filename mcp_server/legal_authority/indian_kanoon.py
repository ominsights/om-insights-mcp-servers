"""Indian Kanoon implementation of the legal authority provider protocol."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from mcp_server.config.settings import IndianKanoonAuthoritySettings
from mcp_server.legal_authority.models import (
	LegalAuthorityProviderError,
	LegalAuthorityProviderResponse,
	LegalAuthorityQuery,
)
from mcp_server.legal_authority.protocols import LegalAuthorityProviderProtocol


class IndianKanoonAuthorityProvider(LegalAuthorityProviderProtocol):
	"""Provider adapter that normalizes Indian Kanoon search results."""

	def __init__(self, settings: IndianKanoonAuthoritySettings):
		self._settings = settings
		self._base_url = settings.base_url.rstrip("/")

	@property
	def provider_name(self) -> str:
		return "indian_kanoon"

	async def search(self, query: LegalAuthorityQuery, *, request_id: str) -> LegalAuthorityProviderResponse:
		if not self._settings.api_token.strip():
			return LegalAuthorityProviderResponse(
				status="failed",
				results=[],
				warnings=[self._warning("PROVIDER_NOT_CONFIGURED", "Legal authority provider is not configured")],
				provider_metadata={"provider": self.provider_name, "queries_attempted": []},
			)

		queries = self._queries(query)
		result_limit = self._result_limit(query.result_limit)
		results: list[dict[str, Any]] = []
		warnings: list[dict[str, Any]] = []
		queries_attempted: list[str] = []
		seen_ids: set[str] = set()

		async with httpx.AsyncClient(timeout=self._settings.timeout_seconds) as client:
			for search_text in queries:
				if len(results) >= result_limit:
					break
				queries_attempted.append(search_text)
				try:
					raw = await self._search_raw(client, search_text, request_id=request_id)
				except LegalAuthorityProviderError as exc:
					warnings.append(self._warning(exc.code, exc.message, retryable=exc.retryable))
					if not exc.retryable:
						break
					continue
				for item in self._raw_docs(raw):
					normalized = self._normalize_result(item)
					document_id = str(normalized.get("document_id") or "")
					if document_id and document_id in seen_ids:
						continue
					if document_id:
						seen_ids.add(document_id)
					results.append(normalized)
					if len(results) >= result_limit:
						break

		status = "completed" if results and not warnings else "partial" if results else "failed"
		if not results and not warnings:
			warnings.append(self._warning("NO_RESULTS", "No legal authority results were returned"))
		return LegalAuthorityProviderResponse(
			status=status,
			results=results,
			warnings=warnings,
			provider_metadata={
				"provider": self.provider_name,
				"queries_attempted": queries_attempted,
				"result_limit": result_limit,
			},
		)

	async def _search_raw(self, client: httpx.AsyncClient, query: str, *, request_id: str) -> dict[str, Any]:
		last_error: LegalAuthorityProviderError | None = None
		for attempt in range(self._settings.max_retries + 1):
			try:
				response = await client.post(
					f"{self._base_url}/search/",
					headers={
						"Accept": "application/json",
						"Authorization": f"Token {self._settings.api_token}",
						"X-Correlation-Id": request_id,
					},
					params={"formInput": query, "pagenum": 0},
				)
				return self._json_or_error(response)
			except LegalAuthorityProviderError as exc:
				last_error = exc
				if not exc.retryable or attempt >= self._settings.max_retries:
					raise
			except httpx.TimeoutException as exc:
				last_error = LegalAuthorityProviderError("PROVIDER_TIMEOUT", "Legal authority provider timed out", retryable=True)
				if attempt >= self._settings.max_retries:
					raise last_error from exc
			except httpx.RequestError as exc:
				last_error = LegalAuthorityProviderError("PROVIDER_UNAVAILABLE", "Legal authority provider is unavailable", retryable=True)
				if attempt >= self._settings.max_retries:
					raise last_error from exc
			await asyncio.sleep(self._settings.retry_base_delay_seconds * (2 ** attempt))
		if last_error:
			raise last_error
		raise LegalAuthorityProviderError("PROVIDER_UNAVAILABLE", "Legal authority provider is unavailable", retryable=True)

	def _json_or_error(self, response: httpx.Response) -> dict[str, Any]:
		if response.status_code == 429:
			raise LegalAuthorityProviderError("PROVIDER_RATE_LIMITED", "Legal authority provider rate limit was reached", retryable=True)
		if response.status_code in {401, 403}:
			raise LegalAuthorityProviderError("PROVIDER_NOT_CONFIGURED", "Legal authority provider rejected configured credentials")
		if response.status_code >= 500:
			raise LegalAuthorityProviderError("PROVIDER_UNAVAILABLE", "Legal authority provider returned a server error", retryable=True)
		if response.status_code >= 400:
			raise LegalAuthorityProviderError("PROVIDER_BAD_RESPONSE", "Legal authority provider returned an error")
		try:
			payload = response.json()
		except ValueError as exc:
			raise LegalAuthorityProviderError("PROVIDER_BAD_RESPONSE", "Legal authority provider returned unreadable JSON") from exc
		if not isinstance(payload, dict):
			raise LegalAuthorityProviderError("PROVIDER_BAD_RESPONSE", "Legal authority provider returned an unexpected payload")
		return payload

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

	def _raw_docs(self, raw: dict[str, Any]) -> list[dict[str, Any]]:
		data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
		docs = data.get("docs") if isinstance(data, dict) else None
		return [item for item in docs if isinstance(item, dict)] if isinstance(docs, list) else []

	def _normalize_result(self, raw: dict[str, Any]) -> dict[str, Any]:
		document_id = self._string(raw.get("tid") or raw.get("docid") or raw.get("id"))
		return {
			"provider": self.provider_name,
			"document_id": document_id or "unknown",
			"title": self._string(raw.get("title")) or "Untitled authority",
			"headline": self._string(raw.get("headline")),
			"court": self._string(raw.get("docsource")),
			"date": self._string(raw.get("publishdate") or raw.get("date")),
			"citations": self._string_list(raw.get("cites")),
			"url": f"{self._base_url}/doc/{document_id}/" if document_id else None,
			"score": self._score(raw),
			"provider_metadata": {"provider": self.provider_name},
		}

	@staticmethod
	def _warning(code: str, message: str, *, retryable: bool = False) -> dict[str, Any]:
		return {"code": code, "message": message, "retryable": retryable}

	@staticmethod
	def _string(value: Any) -> str | None:
		text = str(value or "").strip()
		return text or None

	@staticmethod
	def _string_list(value: Any) -> list[str]:
		if isinstance(value, list):
			return [str(item).strip() for item in value if str(item or "").strip()]
		if value:
			return [str(value).strip()]
		return []

	@staticmethod
	def _score(raw: dict[str, Any]) -> float:
		for key in ("score", "rank", "docscore"):
			try:
				return float(raw.get(key))
			except (TypeError, ValueError):
				continue
		return 0.0
