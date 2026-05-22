"""Provider-neutral authority ranking and signal helpers."""

from __future__ import annotations

from typing import Any


def relevance_score(
	*,
	query_index: int,
	rank: int,
	court_level: str,
	num_cited_by: Any,
	num_cites: Any,
	has_fragment: bool,
) -> float:
	"""Score a result using stable authority-quality signals."""

	rank_score = max(0.15, 0.72 - (rank - 1) * 0.07 - query_index * 0.1)
	court_boost = {
		"supreme_court": 0.12,
		"high_court": 0.08,
		"tribunal": 0.04,
		"district_court": 0.02,
		"statute": 0.03,
	}.get(court_level, 0.0)
	cited_by = _optional_int(num_cited_by) or 0
	cites = _optional_int(num_cites) or 0
	citation_boost = min(cited_by, 100) / 100 * 0.12 + min(cites, 50) / 50 * 0.04
	fragment_boost = 0.06 if has_fragment else 0.0
	return round(min(1.0, rank_score + court_boost + citation_boost + fragment_boost), 4)


def rank_authority_results(results: list[dict[str, Any]]) -> list[dict[str, Any]]:
	"""Sort authority results and stamp stable 1-based relevance ranks."""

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


def precedential_weight(court_level: str) -> str:
	"""Return a coarse authority weight label for downstream evidence consumers."""

	return {
		"supreme_court": "binding_national",
		"high_court": "binding_or_persuasive_by_jurisdiction",
		"tribunal": "specialized_persuasive",
		"district_court": "limited_persuasive",
		"statute": "statutory_source",
	}.get(court_level, "unknown")


def authority_confidence(court_level: str, has_document_id: bool, has_snippet: bool) -> float:
	"""Estimate confidence from result identity, text, and court metadata."""

	confidence = 0.45
	if has_document_id:
		confidence += 0.2
	if has_snippet:
		confidence += 0.15
	if court_level != "unknown":
		confidence += 0.1
	return round(min(confidence, 0.95), 2)


def _optional_int(value: Any) -> int | None:
	try:
		return int(value)
	except (TypeError, ValueError):
		return None

