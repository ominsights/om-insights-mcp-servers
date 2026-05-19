"""Golden behavior tests for AutoDocumentResolver heuristics.

These tests lock resolver intent and fallback behavior before splitting the
large resolver into smaller files. They avoid Mongo/network dependencies by
using a recording subclass with deterministic search hooks.
"""

from __future__ import annotations

from typing import Any, Optional, cast

import pytest

from mcp_server.exceptions import ResolverError
from mcp_server.executor.resolvers.auto_document_resolver import (
	AutoDocumentResolver,
	QueryIntent,
	classify_query_intent,
)


class _UnusedCorpus:
	pass


class _AliasCorpus:
	async def find_document_by_filename_patterns(
		self,
		*,
		business_id: str,
		patterns: list[str],
		projection: Optional[dict[str, int]] = None,
	) -> Optional[dict[str, Any]]:
		if business_id == "biz-1":
			return {"_id": "mongo-doc-2", "document_id": "doc-canonical-2", "filename": "case_file_02.pdf"}
		return None


class _FakeEmbeddingProvider:
	provider = "test"
	model = "test-embedding"
	dimensions = 2

	async def embed_text(self, _text):
		return [0.1, 0.2]

	def validate_runtime_contract(self):
		return None

	async def probe(self):
		return None

	async def close(self):
		return None


class RecordingAutoDocumentResolver(AutoDocumentResolver):
	def __init__(
		self,
		*,
		semantic_result: Optional[dict[str, Any]] = None,
		text_result: Optional[dict[str, Any]] = None,
		regex_result: Optional[dict[str, Any]] = None,
		alias_result: Optional[dict[str, Any]] = None,
	) -> None:
		super().__init__(corpus=cast(Any, _UnusedCorpus()), embedding_provider=_FakeEmbeddingProvider())
		self.semantic_result = semantic_result
		self.text_result = text_result
		self.regex_result = regex_result
		self.alias_result = alias_result
		self.calls: list[tuple[str, Any]] = []

	async def _direct_alias_lookup(self, query: str, business_id: str) -> Optional[dict[str, Any]]:
		self.calls.append(("alias", query))
		return self.alias_result

	async def _semantic_search(
		self,
		query: str,
		business_id: str,
		threshold: Optional[float] = None,
	) -> Optional[dict[str, Any]]:
		self.calls.append(("semantic", threshold))
		if self.semantic_result and self.semantic_result.get("score", 0) >= (threshold or 0):
			return self.semantic_result
		return None

	async def _text_search(self, query: str, business_id: str) -> Optional[dict[str, Any]]:
		self.calls.append(("text", query))
		return self.text_result

	async def _regex_search(self, query: str, business_id: str) -> Optional[dict[str, Any]]:
		self.calls.append(("regex", query))
		return self.regex_result

	async def _get_document_filename(self, document_id: str, business_id: str) -> Optional[str]:
		self.calls.append(("filename", document_id))
		return f"{document_id}.pdf"


def _context(**overrides: Any) -> dict[str, Any]:
	context = {
		"business_id": "biz-1",
		"tool_slug": "document_analyzer",
		"tool_schema_fields": ["query", "document_id"],
	}
	context.update(overrides)
	return context


@pytest.mark.parametrize(
	("query", "expected"),
	[
		("What documents do I have?", QueryIntent.BROAD),
		("Compare the contract with the annual report", QueryIntent.BROAD),
		("Explain report.pdf", QueryIntent.TARGETED),
		("Summarize this document", QueryIntent.TARGETED),
		("What are the risks?", QueryIntent.AMBIGUOUS),
	],
)
def test_classify_query_intent_golden(query: str, expected: QueryIntent) -> None:
	assert classify_query_intent(query) == expected


@pytest.mark.asyncio
async def test_document_search_tool_skips_auto_document_resolution() -> None:
	resolver = RecordingAutoDocumentResolver(semantic_result={"document_id": "doc-1", "score": 0.9})

	result = await resolver.resolve({"query": "Summarize this document"}, _context(tool_slug="document_search"))

	assert result == {"query": "Summarize this document"}
	assert resolver.calls == []


@pytest.mark.asyncio
async def test_existing_evidence_chunks_skip_resolution() -> None:
	resolver = RecordingAutoDocumentResolver(semantic_result={"document_id": "doc-1", "score": 0.9})

	result = await resolver.resolve(
		{"query": "Summarize this document", "evidence_chunks": [{"content": "already resolved"}]},
		_context(),
	)

	assert "document_id" not in result
	assert resolver.calls == []


@pytest.mark.asyncio
async def test_tool_without_document_id_schema_skips_resolution() -> None:
	resolver = RecordingAutoDocumentResolver(semantic_result={"document_id": "doc-1", "score": 0.9})

	result = await resolver.resolve(
		{"query": "Summarize this document"},
		_context(tool_schema_fields=["query"]),
	)

	assert "document_id" not in result
	assert resolver.calls == []


