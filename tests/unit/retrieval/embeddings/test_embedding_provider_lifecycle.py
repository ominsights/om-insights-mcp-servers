import pytest

from mcp_server.config.settings import EmbeddingSettings
from mcp_server.retrieval.embeddings.errors import EmbeddingProviderUnavailable
from mcp_server.adapters.embedding_providers.openai.provider import OpenAIEmbeddingProvider


class _FakeResponse:
	def __init__(self, status_code, payload):
		self.status_code = status_code
		self._payload = payload

	def json(self):
		return self._payload


class _FakeAsyncClient:
	def __init__(self, responses):
		self.responses = list(responses)
		self.posts = []
		self.closed = False

	async def post(self, url, *, json, headers):
		self.posts.append({"url": url, "json": json, "headers": headers})
		return self.responses.pop(0)

	async def aclose(self):
		self.closed = True


def _provider(settings, client):
	return OpenAIEmbeddingProvider(
		settings,
		api_key="test-key",
		client_factory=lambda **_kwargs: client,
	)


def test_embedding_contract_noops_when_required_values_absent():
	provider = _provider(EmbeddingSettings(dimensions=2), _FakeAsyncClient([]))

	provider.validate_runtime_contract()


def test_embedding_contract_rejects_provider_mismatch():
	provider = _provider(
		EmbeddingSettings(dimensions=2, required_provider="bedrock"),
		_FakeAsyncClient([]),
	)

	with pytest.raises(RuntimeError, match="provider required=bedrock actual=openai"):
		provider.validate_runtime_contract()


@pytest.mark.asyncio
async def test_openai_embedding_provider_retries_transient_failure_and_closes_client():
	client = _FakeAsyncClient([
		_FakeResponse(429, {"error": {"message": "rate limited"}}),
		_FakeResponse(200, {"data": [{"embedding": [0.1, 0.2]}]}),
	])
	provider = _provider(
		EmbeddingSettings(
			dimensions=2,
			max_retries=1,
			retry_base_delay_seconds=0,
			retry_jitter_seconds=0,
		),
		client,
	)

	vector = await provider.embed_text("payment terms")
	await provider.close()

	assert vector == [0.1, 0.2]
	assert len(client.posts) == 2
	assert client.posts[0]["json"] == {"model": "text-embedding-3-small", "input": "payment terms"}
	assert client.closed is True


@pytest.mark.asyncio
async def test_embedding_provider_opens_circuit_after_repeated_failure():
	provider = OpenAIEmbeddingProvider(
		EmbeddingSettings(dimensions=2, circuit_breaker_failure_threshold=1),
		api_key="",
	)

	with pytest.raises(Exception, match="OPENAI_API_KEY"):
		await provider.embed_text("payment terms")
	with pytest.raises(EmbeddingProviderUnavailable):
		await provider.embed_text("payment terms")


@pytest.mark.asyncio
async def test_embedding_provider_rejects_dimension_mismatch():
	client = _FakeAsyncClient([
		_FakeResponse(200, {"data": [{"embedding": [0.1]}]}),
	])
	provider = _provider(EmbeddingSettings(dimensions=2), client)

	with pytest.raises(Exception, match="Embedding dimension mismatch"):
		await provider.embed_text("payment terms")
