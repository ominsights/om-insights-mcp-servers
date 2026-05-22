"""Normalize Indian Kanoon payloads into legal authority results."""

from __future__ import annotations

import re
from html import unescape
from typing import Any

from mcp_server.config.settings import IndianKanoonAuthoritySettings
from mcp_server.services.legal_authority.ranking import (
	authority_confidence,
	precedential_weight,
	relevance_score,
)


class IndianKanoonResultNormalizer:
	"""Provider payload parser for Indian Kanoon search and fragment responses."""

	def __init__(self, settings: IndianKanoonAuthoritySettings):
		self._settings = settings
		self._base_url = settings.base_url.rstrip("/")
		self._public_base_url = settings.public_base_url.rstrip("/")

	def raw_docs(self, raw: dict[str, Any]) -> list[dict[str, Any]]:
		data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
		docs = data.get("docs") if isinstance(data, dict) else None
		return [item for item in docs if isinstance(item, dict)] if isinstance(docs, list) else []

	def normalize_result(self, raw: dict[str, Any], *, search_query: str, query_index: int, rank: int) -> dict[str, Any]:
		document_id = self._string(raw.get("tid") or raw.get("docid") or raw.get("id"))
		title = self._string(raw.get("title")) or "Untitled authority"
		headline_text = self._clean_text(self._string(raw.get("headline")))
		court = self._string(raw.get("docsource"))
		court_normalized = self._court_normalized(court)
		date = self._string(raw.get("publishdate") or raw.get("date"))
		citations = self._string_list(raw.get("cites"))
		num_cites = self._optional_int(raw.get("numcites"))
		num_cited_by = self._optional_int(raw.get("numcitedby"))
		docsize = self._optional_int(raw.get("docsize"))
		score = relevance_score(
			query_index=query_index,
			rank=rank,
			court_level=court_normalized["level"],
			num_cited_by=num_cited_by,
			num_cites=num_cites,
			has_fragment=False,
		)
		document_id_or_unknown = document_id or "unknown"
		return {
			"provider": "indian_kanoon",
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
			"neutral_citation": self._neutral_citation([title, *citations, headline_text]),
			"url": f"{self._public_base_url}/doc/{document_id}/" if document_id else None,
			"api_url": f"{self._base_url}/doc/{document_id}/" if document_id else None,
			"score": score,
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
				"relevance_score": score,
				"relevance_rank": None,
				"precedential_weight": precedential_weight(court_normalized["level"]),
				"confidence": authority_confidence(court_normalized["level"], bool(document_id), bool(headline_text)),
			},
			"provider_metadata": {
				"provider": "indian_kanoon",
				"raw_fields_present": sorted(str(key) for key in raw.keys()),
				"source_endpoints": ["search"],
			},
		}

	def apply_fragment(self, result: dict[str, Any], raw: dict[str, Any], *, query: str) -> None:
		fragments = self._fragments_from_raw(raw, query=query, document_id=str(result.get("document_id") or ""))
		if not fragments:
			return
		result["fragments"] = fragments
		result["verification"]["fragment_accessed"] = True
		endpoints = result["provider_metadata"].setdefault("source_endpoints", ["search"])
		if "docfragment" not in endpoints:
			endpoints.append("docfragment")
		result["authority_signal"]["relevance_score"] = relevance_score(
			query_index=int((result.get("search") or {}).get("query_index") or 0),
			rank=int((result.get("search") or {}).get("rank") or 1),
			court_level=str((result.get("court_normalized") or {}).get("level") or "unknown"),
			num_cited_by=(result.get("citation_metrics") or {}).get("cited_by_count"),
			num_cites=(result.get("citation_metrics") or {}).get("cites_count"),
			has_fragment=True,
		)
		result["score"] = result["authority_signal"]["relevance_score"]

	def search_diagnostics(self, raw: dict[str, Any], *, query: str, query_index: int) -> dict[str, Any]:
		data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
		return {
			"query": query,
			"query_index": query_index,
			"found": self._optional_int(data.get("found")) if isinstance(data, dict) else None,
			"encoded_form_input": self._string(data.get("encodedformInput")) if isinstance(data, dict) else None,
			"categories": self._categories(data.get("categories")) if isinstance(data, dict) else [],
			"result_count": len(self.raw_docs(raw)),
		}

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

