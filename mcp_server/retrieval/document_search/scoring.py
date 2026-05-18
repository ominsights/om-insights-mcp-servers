"""Formatting, lexical scoring, and scope filter helpers."""

import re
from typing import Any, Dict, List, Optional, Tuple

LEXICAL_STOP_WORDS = {
	"about", "after", "again", "against", "among", "around", "because", "before", "being",
	"between", "could", "every", "first", "found", "have", "into", "later", "need", "please", "regarding",
	"said", "should", "show", "tell", "than", "that", "their", "them", "then", "there", "these", "they",
	"this", "those", "what", "when", "where", "which", "while", "with", "would", "your",
}


def format_chunk(doc: Dict[str, Any], score: float, source: str) -> Dict[str, Any]:
	"""Format a chunk document into a search result."""
	return {
		"content": doc.get("content", ""),
		"filename": doc.get("document_filename", "unknown"),
		"document_id": doc.get("document_id", ""),
		"heading": doc.get("heading", ""),
		"page_number": doc.get("page_number"),
		"chunk_index": doc.get("chunk_index", 0),
		"score": round(score, 4),
		"source": source,
	}


def lexical_terms(query: str) -> Tuple[str, List[str]]:
	"""Return a normalized phrase + significant tokens for regex fallback."""
	phrase = query.strip().lower()
	tokens = []
	seen = set()
	for token in re.findall(r"[a-z0-9]+", phrase):
		if len(token) < 3 or token in LEXICAL_STOP_WORDS or token in seen:
			continue
		seen.add(token)
		tokens.append(token)
	return phrase, tokens[:10]


def lexical_score(doc: Dict[str, Any], phrase: str, tokens: List[str]) -> float:
	"""Score lexical matches conservatively so semantic hits still outrank them."""
	search_blob = " \n".join(str(doc.get(field, "") or "") for field in ("content", "document_filename", "heading")).lower()
	if not search_blob:
		return 0.0
	exact_phrase = bool(phrase and len(phrase) >= 4 and phrase in search_blob)
	token_overlap = sum(1 for token in tokens if token in search_blob)
	if not exact_phrase and token_overlap == 0:
		return 0.0
	base = 0.72 if exact_phrase else 0.28
	score = base + min(token_overlap * 0.08, 0.32)
	chunk_bonus = max(0.0, 0.04 - (doc.get("chunk_index", 0) * 0.002))
	return min(score + chunk_bonus, 0.96)


def optional_text(value: Any) -> Optional[str]:
	if value is None:
		return None
	text = str(value).strip()
	return text or None


def optional_text_list(value: Any) -> List[str]:
	if value is None:
		return []
	if isinstance(value, str):
		values = [value]
	else:
		try:
			values = list(value)
		except TypeError:
			values = [value]
	normalized = []
	seen = set()
	for item in values:
		text = optional_text(item)
		if text and text not in seen:
			seen.add(text)
			normalized.append(text)
	return normalized


def normalize_limit(value: Any, *, default: int = 10, minimum: int = 1, maximum: int = 25) -> int:
	"""Return a bounded result limit for retrieval fanout and response size."""
	try:
		limit = int(value)
	except (TypeError, ValueError):
		return default
	return max(minimum, min(limit, maximum))


def apply_document_scope(match_filter: Dict[str, Any], *, document_id: Optional[str] = None,
						 document_ids: Optional[List[str]] = None) -> None:
	if document_ids:
		match_filter["document_id"] = document_ids[0] if len(document_ids) == 1 else {"$in": document_ids}
	elif document_id:
		match_filter["document_id"] = document_id
