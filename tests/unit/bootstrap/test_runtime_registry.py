import pytest

from mcp_server.models.execution_result import ExecutionResult
from mcp_server.bootstrap.runtime_registry import (
	clear_runtime_services,
	get_tool_catalog,
	get_tool_executor,
	set_tool_catalog,
	set_tool_executor,
)


class _FakeCatalog:
	async def get_tools_for_business(self, business_id, domain="all", tier="free", category=None):
		return []

	async def get_tool(self, tool_id, business_id=None):
		return None

	async def get_all_tools(self, enabled_only=True):
		return []

	async def invalidate_catalog_cache(self):
		return None

	@property
	def collection(self):
		return object()


class _FakeExecutor:
	async def execute(self, tool_slug, business_id, input_data, user_id=None, query_id=None, session_id=None, **kwargs):
		return ExecutionResult.success_result({})


def test_runtime_registry_reports_missing_services():
	clear_runtime_services()

	with pytest.raises(RuntimeError, match="Tool catalog not initialized"):
		get_tool_catalog()
	with pytest.raises(RuntimeError, match="Tool executor not initialized"):
		get_tool_executor()


def test_runtime_registry_returns_current_services():
	clear_runtime_services()
	catalog = _FakeCatalog()
	executor = _FakeExecutor()

	set_tool_catalog(catalog)
	set_tool_executor(executor)

	assert get_tool_catalog() is catalog
	assert get_tool_executor() is executor

	clear_runtime_services()
