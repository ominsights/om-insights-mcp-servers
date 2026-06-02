"""
Seed Tools — Platform Tool Catalog
==================================

Seeds the MongoDB `tools` collection with platform-managed catalog tools. Tool
definitions live in scripts/tool_catalog/tools/*.json so catalog changes are
data diffs, not thousand-line Python edits.

Run: python -m scripts.seed_tools
Validate only: python -m scripts.seed_tools --validate-only
"""

import argparse
import asyncio
import os
import sys
from copy import deepcopy
from datetime import datetime, timezone
from typing import Sequence

from motor.motor_asyncio import AsyncIOMotorClient

from mcp_server.models.tool import Tool
from scripts.tool_catalog.loader import load_tool_catalog

# Default analytics for new tools
_DEFAULT_ANALYTICS = {
	"total_executions": 0,
	"executions_this_month": 0,
	"total_successes": 0,
	"total_latency_ms": 0,
	"last_executed_at": None,
}

_NOW = datetime.now(timezone.utc)
_INTRINSIC_REQUEST_CONTEXT = "request_context"
_DEFAULT_MCP_DATABASE = "mcp-server"
_DEFAULT_BUSINESS_DATABASE = "business-service"
_SUPPORTED_TIMEOUT_CLASSES = {"fast", "standard", "slow"}
_GENERIC_OUTPUT_SCHEMA = {
	"type": "object",
	"properties": {
		"success": {"type": "boolean"},
		"data": {"type": ["object", "array", "string", "number", "boolean", "null"]},
		"error": {"type": ["string", "null"]},
	},
	"additionalProperties": True,
}


def _truthy_env(value: str | None) -> bool:
	return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _redacted_mongo_uri(uri: str) -> str:
	if "@" not in uri:
		return uri
	scheme, _, rest = uri.partition("://")
	_, _, host = rest.rpartition("@")
	return f"{scheme}://***:***@{host}" if scheme and host else "mongodb://***"


def resolve_seed_database_name(environ: dict[str, str] | None = None) -> str:
	"""Resolve the MCP tool-catalog seed database with ownership protection."""
	env = environ or os.environ
	db_name = env.get("MCP_MONGODB_DATABASE") or env.get("MONGODB_DATABASE") or _DEFAULT_MCP_DATABASE
	business_db = env.get("BUSINESS_DATABASE") or _DEFAULT_BUSINESS_DATABASE

	if db_name == business_db and not _truthy_env(env.get("ALLOW_MCP_SEED_BUSINESS_DATABASE_FOR_TESTS")):
		raise RuntimeError(
			"Refusing to seed MCP tools into the Business Service database. "
			"Set MCP_MONGODB_DATABASE=mcp-server, or set "
			"ALLOW_MCP_SEED_BUSINESS_DATABASE_FOR_TESTS=true only for an intentional test."
		)
	return db_name


def _default_provides(tool: dict) -> list[str]:
	if tool.get("provides"):
		return list(tool["provides"])
	slug = tool.get("slug", "")
	artifact_type = f"{slug}_result"
	return [artifact_type]


def _default_requires(tool: dict) -> list[str]:
	if tool.get("requires"):
		return list(tool["requires"])
	return [_INTRINSIC_REQUEST_CONTEXT]


def _default_input_contract(tool: dict) -> dict:
	if tool.get("input_contract"):
		return deepcopy(tool["input_contract"])
	return {
		"accepted_context": {
			_INTRINSIC_REQUEST_CONTEXT: {
				"target_arg": "request_context",
				"required": False,
				"source": "request",
			}
		}
	}


def _default_output_artifacts(tool: dict) -> dict:
	artifacts = deepcopy(tool.get("output_artifacts") or {})
	for artifact_type in tool.get("provides") or []:
		artifacts.setdefault(
			artifact_type,
			{
				"source_path": "data",
				"promptable": artifact_type == "evidence_chunks",
				"cacheable": False,
			},
		)
	return artifacts


def _normalize_tool(tool: dict) -> dict:
	normalized = deepcopy(tool)
	implementation = normalized.get("implementation") or {}
	normalized["implementation_type"] = implementation.get("type", "native")
	normalized["output_schema"] = deepcopy(normalized.get("output_schema") or _GENERIC_OUTPUT_SCHEMA)
	normalized["provides"] = _default_provides(normalized)
	normalized["requires"] = _default_requires(normalized)
	normalized["input_contract"] = _default_input_contract(normalized)
	normalized["output_artifacts"] = _default_output_artifacts(normalized)
	normalized["timeout_class"] = str(normalized.get("timeout_class") or "standard").strip().lower()
	normalized.setdefault("side_effect", "read")
	normalized.setdefault("contract_role", "producer" if normalized.get("provides") else "consumer")
	normalized.setdefault("selection_visibility", "auto_selectable")
	normalized.setdefault("analytics", deepcopy(_DEFAULT_ANALYTICS))
	normalized.setdefault("created_at", _NOW)
	normalized.setdefault("updated_at", _NOW)
	normalized.setdefault("created_by", "system")
	_validate_tool_timeout_contract(normalized)
	_validate_tool_scope_contract(normalized)
	return normalized


