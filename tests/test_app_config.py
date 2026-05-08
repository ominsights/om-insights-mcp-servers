import pytest

from mcp_server.app import get_mongodb_uri


def test_get_mongodb_uri_uses_local_default_only_for_local_profiles(monkeypatch):
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "local")

    assert get_mongodb_uri() == "mongodb://localhost:27017"


def test_get_mongodb_uri_fails_fast_for_strict_profiles(monkeypatch):
    monkeypatch.delenv("MONGODB_URI", raising=False)
    monkeypatch.setenv("ENVIRONMENT", "prod")

    with pytest.raises(RuntimeError, match="MONGODB_URI is required"):
        get_mongodb_uri()
