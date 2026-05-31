import pytest

from mcp_server.models.tool import Tool
from mcp_server.tool_catalog.cache import ToolCatalogCacheCoordinator
from mcp_server.tool_catalog.facade import ToolCatalog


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


class FailingRedis(FakeRedis):
	async def get(self, key):
		raise RuntimeError("redis unavailable")

	async def setex(self, key, ttl, value):
		raise RuntimeError("redis unavailable")


class FakeToolCatalogRepository:
	def __init__(self, tools):
		self._tools=list(tools)

	async def load_all_tools(self):
		return self._tools

	async def find_tool(self, tool_id, business_id=None):
		for tool in self._tools:
			if tool.tool_id == tool_id or tool.slug == tool_id:
				return tool
		return None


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
	catalog=ToolCatalog(repository=FakeToolCatalogRepository([]), redis_client=redis)

	tools=await catalog.get_all_tools()

	assert [tool.slug for tool in tools] == ["document_search"]


@pytest.mark.asyncio
async def test_catalog_redis_failure_falls_back_to_repository():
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
	catalog=ToolCatalog(repository=FakeToolCatalogRepository([tool]), redis_client=FailingRedis())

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
	catalog=ToolCatalog(repository=FakeToolCatalogRepository([enabled_tool, disabled_tool]))

	enabled_only=await catalog.get_all_tools(enabled_only=True)
	including_disabled=await catalog.get_all_tools(enabled_only=False)

	assert [tool.slug for tool in enabled_only] == ["enabled"]
	assert sorted(tool.slug for tool in including_disabled) == ["disabled", "enabled"]
