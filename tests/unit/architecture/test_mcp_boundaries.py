from pathlib import Path


REPO_ROOT = next(parent for parent in Path(__file__).resolve().parents if (parent / "mcp_server").exists())


def test_removed_compatibility_modules_do_not_return():
	assert not (REPO_ROOT / "mcp_server/core").exists()
	assert not (REPO_ROOT / "mcp_server/catalog").exists()
	assert not (REPO_ROOT / "mcp_server/executor/llm_client.py").exists()
	assert not (REPO_ROOT / "mcp_server/executor/retrieval").exists()
	assert not (REPO_ROOT / "mcp_server/executor/handlers/core").exists()
	assert not (REPO_ROOT / "mcp_server/adapters/business_service/protocols.py").exists()
	assert not (REPO_ROOT / "mcp_server/executor/resolvers/client_resolver.py").exists()
	assert not (REPO_ROOT / "mcp_server/executor/resolvers/auto_document_resolver.py").exists()
	assert not (REPO_ROOT / "mcp_server/di/container_manager.py").exists()
	assert not (REPO_ROOT / "mcp_server/retrieval/embedding_runtime.py").exists()
	assert not (REPO_ROOT / "mcp_server/legal_authority").exists()
	assert not (REPO_ROOT / "mcp_server/retrieval/embeddings/openai_provider.py").exists()
	assert not (REPO_ROOT / "mcp_server/retrieval/embeddings/bedrock_provider.py").exists()
	assert not (REPO_ROOT / "mcp_server/tool_catalog/tool_catalog.py").exists()


def test_tool_catalog_facade_does_not_expose_raw_storage_handles():
	protocol_text = (REPO_ROOT / "mcp_server/tool_catalog/protocols.py").read_text()
	facade_text = (REPO_ROOT / "mcp_server/tool_catalog/facade.py").read_text()

	assert "def collection" not in protocol_text
	assert "self._collection" not in facade_text
	assert "db[\"tools\"]" not in facade_text


def test_fastmcp_runtime_services_stay_in_runtime_registry():
	catalog_text = (REPO_ROOT / "mcp_server/tool_catalog/facade.py").read_text()
	executor_text = (REPO_ROOT / "mcp_server/executor/tool_executor.py").read_text()
	registry_text = (REPO_ROOT / "mcp_server/bootstrap/runtime_registry.py").read_text()

	assert "_catalog_instance" not in catalog_text
	assert "def init_tool_catalog" not in catalog_text
	assert "_executor_instance" not in executor_text
	assert "def init_tool_executor" not in executor_text
	assert "def get_tool_catalog" in registry_text
	assert "def get_tool_executor" in registry_text


def test_runtime_code_does_not_import_removed_boundaries():
	for path in (REPO_ROOT / "mcp_server").rglob("*.py"):
		text = path.read_text()
		assert "mcp_server.core" not in text, str(path)
		assert "executor.llm_client" not in text, str(path)
		assert "mcp_server.executor.retrieval" not in text, str(path)
		assert "mcp_server.executor.handlers.core" not in text, str(path)
		assert "mcp_server.adapters.business_service.protocols" not in text, str(path)
		assert "ClientResolver" not in text, str(path)
		assert "AutoDocumentResolver" not in text, str(path)
		assert "auto_document_resolver" not in text, str(path)
		assert "container_manager" not in text, str(path)
		assert "mcp_server.legal_authority" not in text, str(path)


def test_document_handlers_and_resolvers_use_corpus_boundary():
	for folder in [
		REPO_ROOT / "mcp_server/executor/handlers",
		REPO_ROOT / "mcp_server/executor/resolvers",
		REPO_ROOT / "mcp_server/retrieval",
	]:
		for path in folder.rglob("*.py"):
			text = path.read_text()
			assert "_db" not in text, str(path)
			assert '_db["documents"]' not in text, str(path)
			assert '_db["document_chunks"]' not in text, str(path)
			assert "_corpus.documents" not in text, str(path)
			assert "_corpus.document_chunks" not in text, str(path)
			assert "BusinessServiceDocumentCorpus" not in text, str(path)
			assert "mcp_server.adapters.business_service" not in text, str(path)


def test_retrieval_runtime_does_not_select_vector_index_directly():
	for folder in [
		REPO_ROOT / "mcp_server/executor/resolvers",
		REPO_ROOT / "mcp_server/retrieval/document_search",
	]:
		for path in folder.rglob("*.py"):
			text = path.read_text()
			assert "VECTOR_INDEX_NAME" not in text, str(path)
			assert "vector_index_name" not in text, str(path)


def test_embedding_providers_use_typed_config_not_direct_env_reads():
	for folder in [
		REPO_ROOT / "mcp_server/retrieval/embeddings",
		REPO_ROOT / "mcp_server/adapters/embedding_providers",
	]:
		for path in folder.rglob("*.py"):
			text = path.read_text()
			assert "os.getenv" not in text, str(path)
			assert "os.environ" not in text, str(path)


def test_provider_specific_authority_code_lives_in_adapters():
	service_root = REPO_ROOT / "mcp_server/services/legal_authority"
	for path in service_root.rglob("*.py"):
		text = path.read_text()
		assert "httpx" not in text, str(path)
		assert "IndianKanoonAuthoritySettings" not in text, str(path)


def test_llm_provider_clients_use_typed_config_not_direct_env_reads():
	for path in (REPO_ROOT / "mcp_server/executor/llm").rglob("*.py"):
		text = path.read_text()
		assert "os.getenv" not in text, str(path)
		assert "os.environ" not in text, str(path)
