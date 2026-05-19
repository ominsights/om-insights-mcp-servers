import pytest

from mcp_server.bootstrap.shutdown import shutdown_runtime_dependencies
from mcp_server.bootstrap.state import runtime_state


class _FakeEmbeddingProvider:
	def __init__(self):
		self.closed = False

	async def close(self):
		self.closed = True


class _FakeLLMClient:
	def __init__(self):
		self.closed = False

	async def close(self):
		self.closed = True


class _FakeRedis:
	def __init__(self):
		self.closed = False

	async def aclose(self):
		self.closed = True


class _FakeMongoClient:
	def __init__(self):
		self.closed = False

	def close(self):
		self.closed = True


@pytest.mark.asyncio
async def test_shutdown_closes_provider_clients_and_clears_runtime_state():
	provider = _FakeEmbeddingProvider()
	llm_client = _FakeLLMClient()
	redis = _FakeRedis()
	mongo = _FakeMongoClient()
	runtime_state.container = object()
	runtime_state.embedding_provider = provider
	runtime_state.llm_client = llm_client
	runtime_state.redis_client = redis
	runtime_state.db_client = mongo
	runtime_state.db = object()
	runtime_state.business_db = object()
	runtime_state.config = {"server": {"name": "test"}}
	runtime_state.settings = object()
	runtime_state.tool_catalog = object()
	runtime_state.tool_executor = object()

	await shutdown_runtime_dependencies()

	assert provider.closed is True
	assert llm_client.closed is True
	assert redis.closed is True
	assert mongo.closed is True
	assert runtime_state.container is None
	assert runtime_state.db_client is None
	assert runtime_state.redis_client is None
	assert runtime_state.embedding_provider is None
	assert runtime_state.llm_client is None
	assert runtime_state.tool_catalog is None
	assert runtime_state.tool_executor is None
