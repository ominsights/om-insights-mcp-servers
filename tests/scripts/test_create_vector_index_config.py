from scripts import create_vector_index


def test_openai_index_defaults_to_current_mcp_contract(monkeypatch):
	monkeypatch.delenv("EMBEDDING_PROVIDER", raising=False)
	monkeypatch.delenv("MCP_EMBEDDING_PROVIDER", raising=False)
	monkeypatch.delenv("EMBEDDING_DIMENSIONS", raising=False)
	monkeypatch.delenv("MCP_EMBEDDING_DIMENSIONS", raising=False)
	monkeypatch.delenv("VECTOR_INDEX_NAME", raising=False)
	monkeypatch.delenv("MCP_VECTOR_INDEX_NAME", raising=False)

	assert create_vector_index._embedding_provider() == "openai"
	assert create_vector_index._embedding_dimensions() == 1536
	assert create_vector_index._vector_index_name() == "vector_index"


def test_mcp_vector_index_env_overrides_default(monkeypatch):
	monkeypatch.setenv("MCP_VECTOR_INDEX_NAME", "custom_vector_index")

	assert create_vector_index._vector_index_name() == "custom_vector_index"


def test_bedrock_index_uses_bedrock_dimensions(monkeypatch):
	monkeypatch.setenv("EMBEDDING_PROVIDER", "bedrock")
	monkeypatch.delenv("EMBEDDING_DIMENSIONS", raising=False)

	assert create_vector_index._embedding_dimensions() == 1024


def test_explicit_dimensions_override_provider_default(monkeypatch):
	monkeypatch.setenv("EMBEDDING_PROVIDER", "bedrock")
	monkeypatch.setenv("EMBEDDING_DIMENSIONS", "512")

	assert create_vector_index._embedding_dimensions() == 512


def test_index_definition_includes_alignment_filter_fields():
	definition = create_vector_index._vector_index_definition(1024)

	vector_field = definition["fields"][0]
	filter_paths = {field["path"] for field in definition["fields"][1:]}
	assert vector_field["numDimensions"] == 1024
	assert {"business_id", "document_id", "embedding_provider", "embedding_model"} <= filter_paths
