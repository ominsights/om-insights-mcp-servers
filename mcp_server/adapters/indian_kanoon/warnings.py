"""Warning helpers for Indian Kanoon provider responses."""

from __future__ import annotations

from typing import Any


def provider_warning(
	code: str,
	message: str,
	*,
	retryable: bool = False,
	recovered: bool = False,
	document_id: str | None = None,
) -> dict[str, Any]:
	"""Build a safe warning payload without provider secrets."""

	warning = {"code": code, "message": message, "retryable": retryable}
	if recovered:
		warning["recovered"] = True
	if document_id:
		warning["document_id"] = document_id
	return warning

