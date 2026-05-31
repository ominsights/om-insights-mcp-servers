import pytest

from mcp_server.retrieval import document_search as document_search_module
from tests.unit.support.fakes.corpus import FakeEmbeddingProvider, RecordingDocumentCorpus


@pytest.fixture
def document_search_handler():
	def _factory(corpus=None):
		return document_search_module.DocumentSearchHandler(
			corpus=corpus or RecordingDocumentCorpus(),
			embedding_provider=FakeEmbeddingProvider(),
		)

	return _factory
