import pytest

from scripts.seed_tools import resolve_seed_database_name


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
