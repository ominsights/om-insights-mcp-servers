import pytest

from mcp_server.registry.tool_registry import ToolRegistry


class FakeRedis:
	def __init__(self):
		self.values={}
		self.deleted=[]
		self.setex_calls=[]

	async def get(self, key):
		return self.values.get(key)

	async def delete(self, key):
		self.deleted.append(key)
		self.values.pop(key, None)
		return 1

	async def setex(self, key, ttl, value):
		self.setex_calls.append((key, ttl, value))
		self.values[key]=value
		return True


@pytest.mark.asyncio
async def test_registry_memory_cache_observes_distributed_generation_change():
	redis=FakeRedis()
	registry=ToolRegistry(db=None, redis_client=redis)
	registry._cache.set("document_search", object())
	registry._seen_cache_generation="gen-1"
	redis.values["tools:generation"]="gen-2"

	await registry._sync_distributed_cache_generation()

	assert registry._seen_cache_generation == "gen-2"
	assert registry._cache.get("document_search") is None


@pytest.mark.asyncio
async def test_registry_async_invalidation_bumps_distributed_generation():
	redis=FakeRedis()
	registry=ToolRegistry(db=None, redis_client=redis)
	registry._cache.set("document_search", object())

	await registry.invalidate_cache_async()

	assert "tools:all" in redis.deleted
	assert "tools:generation" in redis.values
	assert registry._seen_cache_generation == redis.values["tools:generation"]
	assert registry._cache.get("document_search") is None
