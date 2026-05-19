import pytest

from mcp_server.bootstrap.provider_guards import validate_provider_credentials
from mcp_server.config.settings import MCPServerSettings


def _settings(**overrides):
	data = {
		"server": {"environment": "production"},
		"llm": {
			"provider": "bedrock",
			"default_provider": "bedrock",
			"openai_api_key": "",
		},
		"retrieval": {"embedding": {"provider": "bedrock"}},
	}
	for section, values in overrides.items():
		if isinstance(values, dict):
			data.setdefault(section, {}).update(values)
		else:
			data[section] = values
	return MCPServerSettings.model_validate(data)


def test_provider_credentials_allows_local_openai_without_key():
	settings = _settings(
		server={"environment": "local"},
		llm={"provider": "openai", "default_provider": "openai", "openai_api_key": ""},
		retrieval={"embedding": {"provider": "openai"}},
	)

	validate_provider_credentials(settings)


def test_provider_credentials_requires_openai_key_for_strict_llm_provider():
	settings = _settings(llm={"provider": "openai", "default_provider": "openai", "openai_api_key": ""})

	with pytest.raises(RuntimeError, match="llm.provider can route to OpenAI"):
		validate_provider_credentials(settings)


def test_provider_credentials_requires_openai_key_for_strict_auto_provider():
	settings = _settings(llm={"provider": "auto", "default_provider": "bedrock", "openai_api_key": ""})

	with pytest.raises(RuntimeError, match="llm.provider can route to OpenAI"):
		validate_provider_credentials(settings)


def test_provider_credentials_requires_openai_key_for_strict_embedding_provider():
	settings = _settings(
		llm={"provider": "bedrock", "default_provider": "bedrock", "openai_api_key": ""},
		retrieval={"embedding": {"provider": "openai"}},
	)

	with pytest.raises(RuntimeError, match="retrieval.embedding.provider=openai"):
		validate_provider_credentials(settings)


def test_provider_credentials_allows_bedrock_only_strict_runtime_without_openai_key():
	settings = _settings(
		llm={"provider": "bedrock", "default_provider": "bedrock", "openai_api_key": ""},
		retrieval={"embedding": {"provider": "bedrock"}},
	)

	validate_provider_credentials(settings)


def test_provider_credentials_allows_openai_strict_runtime_with_key():
	settings = _settings(
		llm={"provider": "openai", "default_provider": "openai", "openai_api_key": "sk-test"},
		retrieval={"embedding": {"provider": "openai"}},
	)

	validate_provider_credentials(settings)
