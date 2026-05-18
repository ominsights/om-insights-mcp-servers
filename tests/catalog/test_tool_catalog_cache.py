import pytest

from mcp_server.models.tool import Tool
from mcp_server.catalog.cache import ToolCatalogCacheCoordinator
from mcp_server.catalog.tool_catalog import ToolCatalog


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


class FakeCursor:
	def __init__(self, docs):
		self._docs=list(docs)

	def __aiter__(self):
		self._iter=iter(self._docs)
		return self

	async def __anext__(self):
		try:
			return next(self._iter)
		except StopIteration as exc:
			raise StopAsyncIteration from exc


class FakeToolsCollection:
	def __init__(self, docs):
		self._docs=list(docs)

	def find(self, query):
		assert query == {}
		return FakeCursor(self._docs)


class FakeDb:
	def __init__(self, docs):
		self._collection=FakeToolsCollection(docs)

	def __getitem__(self, name):
		assert name == "tools"
		return self._collection


@pytest.mark.asyncio
async def test_catalog_memory_cache_observes_distributed_generation_change():
	redis=FakeRedis()
	cache=ToolCatalogCacheCoordinator(redis_client=redis)
	cache.set("document_search", object())
	redis.values["tools:generation"]="gen-2"

	await cache.sync_distributed_generation()

	assert cache.seen_cache_generation == "gen-2"
	assert cache.get("document_search") is None


@pytest.mark.asyncio
async def test_catalog_async_invalidation_bumps_distributed_generation():
	redis=FakeRedis()
	cache=ToolCatalogCacheCoordinator(redis_client=redis)
	cache.set("document_search", object())

	await cache.invalidate_all()

	assert "tools:all" in redis.deleted
	assert "tools:generation" in redis.values
	assert cache.seen_cache_generation == redis.values["tools:generation"]
	assert cache.get("document_search") is None


@pytest.mark.asyncio
async def test_catalog_reads_json_serialized_redis_tool_cache():
	redis=FakeRedis()
	tool=Tool(
		tool_id="tool_1",
		name="Document Search",
		slug="document_search",
		description="Search documents",
		short_description="Search",
		category="search",
		input_schema={"type": "object", "properties": {}},
		implementation={"type": "native", "handler": "document_search"},
	)
	import json

	redis.values["tools:all"]=json.dumps([tool.to_mongo_dict()], default=str)
	catalog=ToolCatalog(db=None, redis_client=redis)

	tools=await catalog.get_all_tools()

	assert [tool.slug for tool in tools] == ["document_search"]


@pytest.mark.asyncio
async def test_enabled_only_catalog_read_does_not_poison_disabled_inclusive_cache():
	enabled_tool=Tool(
		tool_id="tool_enabled",
		name="Enabled",
		slug="enabled",
		description="Enabled tool",
		short_description="Enabled",
		category="search",
		input_schema={"type": "object", "properties": {}},
		implementation={"type": "native", "handler": "enabled"},
		enabled=True,
	)
	disabled_tool=Tool(
		tool_id="tool_disabled",
		name="Disabled",
		slug="disabled",
		description="Disabled tool",
		short_description="Disabled",
		category="search",
		input_schema={"type": "object", "properties": {}},
		implementation={"type": "native", "handler": "disabled"},
		enabled=False,
	)
	catalog=ToolCatalog(db=FakeDb([enabled_tool.to_mongo_dict(), disabled_tool.to_mongo_dict()]))

	enabled_only=await catalog.get_all_tools(enabled_only=True)
	including_disabled=await catalog.get_all_tools(enabled_only=False)

	assert [tool.slug for tool in enabled_only] == ["enabled"]
	assert sorted(tool.slug for tool in including_disabled) == ["disabled", "enabled"]
