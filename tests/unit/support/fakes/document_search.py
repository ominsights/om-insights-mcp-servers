from mcp_server.retrieval import document_search as document_search_module
from tests.unit.support.fakes.corpus import FakeEmbeddingProvider, RecordingDocumentCorpus


def make_document_search_handler(corpus=None):
	return document_search_module.DocumentSearchHandler(
		corpus=corpus or RecordingDocumentCorpus(),
		embedding_provider=FakeEmbeddingProvider(),
	)
