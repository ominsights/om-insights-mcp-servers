from types import SimpleNamespace

import pytest

from mcp_server.api.internal_routes import invalidate_tool_catalog_cache


class FakeCatalog:
	def __init__(self):
		self.catalog_cache_invalidated=False

	async def invalidate_catalog_cache(self):
		self.catalog_cache_invalidated=True


@pytest.mark.asyncio
async def test_invalidate_tool_catalog_cache_clears_all_catalog_cache_layers(monkeypatch):
	catalog=FakeCatalog()
	monkeypatch.delenv("INTERNAL_SERVICE_API_KEY", raising=False)
	monkeypatch.setenv("ENVIRONMENT", "local")

	monkeypatch.setattr(
		"mcp_server.bootstrap.runtime_registry.get_tool_catalog",
		lambda: catalog,
	)

	response=await invalidate_tool_catalog_cache(
		SimpleNamespace(query_params={"business_id": "biz-123"})
	)

	assert response.status_code == 200
	assert catalog.catalog_cache_invalidated is True


@pytest.mark.asyncio
async def test_invalidate_tool_catalog_cache_requires_business_id(monkeypatch):
	monkeypatch.delenv("INTERNAL_SERVICE_API_KEY", raising=False)
	monkeypatch.setenv("ENVIRONMENT", "local")
	response=await invalidate_tool_catalog_cache(SimpleNamespace(query_params={}))

	assert response.status_code == 422


@pytest.mark.asyncio
async def test_invalidate_tool_catalog_cache_requires_internal_key_in_prod(monkeypatch):
	monkeypatch.delenv("INTERNAL_SERVICE_API_KEY", raising=False)
	monkeypatch.delenv("MCP_INTERNAL_SERVICE_API_KEY", raising=False)
	monkeypatch.setenv("ENVIRONMENT", "production")

	response=await invalidate_tool_catalog_cache(SimpleNamespace(query_params={"business_id": "biz-123"}))

	assert response.status_code == 503


@pytest.mark.asyncio
async def test_invalidate_tool_catalog_cache_rejects_wrong_internal_key(monkeypatch):
	monkeypatch.setenv("ENVIRONMENT", "production")
	monkeypatch.setenv("INTERNAL_SERVICE_API_KEY", "expected")

	response=await invalidate_tool_catalog_cache(
		SimpleNamespace(query_params={"business_id": "biz-123"}, headers={"x-internal-service-key": "wrong"})
	)

	assert response.status_code == 401


@pytest.mark.asyncio
async def test_invalidate_tool_catalog_cache_accepts_internal_key(monkeypatch):
	catalog=FakeCatalog()
	monkeypatch.setenv("ENVIRONMENT", "production")
	monkeypatch.setenv("INTERNAL_SERVICE_API_KEY", "expected")
	monkeypatch.setattr(
		"mcp_server.bootstrap.runtime_registry.get_tool_catalog",
		lambda: catalog,
	)

	response=await invalidate_tool_catalog_cache(
		SimpleNamespace(query_params={"business_id": "biz-123"}, headers={"x-internal-service-key": "expected"})
	)

	assert response.status_code == 200
	assert catalog.catalog_cache_invalidated is True
