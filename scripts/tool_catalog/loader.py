"""Load MCP tool definitions from data files."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path

CATALOG_DIR = Path(__file__).resolve().parent / "tools"


def load_tool_catalog(catalog_dir: Path | None = None) -> list[dict]:
	"""Load platform-managed tool definitions in deterministic filename order."""
	source_dir = catalog_dir or CATALOG_DIR
	tools: list[dict] = []
	for path in sorted(source_dir.glob("*.json")):
		with path.open("r", encoding="utf-8") as handle:
			tool = json.load(handle)
		if not isinstance(tool, dict):
			raise ValueError(f"Tool catalog file must contain one object: {path}")
		_validate_tool(tool, path)
		tools.append(deepcopy(tool))
	return tools


def _validate_tool(tool: dict, path: Path) -> None:
	required = ("_id", "name", "slug", "description", "version", "vertical", "category", "tier", "input_schema", "implementation")
	missing = [field for field in required if not tool.get(field)]
	if missing:
		raise ValueError(f"Tool catalog file {path} is missing required field(s): {', '.join(missing)}")
	if not isinstance(tool.get("input_schema"), dict):
		raise ValueError(f"Tool catalog file {path} has invalid input_schema")
	if not isinstance(tool.get("implementation"), dict):
		raise ValueError(f"Tool catalog file {path} has invalid implementation")
