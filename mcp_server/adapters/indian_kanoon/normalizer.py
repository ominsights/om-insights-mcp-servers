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
			"source_excerpt": headline_text,
			"source_excerpt_source": "search_headline" if headline_text else None,
			"fragments": [],
			"document_excerpt": None,
			"citation_graph": {"cites": [], "cited_by": []},
			"verification": {
				"search_accessed": True,
				"fragment_accessed": False,
				"full_document_accessed": False,
				"document_excerpt_available": False,
				"attribution_required": True,
				"attribution_label": "Indian Kanoon",
			},
			"authority_signal": {
				"relevance_score": score,
				"relevance_rank": None,
				"precedential_weight": precedential_weight(court_normalized["level"]),
				"confidence": authority_confidence(court_normalized["level"], bool(document_id), bool(headline_text)),
				"evidence_depth": "search_headline" if headline_text else "search_metadata",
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
		result["source_excerpt"] = fragments[0]["text"]
		result["source_excerpt_source"] = "docfragment"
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
		result["authority_signal"]["evidence_depth"] = "docfragment"

	def apply_document(self, result: dict[str, Any], raw: dict[str, Any], *, query: str) -> None:
		data = self._payload(raw)
		text = self._document_text(data)
		result["verification"]["full_document_accessed"] = True
		endpoints = result["provider_metadata"].setdefault("source_endpoints", ["search"])
		if "doc" not in endpoints:
			endpoints.append("doc")

		if title := self._string(data.get("title")):
			result["title"] = result.get("title") or title
		if court := self._string(data.get("docsource")):
			result["court"] = result.get("court") or court
			if not (result.get("court_normalized") or {}).get("raw"):
				result["court_normalized"] = self._court_normalized(court)
		if date := self._string(data.get("publishdate") or data.get("date")):
			result["date"] = result.get("date") or date
			result.setdefault("dates", {})["judgment"] = (result.get("dates") or {}).get("judgment") or date

		citation_graph = self._citation_graph(data)
		if citation_graph["cites"] or citation_graph["cited_by"]:
			result["citation_graph"] = citation_graph
			result["citation_metrics"]["document_cites_count"] = len(citation_graph["cites"])
			result["citation_metrics"]["document_cited_by_count"] = len(citation_graph["cited_by"])

		if not text:
			return

		excerpt = self._query_anchored_excerpt(text, query=query, max_chars=self._settings.document_excerpt_max_chars)
		if not excerpt["text"]:
			return
		result["document_excerpt"] = {
			"text": excerpt["text"],
			"source": "doc",
			"query": query,
			"document_id": str(result.get("document_id") or ""),
			"char_start": excerpt["char_start"],
			"char_end": excerpt["char_end"],
			"query_anchored": excerpt["query_anchored"],
			"anchor_terms": excerpt["anchor_terms"],
			"truncated": excerpt["truncated"],
			"max_chars": self._settings.document_excerpt_max_chars,
		}
		result["source_excerpt"] = excerpt["text"]
		result["source_excerpt_source"] = "doc"
		result["document_metrics"]["document_text_chars"] = len(text)
		result["document_metrics"]["document_excerpt_chars"] = len(excerpt["text"])
		result["verification"]["document_excerpt_available"] = True
		result["authority_signal"]["evidence_depth"] = "document_excerpt"
		result["authority_signal"]["confidence"] = round(
			min(float((result.get("authority_signal") or {}).get("confidence") or 0.0) + 0.08, 0.98),
			2,
		)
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
		data = self._payload(raw)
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
	def _payload(raw: dict[str, Any]) -> dict[str, Any]:
		data = raw.get("data") if isinstance(raw.get("data"), dict) else raw
		return data if isinstance(data, dict) else {}

	def _document_text(self, raw: dict[str, Any]) -> str | None:
		for key in ("doc", "text", "judgment", "content", "body"):
			text = self._clean_text(raw.get(key))
			if text:
				return text
		return None

	def _query_anchored_excerpt(self, text: str, *, query: str, max_chars: int) -> dict[str, Any]:
		clean_text = self._clean_text(text) or ""
		if not clean_text:
			return {
				"text": "",
				"char_start": 0,
				"char_end": 0,
				"query_anchored": False,
				"anchor_terms": [],
				"truncated": False,
			}
		anchor_at, anchor_terms = self._anchor(clean_text, query)
		if len(clean_text) <= max_chars:
			return {
				"text": clean_text,
				"char_start": 0,
				"char_end": len(clean_text),
				"query_anchored": bool(anchor_terms),
				"anchor_terms": anchor_terms,
				"truncated": False,
			}

		if anchor_at is None:
			start = 0
		else:
			start = max(0, anchor_at - max_chars // 3)
			if start + max_chars > len(clean_text):
				start = max(0, len(clean_text) - max_chars)
		end = min(len(clean_text), start + max_chars)
		start, end = self._trim_to_word_bounds(clean_text, start, end)
		excerpt = clean_text[start:end].strip()
		return {
			"text": excerpt,
			"char_start": start,
			"char_end": end,
			"query_anchored": bool(anchor_terms),
			"anchor_terms": anchor_terms,
			"truncated": len(excerpt) < len(clean_text),
		}

	def _anchor(self, text: str, query: str) -> tuple[int | None, list[str]]:
		for phrase in self._quoted_phrases(query):
			match = re.search(re.escape(phrase), text, flags=re.IGNORECASE)
			if match:
				return match.start(), [phrase]
		for term in self._query_terms(query):
			match = re.search(rf"\b{re.escape(term)}\b", text, flags=re.IGNORECASE)
			if match:
				return match.start(), [term]
		return None, []

	@staticmethod
	def _quoted_phrases(query: str) -> list[str]:
		return [item.strip() for item in re.findall(r'"([^"]{4,120})"', query or "") if item.strip()]

	@staticmethod
	def _query_terms(query: str) -> list[str]:
		skip = {
			"andd",
			"orr",
			"nott",
			"doctypes",
			"fromdate",
			"todate",
			"title",
			"cite",
			"author",
			"bench",
			"judgments",
			"highcourts",
			"supremecourt",
			"tribunals",
			"laws",
		}
		terms: list[str] = []
		for token in re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}", query or ""):
			lowered = token.lower()
			if lowered in skip or ":" in token:
				continue
			if lowered not in {item.lower() for item in terms}:
				terms.append(token)
		return terms[:8]

	@staticmethod
	def _trim_to_word_bounds(text: str, start: int, end: int) -> tuple[int, int]:
		if start > 0:
			next_space = text.find(" ", start)
			if 0 <= next_space < end:
				start = next_space + 1
		if end < len(text):
			prev_space = text.rfind(" ", start, end)
			if prev_space > start:
				end = prev_space
		return start, end

	def _citation_graph(self, raw: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
		return {
			"cites": self._citation_links(
				raw.get("citeList") or raw.get("cites") or raw.get("citations"),
				limit=self._settings.document_max_cites,
			),
			"cited_by": self._citation_links(
				raw.get("citedbyList") or raw.get("citedByList") or raw.get("cited_by"),
				limit=self._settings.document_max_cited_by,
			),
		}

	def _citation_links(self, value: Any, *, limit: int) -> list[dict[str, Any]]:
		if not isinstance(value, list) or limit <= 0:
			return []
		links: list[dict[str, Any]] = []
		for item in value[:limit]:
			if isinstance(item, dict):
				document_id = self._string(item.get("tid") or item.get("docid") or item.get("id"))
				title = self._clean_text(item.get("title") or item.get("doc") or item.get("name"))
				citation = self._string(item.get("citation") or item.get("cite") or item.get("citationText"))
			else:
				document_id = None
				title = self._clean_text(item)
				citation = None
			if not (document_id or title or citation):
				continue
			links.append({
				"document_id": document_id,
				"title": title,
				"citation": citation,
				"url": f"{self._public_base_url}/doc/{document_id}/" if document_id else None,
			})
		return links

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
		text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", text, flags=re.IGNORECASE | re.DOTALL)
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
