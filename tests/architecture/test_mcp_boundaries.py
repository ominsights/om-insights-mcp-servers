from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_removed_compatibility_modules_do_not_return():
	assert not (REPO_ROOT / "mcp_server/core").exists()
	assert not (REPO_ROOT / "mcp_server/executor/llm_client.py").exists()
	assert not (REPO_ROOT / "mcp_server/executor/retrieval").exists()
	assert not (REPO_ROOT / "mcp_server/executor/handlers/core").exists()
	assert not (REPO_ROOT / "mcp_server/adapters/business_service/protocols.py").exists()
	assert not (REPO_ROOT / "mcp_server/executor/resolvers/client_resolver.py").exists()
	assert not (REPO_ROOT / "mcp_server/di/container_manager.py").exists()


def test_runtime_code_does_not_import_removed_boundaries():
	for path in (REPO_ROOT / "mcp_server").rglob("*.py"):
		text = path.read_text()
		assert "mcp_server.core" not in text, str(path)
		assert "executor.llm_client" not in text, str(path)
		assert "mcp_server.executor.retrieval" not in text, str(path)
		assert "mcp_server.executor.handlers.core" not in text, str(path)
		assert "mcp_server.adapters.business_service.protocols" not in text, str(path)
		assert "ClientResolver" not in text, str(path)
		assert "container_manager" not in text, str(path)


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
			assert "BusinessServiceDocumentCorpus" not in text, str(path)
			assert "mcp_server.adapters.business_service" not in text, str(path)
