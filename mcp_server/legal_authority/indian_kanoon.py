"""Indian Kanoon implementation of the legal authority provider protocol."""

from __future__ import annotations

import asyncio
import re
from html import unescape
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
		self._public_base_url = settings.public_base_url.rstrip("/")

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
		search_diagnostics: list[dict[str, Any]] = []
		seen_ids: set[str] = set()

		async with httpx.AsyncClient(timeout=self._settings.timeout_seconds) as client:
			for query_index, search_text in enumerate(queries):
				if len(results) >= result_limit:
					break
				queries_attempted.append(search_text)
				try:
					raw, retry_warnings = await self._search_raw(client, search_text, request_id=request_id)
					warnings.extend(retry_warnings)
				except LegalAuthorityProviderError as exc:
					warnings.append(self._warning(exc.code, exc.message, retryable=exc.retryable))
					if not exc.retryable:
						break
					continue
				search_diagnostics.append(self._search_diagnostics(raw, query=search_text, query_index=query_index))
				for rank, item in enumerate(self._raw_docs(raw), start=1):
					normalized = self._normalize_result(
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

			results = self._ranked_results(results)
			if results and self._settings.fragment_hydration_limit > 0:
				hydration_count = min(len(results), self._settings.fragment_hydration_limit)
				for result in results[:hydration_count]:
					document_id = self._string(result.get("provider_document_id") or result.get("document_id"))
					search_text = str((result.get("search") or {}).get("query") or queries[0])
					if not document_id or document_id == "unknown":
						continue
					try:
						fragment_raw, retry_warnings = await self._fragment_raw(
							client,
							document_id,
							search_text,
							request_id=request_id,
						)
						warnings.extend(retry_warnings)
					except LegalAuthorityProviderError as exc:
						warnings.append(self._warning(
							exc.code,
							f"{exc.message} while hydrating authority fragment",
							retryable=exc.retryable,
							document_id=document_id,
						))
						continue
					self._apply_fragment(result, fragment_raw, query=search_text)
				results = self._ranked_results(results)

		unrecovered_warnings = [warning for warning in warnings if not warning.get("recovered")]
		status = (
			"completed"
			if results and not unrecovered_warnings
			else "partial"
			if results
			else "failed"
			if warnings
			else "no_results"
		)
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
				"search_max_cites": self._settings.search_max_cites,
				"fragment_hydration_limit": self._settings.fragment_hydration_limit,
				"searches": search_diagnostics,
				"source_endpoints": self._source_endpoints(results),
				"attribution": {
					"required": True,
					"label": "Indian Kanoon",
					"url": self._public_base_url,
				},
			},
		)

	async def _search_raw(self, client: httpx.AsyncClient, query: str, *, request_id: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
		return await self._provider_request_raw(
			client,
			path="/search/",
			params={"formInput": query, "pagenum": 0, "maxcites": self._settings.search_max_cites},
			request_id=request_id,
		)

	async def _fragment_raw(
		self,
		client: httpx.AsyncClient,
		document_id: str,
		query: str,
		*,
		request_id: str,
	) -> tuple[dict[str, Any], list[dict[str, Any]]]:
		return await self._provider_request_raw(
			client,
			path=f"/docfragment/{document_id}/",
			params={"formInput": query},
			request_id=request_id,
			document_id=document_id,
		)

	async def _provider_request_raw(
		self,
		client: httpx.AsyncClient,
		*,
		path: str,
		params: dict[str, Any],
		request_id: str,
		document_id: str | None = None,
	) -> tuple[dict[str, Any], list[dict[str, Any]]]:
		last_error: LegalAuthorityProviderError | None = None
		retry_warnings: list[dict[str, Any]] = []
		for attempt in range(self._settings.max_retries + 1):
			try:
				response = await client.post(
					f"{self._base_url}{path}",
					headers={
						"Accept": "application/json",
						"Authorization": f"Token {self._settings.api_token}",
						"X-Correlation-Id": request_id,
					},
					params=params,
				)
				return self._json_or_error(response), retry_warnings
			except LegalAuthorityProviderError as exc:
				last_error = exc
				if not exc.retryable or attempt >= self._settings.max_retries:
					raise
				retry_warnings.append(self._warning(
					exc.code,
					exc.message,
					retryable=True,
					recovered=True,
					document_id=document_id,
				))
			except httpx.TimeoutException as exc:
				last_error = LegalAuthorityProviderError("PROVIDER_TIMEOUT", "Legal authority provider timed out", retryable=True)
				if attempt >= self._settings.max_retries:
					raise last_error from exc
				retry_warnings.append(self._warning(
					last_error.code,
					last_error.message,
					retryable=True,
					recovered=True,
					document_id=document_id,
				))
			except httpx.RequestError as exc:
				last_error = LegalAuthorityProviderError("PROVIDER_UNAVAILABLE", "Legal authority provider is unavailable", retryable=True)
				if attempt >= self._settings.max_retries:
					raise last_error from exc
				retry_warnings.append(self._warning(
					last_error.code,
					last_error.message,
					retryable=True,
					recovered=True,
					document_id=document_id,
				))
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

	def _normalize_result(self, raw: dict[str, Any], *, search_query: str, query_index: int, rank: int) -> dict[str, Any]:
		document_id = self._string(raw.get("tid") or raw.get("docid") or raw.get("id"))
		title = self._string(raw.get("title")) or "Untitled authority"
		headline_html = self._string(raw.get("headline"))
		headline_text = self._clean_text(headline_html)
		court = self._string(raw.get("docsource"))
		court_normalized = self._court_normalized(court)
		date = self._string(raw.get("publishdate") or raw.get("date"))
		citations = self._string_list(raw.get("cites"))
		num_cites = self._optional_int(raw.get("numcites"))
		num_cited_by = self._optional_int(raw.get("numcitedby"))
		docsize = self._optional_int(raw.get("docsize"))
		neutral_citation = self._neutral_citation([title, *citations, headline_text])
		relevance_score = self._relevance_score(
			query_index=query_index,
			rank=rank,
			court_level=court_normalized["level"],
			num_cited_by=num_cited_by,
			num_cites=num_cites,
			has_fragment=False,
		)
		document_id_or_unknown = document_id or "unknown"
		return {
			"provider": self.provider_name,
			"document_id": document_id_or_unknown,
			"provider_document_id": document_id_or_unknown,
			"title": title,
			"case_name": self._case_name(title),
			"headline": headline_text,
			"headline_text": headline_text,
			"court": court,
			"court_normalized": court_normalized,
			"date": date,
			"dates": {"published": date, "judgment": None},
			"citations": citations,
			"citation_refs": [{"text": citation, "type": self._citation_type(citation)} for citation in citations],
			"neutral_citation": neutral_citation,
			"url": f"{self._public_base_url}/doc/{document_id}/" if document_id else None,
			"api_url": f"{self._base_url}/doc/{document_id}/" if document_id else None,
			"score": relevance_score,
			"citation_metrics": {"cites_count": num_cites, "cited_by_count": num_cited_by},
			"document_metrics": {"docsize_chars": docsize},
			"search": {
				"query": search_query,
				"query_index": query_index,
				"rank": rank,
				"headline_text": headline_text,
				"provider_score": self._score(raw),
			},
			"fragments": [],
			"verification": {
				"search_accessed": True,
				"fragment_accessed": False,
				"full_document_accessed": False,
				"attribution_required": True,
				"attribution_label": "Indian Kanoon",
			},
			"authority_signal": {
				"relevance_score": relevance_score,
				"relevance_rank": None,
				"precedential_weight": self._precedential_weight(court_normalized["level"]),
				"confidence": self._authority_confidence(court_normalized["level"], bool(document_id), bool(headline_text)),
			},
			"provider_metadata": {
				"provider": self.provider_name,
				"raw_fields_present": sorted(str(key) for key in raw.keys()),
				"source_endpoints": ["search"],
			},
		}

	@staticmethod
	def _warning(
		code: str,
		message: str,
		*,
		retryable: bool = False,
		recovered: bool = False,
		document_id: str | None = None,
	) -> dict[str, Any]:
		warning = {"code": code, "message": message, "retryable": retryable}
		if recovered:
			warning["recovered"] = True
		if document_id:
			warning["document_id"] = document_id
		return warning

	@staticmethod
	def _string(value: Any) -> str | None:
		text = str(value or "").strip()
		return text or None

	@staticmethod
	def _string_list(value: Any) -> list[str]:
		if isinstance(value, list):
			return [str(item).strip() for item in value if str(item or "").strip()]
		if isinstance(value, str) and value.strip():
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

	def _apply_fragment(self, result: dict[str, Any], raw: dict[str, Any], *, query: str) -> None:
		fragments = self._fragments_from_raw(raw, query=query, document_id=str(result.get("document_id") or ""))
		if not fragments:
			return
		result["fragments"] = fragments
		result["verification"]["fragment_accessed"] = True
		endpoints = result["provider_metadata"].setdefault("source_endpoints", ["search"])
		if "docfragment" not in endpoints:
			endpoints.append("docfragment")
		result["authority_signal"]["relevance_score"] = self._relevance_score(
			query_index=int((result.get("search") or {}).get("query_index") or 0),
			rank=int((result.get("search") or {}).get("rank") or 1),
			court_level=str((result.get("court_normalized") or {}).get("level") or "unknown"),
			num_cited_by=(result.get("citation_metrics") or {}).get("cited_by_count"),
			num_cites=(result.get("citation_metrics") or {}).get("cites_count"),
			has_fragment=True,
		)
		result["score"] = result["authority_signal"]["relevance_score"]

	def _fragments_from_raw(self, raw: dict[str, Any], *, query: str, document_id: str) -> list[dict[str, Any]]:
		values: list[Any] = []
		for key in ("headline", "fragment", "text", "doc"):
			if raw.get(key):
				values.append(raw.get(key))
		raw_fragments = raw.get("fragments")
		if isinstance(raw_fragments, list):
			values.extend(raw_fragments)
		fragments: list[dict[str, Any]] = []
		for value in values:
			text = self._clean_text(value)
			if not text:
				continue
			fragments.append({
				"text": text[: self._settings.fragment_max_chars],
				"source": "docfragment",
				"query": query,
				"document_id": document_id,
			})
		return fragments[:3]

	def _ranked_results(self, results: list[dict[str, Any]]) -> list[dict[str, Any]]:
		ranked = sorted(
			results,
			key=lambda item: (
				float((item.get("authority_signal") or {}).get("relevance_score") or item.get("score") or 0),
				-int((item.get("search") or {}).get("query_index") or 0),
				-int((item.get("search") or {}).get("rank") or 999),
			),
			reverse=True,
		)
		for index, item in enumerate(ranked, start=1):
			item.setdefault("authority_signal", {})["relevance_rank"] = index
		return ranked

	def _search_diagnostics(self, raw: dict[str, Any], *, query: str, query_index: int) -> dict[str, Any]:
		data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
		return {
			"query": query,
			"query_index": query_index,
			"found": self._optional_int(data.get("found")) if isinstance(data, dict) else None,
			"encoded_form_input": self._string(data.get("encodedformInput")) if isinstance(data, dict) else None,
			"categories": self._categories(data.get("categories")) if isinstance(data, dict) else [],
			"result_count": len(self._raw_docs(raw)),
		}

	@staticmethod
	def _source_endpoints(results: list[dict[str, Any]]) -> list[str]:
		endpoints = ["search"]
		if any((item.get("verification") or {}).get("fragment_accessed") for item in results):
			endpoints.append("docfragment")
		return endpoints

	def _relevance_score(
		self,
		*,
		query_index: int,
		rank: int,
		court_level: str,
		num_cited_by: Any,
		num_cites: Any,
		has_fragment: bool,
	) -> float:
		rank_score = max(0.15, 0.72 - (rank - 1) * 0.07 - query_index * 0.1)
		court_boost = {
			"supreme_court": 0.12,
			"high_court": 0.08,
			"tribunal": 0.04,
			"district_court": 0.02,
			"statute": 0.03,
		}.get(court_level, 0.0)
		cited_by = self._optional_int(num_cited_by) or 0
		cites = self._optional_int(num_cites) or 0
		citation_boost = min(cited_by, 100) / 100 * 0.12 + min(cites, 50) / 50 * 0.04
		fragment_boost = 0.06 if has_fragment else 0.0
		return round(min(1.0, rank_score + court_boost + citation_boost + fragment_boost), 4)

	@staticmethod
	def _case_name(title: str) -> dict[str, str | None]:
		match = re.split(r"\s+(?:v\.?|vs\.?|versus)\s+", title, maxsplit=1, flags=re.IGNORECASE)
		if len(match) == 2:
			return {"raw": title, "petitioner": match[0].strip() or None, "respondent": match[1].strip() or None}
		return {"raw": title, "petitioner": None, "respondent": None}

	@staticmethod
	def _court_normalized(court: str | None) -> dict[str, str | None]:
		raw = court or ""
		text = raw.lower()
		if "supreme court" in text:
			level = "supreme_court"
		elif "high court" in text or re.search(r"\b[a-z ]+ hc\b", text):
			level = "high_court"
		elif "tribunal" in text or "itat" in text or "nclt" in text or "nclat" in text:
			level = "tribunal"
		elif "district" in text or "sessions" in text:
			level = "district_court"
		elif "act" in text or "law" in text or "statute" in text:
			level = "statute"
		else:
			level = "unknown"
		return {"raw": court, "level": level, "jurisdiction": "india"}

	@staticmethod
	def _precedential_weight(court_level: str) -> str:
		return {
			"supreme_court": "binding_national",
			"high_court": "binding_or_persuasive_by_jurisdiction",
			"tribunal": "specialized_persuasive",
			"district_court": "limited_persuasive",
			"statute": "statutory_source",
		}.get(court_level, "unknown")

	@staticmethod
	def _authority_confidence(court_level: str, has_document_id: bool, has_snippet: bool) -> float:
		confidence = 0.45
		if has_document_id:
			confidence += 0.2
		if has_snippet:
			confidence += 0.15
		if court_level != "unknown":
			confidence += 0.1
		return round(min(confidence, 0.95), 2)

	@staticmethod
	def _citation_type(citation: str) -> str:
		text = citation.upper()
		if re.search(r"\b20\d{2}\s+INSC\s+\d+\b|\b\d{4}:[A-Z]{2,10}:\d+\b", text):
			return "neutral"
		if any(marker in text for marker in ("SCC", "AIR", "SCR", "ALL LJ", "CRLJ", "BOMCR")):
			return "reporter"
		return "provider_citation"

	@classmethod
	def _neutral_citation(cls, values: list[str | None]) -> str | None:
		for value in values:
			if not value:
				continue
			match = re.search(r"\b20\d{2}\s+INSC\s+\d+\b|\b\d{4}:[A-Z]{2,10}:\d+\b", value, flags=re.IGNORECASE)
			if match:
				return match.group(0)
		return None

	@staticmethod
	def _optional_int(value: Any) -> int | None:
		try:
			return int(value)
		except (TypeError, ValueError):
			return None

	@staticmethod
	def _clean_text(value: Any) -> str | None:
		if value is None:
			return None
		text = unescape(str(value))
		text = re.sub(r"<[^>]+>", " ", text)
		text = re.sub(r"\s+", " ", text).strip()
		return text or None

	@staticmethod
	def _categories(value: Any) -> list[Any]:
		if isinstance(value, list):
			return value[:10]
		if isinstance(value, dict):
			return [{str(key): val} for key, val in list(value.items())[:10]]
		return []
