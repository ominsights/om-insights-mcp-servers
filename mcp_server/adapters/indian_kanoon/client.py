"""HTTP client for Indian Kanoon API calls."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx

from mcp_server.adapters.indian_kanoon.warnings import provider_warning
from mcp_server.config.settings import IndianKanoonAuthoritySettings
from mcp_server.services.legal_authority.models import LegalAuthorityProviderError


class IndianKanoonClient:
	"""Provider-specific transport, retry, and response error mapping."""

	def __init__(self, settings: IndianKanoonAuthoritySettings):
		self._settings = settings
		self._base_url = settings.base_url.rstrip("/")

	async def search_raw(
		self,
		client: httpx.AsyncClient,
		query: str,
		*,
		request_id: str,
	) -> tuple[dict[str, Any], list[dict[str, Any]]]:
		return await self._request_raw(
			client,
			path="/search/",
			params={"formInput": query, "pagenum": 0, "maxcites": self._settings.search_max_cites},
			request_id=request_id,
		)

	async def fragment_raw(
		self,
		client: httpx.AsyncClient,
		document_id: str,
		query: str,
		*,
		request_id: str,
	) -> tuple[dict[str, Any], list[dict[str, Any]]]:
		return await self._request_raw(
			client,
			path=f"/docfragment/{document_id}/",
			params={"formInput": query},
			request_id=request_id,
			document_id=document_id,
		)

	async def document_raw(
		self,
		client: httpx.AsyncClient,
		document_id: str,
		*,
		request_id: str,
	) -> tuple[dict[str, Any], list[dict[str, Any]]]:
		return await self._request_raw(
			client,
			path=f"/doc/{document_id}/",
			params={
				"maxcites": self._settings.document_max_cites,
				"maxcitedby": self._settings.document_max_cited_by,
			},
			request_id=request_id,
			document_id=document_id,
		)

	async def _request_raw(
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
				retry_warnings.append(provider_warning(
					exc.code,
					exc.message,
					retryable=True,
					recovered=True,
					document_id=document_id,
				))
			except httpx.TimeoutException as exc:
				last_error = LegalAuthorityProviderError(
					"PROVIDER_TIMEOUT",
					"Legal authority provider timed out",
					retryable=True,
				)
				if attempt >= self._settings.max_retries:
					raise last_error from exc
				retry_warnings.append(provider_warning(
					last_error.code,
					last_error.message,
					retryable=True,
					recovered=True,
					document_id=document_id,
				))
			except httpx.RequestError as exc:
				last_error = LegalAuthorityProviderError(
					"PROVIDER_UNAVAILABLE",
					"Legal authority provider is unavailable",
					retryable=True,
				)
				if attempt >= self._settings.max_retries:
					raise last_error from exc
				retry_warnings.append(provider_warning(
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

	@staticmethod
	def _json_or_error(response: httpx.Response) -> dict[str, Any]:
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
