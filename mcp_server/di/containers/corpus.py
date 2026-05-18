"""Document corpus adapter wiring."""

from dependency_injector import containers, providers

from mcp_server.adapters.business_service.document_corpus import BusinessServiceDocumentCorpus


class CorpusContainer(containers.DeclarativeContainer):
	"""Read-only Business Service document corpus boundary."""

	business_db = providers.Dependency()

	document_corpus = providers.Singleton(BusinessServiceDocumentCorpus, db=business_db)
