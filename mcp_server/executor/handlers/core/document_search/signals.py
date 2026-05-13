"""Intent signals for document search strategy selection."""

import re
from typing import List, Optional

# Words that signal the user wants an overview, not a targeted search.
# IMPORTANT: Only include words that STRONGLY indicate cross-document intent.
OVERVIEW_SIGNALS = {"all", "everything", "list", "overview", "every", "each", "documents", "docs", "files", "matters"}
SCOPED_OVERVIEW_ACTIONS = {"summarize", "summary", "overview", "explain", "describe"}
SCOPED_OVERVIEW_REFERENTS = {"all", "each", "every", "other", "them", "these", "those", "documents", "docs", "files"}


def is_overview_query(query: str) -> bool:
	"""Detect broad overview intent conservatively."""
	words = set(re.findall(r"\w+", query.lower()))
	overlap = words & OVERVIEW_SIGNALS
	if len(words) <= 5 and len(overlap) >= 2:
		return True
	if len(overlap) >= 3:
		return True
	return False


def is_scoped_multi_document_overview(query: str, document_ids: Optional[List[str]]) -> bool:
	"""Detect broad summary intent when the caller provided a trusted document list."""
	if not document_ids or len(document_ids) <= 1:
		return False
	words = set(re.findall(r"\w+", query.lower()))
	has_document_reference = bool(words & SCOPED_OVERVIEW_REFERENTS) or any(
		word.startswith("doc") for word in words
	)
	has_overview_action = bool(words & SCOPED_OVERVIEW_ACTIONS)
	has_plural_reference = bool(words & SCOPED_OVERVIEW_REFERENTS)
	return has_document_reference and (has_overview_action or has_plural_reference)
