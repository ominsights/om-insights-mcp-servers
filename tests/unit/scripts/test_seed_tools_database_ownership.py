import pytest

from scripts.seed_tools import _normalize_tool, main, resolve_seed_database_name, validate_tool_catalog


def test_seed_tools_prefers_mcp_specific_database():
    assert resolve_seed_database_name({
        "MCP_MONGODB_DATABASE": "mcp-server",
        "MONGODB_DATABASE": "business-service",
        "BUSINESS_DATABASE": "business-service",
    }) == "mcp-server"


def test_seed_tools_rejects_business_service_database_from_generic_env():
    with pytest.raises(RuntimeError):
        resolve_seed_database_name({
            "MONGODB_DATABASE": "business-service",
            "BUSINESS_DATABASE": "business-service",
        })


def test_seed_tools_rejects_business_service_database_from_mcp_specific_env():
    with pytest.raises(RuntimeError):
        resolve_seed_database_name({
            "MCP_MONGODB_DATABASE": "business-service",
            "BUSINESS_DATABASE": "business-service",
        })


def test_seed_tools_allows_explicit_test_override_for_business_database():
    assert resolve_seed_database_name({
        "MCP_MONGODB_DATABASE": "business-service",
        "BUSINESS_DATABASE": "business-service",
        "ALLOW_MCP_SEED_BUSINESS_DATABASE_FOR_TESTS": "true",
    }) == "business-service"


def test_seed_tools_validate_only_checks_catalog_without_mongo(capsys):
    assert validate_tool_catalog()
    assert main(["--validate-only"]) == 0

    captured = capsys.readouterr()
    assert "Validated" in captured.out


def test_seed_tools_rejects_unsupported_timeout_class():
    tool = {
        "slug": "bad_timeout_tool",
        "name": "Bad Timeout Tool",
        "timeout_class": "medium",
        "input_schema": {"type": "object", "properties": {}},
        "implementation": {"type": "native", "handler": "document_search"},
    }

    with pytest.raises(ValueError, match="unsupported timeout_class"):
        _normalize_tool(tool)


def test_seed_tools_normalizes_timeout_class_case():
    tool = {
        "slug": "case_timeout_tool",
        "name": "Case Timeout Tool",
        "timeout_class": "SLOW",
        "input_schema": {"type": "object", "properties": {}},
        "implementation": {"type": "native", "handler": "document_search"},
    }

    assert _normalize_tool(tool)["timeout_class"] == "slow"


def test_seed_tools_rejects_document_texts_without_small_document_cap():
    tool = {
        "slug": "bad_full_text_project_tool",
        "name": "Bad Full Text Project Tool",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "document_ids": {"type": "array", "items": {"type": "string"}},
                "project_id": {"type": "string"},
            },
        },
        "implementation": {
            "type": "template",
            "prompt_template": "{query}\n{document_texts:}",
            "output_normalization": {"source_document_ids_from_input": ["document_ids"]},
        },
    }

    with pytest.raises(ValueError, match="document_ids.maxItems <= 3"):
        _normalize_tool(tool)


def test_seed_tools_allows_document_texts_for_small_explicit_document_lists():
    tool = {
        "slug": "small_full_text_tool",
        "name": "Small Full Text Tool",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "document_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "maxItems": 3,
                },
                "project_id": {"type": "string"},
            },
        },
        "implementation": {
            "type": "template",
            "prompt_template": "{query}\n{document_texts:}",
            "output_normalization": {"source_document_ids_from_input": ["document_ids"]},
        },
    }

    assert _normalize_tool(tool)["slug"] == "small_full_text_tool"


def test_seed_tools_rejects_document_texts_hydrated_from_project_scope():
    tool = {
        "slug": "bad_project_full_text_tool",
        "name": "Bad Project Full Text Tool",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "document_ids": {
                    "type": "array",
                    "items": {"type": "string"},
                    "maxItems": 3,
                },
                "project_id": {"type": "string"},
            },
        },
        "implementation": {
            "type": "template",
            "prompt_template": "{query}\n{document_texts:}",
            "output_normalization": {"source_document_ids_from_input": ["project_id"]},
        },
    }

    with pytest.raises(ValueError, match="must not hydrate document_texts from project_id"):
        _normalize_tool(tool)