def _validate_tool_timeout_contract(tool: dict) -> None:
	"""Reject seeded timeout classes that execution policy would silently downgrade."""
	timeout_class = str(tool.get("timeout_class") or "standard").strip().lower()
	if timeout_class not in _SUPPORTED_TIMEOUT_CLASSES:
		supported = ", ".join(sorted(_SUPPORTED_TIMEOUT_CLASSES))
		raise ValueError(
			f"Tool '{tool.get('slug')}' has unsupported timeout_class '{timeout_class}'. "
			f"Use one of: {supported}."
		)


def _validate_tool_scope_contract(tool: dict) -> None:
	"""Reject seeded tools that could full-text hydrate broad project scope."""
	implementation = tool.get("implementation") or {}
	prompt_template = str(implementation.get("prompt_template") or "")
	if "{document_texts" not in prompt_template:
		return
	properties = ((tool.get("input_schema") or {}).get("properties") or {})
	document_ids_schema = properties.get("document_ids") or {}
	max_items = document_ids_schema.get("maxItems")
	output_normalization = implementation.get("output_normalization") or {}
	full_text_input_sources = set(output_normalization.get("source_document_ids_from_input") or [])
	if max_items is None or int(max_items or 0) > 3:
		raise ValueError(
			f"Tool '{tool.get('slug')}' uses document_texts and must cap document_ids.maxItems <= 3. "
			"Project/matter-scale tools should use evidence_chunks instead of full document text."
		)
	if "project_id" in full_text_input_sources:
		raise ValueError(
			f"Tool '{tool.get('slug')}' must not hydrate document_texts from project_id. "
			"Project scope belongs on evidence_chunks provider calls."
		)


TOOLS: list[dict] = load_tool_catalog()


def validate_tool_catalog() -> list[dict]:
	"""Normalize and validate seed tools without connecting to MongoDB."""
	normalized_tools: list[dict] = []
	for tool in TOOLS:
		normalized = _normalize_tool(tool)
		Tool.from_mongo_dict(normalized)
		normalized_tools.append(normalized)
	return normalized_tools


async def seed_tools() -> None:
	"""Seed the MCP tool catalog into MongoDB."""
	mongo_uri = os.environ.get("MONGODB_URI", "mongodb://localhost:27017")
	db_name = resolve_seed_database_name()

	print(f"Connecting to MongoDB: {_redacted_mongo_uri(mongo_uri)}")
	print(f"Target database: {db_name}")

	client: AsyncIOMotorClient = AsyncIOMotorClient(mongo_uri)
	db = client[db_name]
	collection = db["tools"]

	# Normalize and upsert all tools
	normalized_tools = validate_tool_catalog()
	current_slugs: list[str] = []
	for normalized_tool in normalized_tools:
		normalized = deepcopy(normalized_tool)
		slug = normalized["slug"]
		current_slugs.append(slug)

		set_on_insert = {}
		for insert_only_key in ("_id", "analytics", "created_at", "created_by"):
			if insert_only_key in normalized:
				set_on_insert[insert_only_key] = normalized.pop(insert_only_key)

		result = await collection.update_one(
			{"slug": slug},
			{"$set": normalized, "$setOnInsert": set_on_insert},
			upsert=True,
		)
		action = "inserted" if result.upserted_id else "updated"
		print(f"  [{action}] {normalized['name']} ({slug})")

	# Additive by default. A seed file for one release/vertical must not erase
	# tools owned by other verticals or future catalog modules. Opt-in pruning
	# exists only for intentional local/test catalog resets.
	if _truthy_env(os.environ.get("PRUNE_MCP_SYSTEM_TOOLS")):
		delete_result = await collection.delete_many(
			{
				"slug": {"$nin": current_slugs},
				"created_by": "system",
			}
		)
		if delete_result.deleted_count > 0:
			print(f"  [cleaned] Removed {delete_result.deleted_count} stale system tool(s)")
	else:
		print("  [kept] Existing system tools outside this seed set were left untouched")

	# Create indexes
	print("\nCreating indexes...")
	await collection.create_index("slug", unique=True)
	await collection.create_index("vertical")
	await collection.create_index("tier")
	await collection.create_index("enabled")
	await collection.create_index("category")
	await collection.create_index([("vertical", 1), ("tier", 1), ("enabled", 1)])
	print("  [done] Indexes created")

	print(f"\nSeed complete: {len(TOOLS)} tools seeded into '{db_name}.tools'")
	client.close()


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
	parser = argparse.ArgumentParser(description="Seed MCP platform tool catalog into MongoDB.")
	parser.add_argument(
		"--validate-only",
		action="store_true",
		help="Validate tool seed files and contracts without connecting to MongoDB.",
	)
	return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
	args = parse_args(argv)
	if args.validate_only:
		validated = validate_tool_catalog()
		print(f"Validated {len(validated)} MCP tool seed definition(s)")
		return 0
	asyncio.run(seed_tools())
	return 0


if __name__ == "__main__":
	raise SystemExit(main(sys.argv[1:]))
