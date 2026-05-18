import pytest

from mcp_server.app import get_database_name, get_mongodb_uri
from mcp_server.bootstrap.database import get_business_database_name


def test_get_mongodb_uri_uses_local_default_only_for_local_profiles(monkeypatch):
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "local")

    assert get_mongodb_uri() == "mongodb://localhost:27017"


def test_get_mongodb_uri_fails_fast_for_strict_profiles(monkeypatch):
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "prod")

    with pytest.raises(RuntimeError, match="MONGODB_URI is required"):
        get_mongodb_uri()


def test_get_database_name_prefers_mcp_specific_database(monkeypatch):
    monkeypatch.setenv("MCP_MONGODB_DATABASE", "mcp-server")
    monkeypatch.setenv("MONGODB_DATABASE", "business-service")
    monkeypatch.setenv("BUSINESS_DATABASE", "business-service")

    assert get_database_name({"mongo": {"database": "configured-mcp"}}) == "mcp-server"


def test_get_database_name_ignores_generic_business_database(monkeypatch):
    monkeypatch.delenv("MCP_MONGODB_DATABASE", raising=False)
    monkeypatch.setenv("MONGODB_DATABASE", "business-service")
    monkeypatch.setenv("BUSINESS_DATABASE", "business-service")

    assert get_database_name({"mongo": {"database": "mcp-server"}}) == "mcp-server"


def test_get_business_database_name_uses_business_database(monkeypatch):
    monkeypatch.setenv("BUSINESS_DATABASE", "business-service")

    assert get_business_database_name() == "business-service"
