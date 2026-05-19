"""Document corpus adapter wiring."""

from dependency_injector import containers, providers

from mcp_server.adapters.business_service.document_corpus import BusinessServiceDocumentCorpus


class CorpusContainer(containers.DeclarativeContainer):
	"""Read-only Business Service document corpus boundary."""

	business_db = providers.Dependency()
	mongo_settings = providers.Dependency()
	retrieval_settings = providers.Dependency()

	document_corpus = providers.Singleton(
		BusinessServiceDocumentCorpus,
		db=business_db,
		documents_collection=mongo_settings.provided.documents_collection,
		chunks_collection=mongo_settings.provided.document_chunks_collection,
		vector_index_name=retrieval_settings.provided.vector_index_name,
	)
