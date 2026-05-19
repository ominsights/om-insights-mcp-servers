import pytest

from mcp_server.config import loader as config_loader
from mcp_server.retrieval import embedding_runtime


def clear_embedding_env(monkeypatch):
	monkeypatch.setattr(config_loader, "_loaded_config", {})
	for name in [
		"EMBEDDING_PROVIDER",
		"MCP_EMBEDDING_PROVIDER",
		"OPENAI_EMBEDDING_MODEL",
		"MCP_OPENAI_EMBEDDING_MODEL",
		"EMBEDDING_MODEL_ID",
		"MCP_EMBEDDING_MODEL",
		"EMBEDDING_DIMENSIONS",
		"MCP_EMBEDDING_DIMENSIONS",
		"REQUIRED_EMBEDDING_PROVIDER",
		"MCP_REQUIRED_EMBEDDING_PROVIDER",
		"REQUIRED_EMBEDDING_MODEL",
		"MCP_REQUIRED_EMBEDDING_MODEL",
		"REQUIRED_EMBEDDING_DIMENSIONS",
		"MCP_REQUIRED_EMBEDDING_DIMENSIONS",
	]:
		monkeypatch.delenv(name, raising=False)


def test_embedding_contract_noops_when_required_env_absent(monkeypatch):
	clear_embedding_env(monkeypatch)

	embedding_runtime.validate_embedding_runtime_contract()


def test_embedding_contract_passes_when_required_values_match(monkeypatch):
	clear_embedding_env(monkeypatch)
	monkeypatch.setenv("EMBEDDING_PROVIDER", "openai")
	monkeypatch.setenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
	monkeypatch.setenv("EMBEDDING_DIMENSIONS", "1536")
	monkeypatch.setenv("REQUIRED_EMBEDDING_PROVIDER", "openai")
	monkeypatch.setenv("REQUIRED_EMBEDDING_MODEL", "text-embedding-3-small")
	monkeypatch.setenv("REQUIRED_EMBEDDING_DIMENSIONS", "1536")

	embedding_runtime.validate_embedding_runtime_contract()


def test_embedding_contract_rejects_provider_mismatch(monkeypatch):
	clear_embedding_env(monkeypatch)
	monkeypatch.setenv("EMBEDDING_PROVIDER", "openai")
	monkeypatch.setenv("REQUIRED_EMBEDDING_PROVIDER", "bedrock")

	with pytest.raises(RuntimeError, match="provider required=bedrock actual=openai"):
		embedding_runtime.validate_embedding_runtime_contract()


def test_embedding_contract_rejects_model_mismatch(monkeypatch):
	clear_embedding_env(monkeypatch)
	monkeypatch.setenv("EMBEDDING_PROVIDER", "openai")
	monkeypatch.setenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
	monkeypatch.setenv("REQUIRED_EMBEDDING_MODEL", "text-embedding-3-large")

	with pytest.raises(RuntimeError, match="model required=text-embedding-3-large"):
		embedding_runtime.validate_embedding_runtime_contract()


def test_embedding_contract_rejects_dimension_mismatch(monkeypatch):
	clear_embedding_env(monkeypatch)
	monkeypatch.setenv("EMBEDDING_PROVIDER", "openai")
	monkeypatch.setenv("EMBEDDING_DIMENSIONS", "1536")
	monkeypatch.setenv("REQUIRED_EMBEDDING_DIMENSIONS", "1024")

	with pytest.raises(RuntimeError, match="dimensions required=1024 actual=1536"):
		embedding_runtime.validate_embedding_runtime_contract()
