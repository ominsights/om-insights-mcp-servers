from types import SimpleNamespace

import pytest

from mcp_server.api.internal_routes import invalidate_tool_cache


class FakeRegistry:
	def __init__(self):
		self.async_invalidated=False
		self.sync_invalidated=False

	async def invalidate_cache_async(self):
		self.async_invalidated=True

	def invalidate_cache(self):
		self.sync_invalidated=True


@pytest.mark.asyncio
async def test_invalidate_tool_cache_clears_all_registry_cache_layers(monkeypatch):
	registry=FakeRegistry()
	monkeypatch.delenv("INTERNAL_SERVICE_API_KEY", raising=False)
	monkeypatch.setenv("ENVIRONMENT", "local")

	monkeypatch.setattr(
		"mcp_server.registry.tool_registry.get_tool_registry",
		lambda: registry,
	)

	response=await invalidate_tool_cache(
		SimpleNamespace(query_params={"business_id": "biz-123"})
	)

	assert response.status_code == 200
	assert registry.async_invalidated is True
	assert registry.sync_invalidated is False


@pytest.mark.asyncio
async def test_invalidate_tool_cache_requires_business_id(monkeypatch):
	monkeypatch.delenv("INTERNAL_SERVICE_API_KEY", raising=False)
	monkeypatch.setenv("ENVIRONMENT", "local")
	response=await invalidate_tool_cache(SimpleNamespace(query_params={}))

	assert response.status_code == 422


@pytest.mark.asyncio
async def test_invalidate_tool_cache_requires_internal_key_in_prod(monkeypatch):
	monkeypatch.delenv("INTERNAL_SERVICE_API_KEY", raising=False)
	monkeypatch.delenv("MCP_INTERNAL_SERVICE_API_KEY", raising=False)
	monkeypatch.setenv("ENVIRONMENT", "production")

	response=await invalidate_tool_cache(SimpleNamespace(query_params={"business_id": "biz-123"}))

	assert response.status_code == 503


@pytest.mark.asyncio
async def test_invalidate_tool_cache_rejects_wrong_internal_key(monkeypatch):
	monkeypatch.setenv("ENVIRONMENT", "production")
	monkeypatch.setenv("INTERNAL_SERVICE_API_KEY", "expected")

	response=await invalidate_tool_cache(
		SimpleNamespace(query_params={"business_id": "biz-123"}, headers={"x-internal-service-key": "wrong"})
	)

	assert response.status_code == 401


@pytest.mark.asyncio
async def test_invalidate_tool_cache_accepts_internal_key(monkeypatch):
	registry=FakeRegistry()
	monkeypatch.setenv("ENVIRONMENT", "production")
	monkeypatch.setenv("INTERNAL_SERVICE_API_KEY", "expected")
	monkeypatch.setattr(
		"mcp_server.registry.tool_registry.get_tool_registry",
		lambda: registry,
	)

	response=await invalidate_tool_cache(
		SimpleNamespace(query_params={"business_id": "biz-123"}, headers={"x-internal-service-key": "expected"})
	)

	assert response.status_code == 200
	assert registry.async_invalidated is True