@pytest.mark.asyncio
async def test_broad_query_skips_resolution_and_records_intent() -> None:
	resolver = RecordingAutoDocumentResolver(semantic_result={"document_id": "doc-1", "score": 0.9})
	context = _context()

	result = await resolver.resolve({"query": "List all my uploaded documents"}, context)

	assert result == {"query": "List all my uploaded documents"}
	assert context["query_intent"] == QueryIntent.BROAD.value
	assert resolver.calls == []


@pytest.mark.asyncio
async def test_targeted_query_resolves_by_alias_before_search() -> None:
	resolver = RecordingAutoDocumentResolver(
		alias_result={"document_id": "doc-alias", "filename": "case_file_02.pdf", "score": 1.0},
		semantic_result={"document_id": "doc-semantic", "score": 0.9},
	)
	context = _context()

	result = await resolver.resolve({"query": "Explain case file 2"}, context)

	assert result["document_id"] == "doc-alias"
	assert context["auto_resolved_document"]["search_method"] == "alias"
	assert [call[0] for call in resolver.calls] == ["alias"]


@pytest.mark.asyncio
async def test_direct_alias_lookup_returns_canonical_document_id() -> None:
	resolver = AutoDocumentResolver(corpus=cast(Any, _AliasCorpus()), embedding_provider=_FakeEmbeddingProvider())

	result = await resolver._direct_alias_lookup("Explain case file 2", "biz-1")

	assert result is not None
	assert result["document_id"] == "doc-canonical-2"
	assert result["filename"] == "case_file_02.pdf"


@pytest.mark.asyncio
async def test_targeted_query_resolves_by_semantic_search() -> None:
	resolver = RecordingAutoDocumentResolver(semantic_result={"document_id": "doc-semantic", "score": 0.7})
	context = _context()

	result = await resolver.resolve({"query": "Summarize this document"}, context)

	assert result["document_id"] == "doc-semantic"
	assert context["auto_resolved_document"]["search_method"] == "semantic"
	assert [call[0] for call in resolver.calls] == ["alias", "semantic", "filename"]


@pytest.mark.asyncio
async def test_targeted_query_falls_back_to_text_then_stops() -> None:
	resolver = RecordingAutoDocumentResolver(text_result={"document_id": "doc-text", "score": 0.8})
	context = _context()

	result = await resolver.resolve({"query": "Summarize this document"}, context)

	assert result["document_id"] == "doc-text"
	assert context["auto_resolved_document"]["search_method"] == "text"
	assert [call[0] for call in resolver.calls] == ["alias", "semantic", "text", "filename"]


@pytest.mark.asyncio
async def test_targeted_query_falls_back_to_regex_after_text_miss() -> None:
	resolver = RecordingAutoDocumentResolver(regex_result={"document_id": "doc-regex", "score": 0.3})
	context = _context()

	result = await resolver.resolve({"query": "Summarize this document"}, context)

	assert result["document_id"] == "doc-regex"
	assert context["auto_resolved_document"]["search_method"] == "regex"
	assert [call[0] for call in resolver.calls] == ["alias", "semantic", "text", "regex", "filename"]


@pytest.mark.asyncio
async def test_targeted_query_raises_when_no_search_strategy_matches() -> None:
	resolver = RecordingAutoDocumentResolver()

	with pytest.raises(ResolverError):
		await resolver.resolve({"query": "Summarize this document"}, _context())


@pytest.mark.asyncio
async def test_ambiguous_query_uses_high_threshold_and_skips_low_confidence_match() -> None:
	resolver = RecordingAutoDocumentResolver(semantic_result={"document_id": "doc-low", "score": 0.7})
	context = _context()

	result = await resolver.resolve({"query": "What are the risks?"}, context)

	assert "document_id" not in result
	assert context["query_intent"] == QueryIntent.AMBIGUOUS.value
	assert [call[0] for call in resolver.calls] == ["alias", "semantic"]
	assert resolver.calls[1][1] == pytest.approx(0.78)


@pytest.mark.asyncio
async def test_ambiguous_query_resolves_only_when_semantic_confidence_is_high() -> None:
	resolver = RecordingAutoDocumentResolver(semantic_result={"document_id": "doc-high", "score": 0.91})
	context = _context()

	result = await resolver.resolve({"query": "What are the risks?"}, context)

	assert result["document_id"] == "doc-high"
	assert context["auto_resolved_document"]["search_method"] == "semantic"
	assert resolver.calls[1][1] == pytest.approx(0.78)


@pytest.mark.asyncio
async def test_missing_business_id_is_required_for_auto_document_resolution() -> None:
	resolver = RecordingAutoDocumentResolver()

	with pytest.raises(ResolverError) as exc_info:
		await resolver.resolve({"query": "Summarize this document"}, _context(business_id=None))

	assert exc_info.value.error_code == "MISSING_BUSINESS_ID"


@pytest.mark.asyncio
async def test_system_mode_does_not_bypass_business_scope_for_auto_resolution() -> None:
	resolver = RecordingAutoDocumentResolver()

	with pytest.raises(ResolverError) as exc_info:
		await resolver.resolve({"query": "Summarize this document"}, _context(business_id=None, system_mode=True))

	assert exc_info.value.error_code == "MISSING_BUSINESS_ID"
