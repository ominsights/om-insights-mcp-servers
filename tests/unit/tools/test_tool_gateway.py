import pytest

import mcp_server.tools.tool_gateway as tool_gateway
from mcp_server.bootstrap.runtime_registry import clear_runtime_services, set_tool_catalog, set_tool_executor
from mcp_server.models.execution_result import ExecutionResult
from tests.unit.support.builders.tools import template_tool


pytestmark = pytest.mark.asyncio


class _FakeMCP:
	def __init__(self):
		self.tools = {}

	def tool(self):
		def _register(func):
			self.tools[func.__name__] = func
			return func

		return _register


class _FakeCatalog:
	def __init__(self, tools=None, tool_by_slug=None):
		self.tools = tools or []
		self.tool_by_slug = tool_by_slug or {tool.slug: tool for tool in self.tools}
		self.discovery_calls = []
		self.lookup_calls = []

	async def get_tools_for_business(self, business_id, domain="all", tier="free", category=None):
		self.discovery_calls.append(
			{"business_id": business_id, "domain": domain, "tier": tier, "category": category}
		)
		return self.tools

	async def get_tool(self, tool_id, business_id=None):
		self.lookup_calls.append({"tool_id": tool_id, "business_id": business_id})
		return self.tool_by_slug.get(tool_id)


class _FakeExecutor:
	def __init__(self, result=None, error=None):
		self.result = result or ExecutionResult.success_result({"answer": "done"}, latency_ms=12, tokens_used=7)
		self.error = error
		self.calls = []

	async def execute(self, **kwargs):
		self.calls.append(kwargs)
		if self.error:
			raise self.error
		return self.result


@pytest.fixture(autouse=True)
def reset_gateway_runtime():
	tool_gateway._gateway_registered = False
	clear_runtime_services()
	yield
	tool_gateway._gateway_registered = False
	clear_runtime_services()


async def _registered_gateway(catalog=None, executor=None):
	mcp = _FakeMCP()
	set_tool_catalog(catalog or _FakeCatalog())
	set_tool_executor(executor or _FakeExecutor())
	registered = await tool_gateway.register_tool_gateway(mcp, db=object())
	return mcp, registered


async def test_tool_gateway_registers_exactly_once():
	mcp, registered = await _registered_gateway()

	assert registered == 2
	assert set(mcp.tools) == {"get_available_tools", "execute_tool"}

	second_mcp = _FakeMCP()
	second_registered = await tool_gateway.register_tool_gateway(second_mcp, db=object())

	assert second_registered == 0
	assert second_mcp.tools == {}


async def test_tool_discovery_returns_ce_selection_metadata_and_context():
	tool = template_tool()
	tool.usage_examples = ["Summarize this agreement"]
	tool.selection_hint = "Use when a scoped document needs a summary"
	tool.similar_tools_note = "Unlike retrieval, this produces an answer"
	tool.provides = ["summary"]
	tool.requires = ["document_text"]
	tool.input_contract = {"document_ids": {"maxItems": 3}}
	tool.output_artifacts = {"summary": {"path": "$.summary"}}
	tool.output_schema = {"type": "object", "properties": {"summary": {"type": "string"}}}
	tool.timeout_class = "slow"
	tool.side_effect = "read"
	tool.contract_role = "producer"
	tool.selection_visibility = "auto_selectable"
	catalog = _FakeCatalog([tool])
	mcp, _ = await _registered_gateway(catalog=catalog)

	response = await mcp.tools["get_available_tools"](
		domain="legal",
		tier="pro",
		category="analysis",
		business_id="biz_123",
	)

	assert catalog.discovery_calls == [
		{"business_id": "biz_123", "domain": "legal", "tier": "pro", "category": "analysis"}
	]
	assert response["count"] == 1
	assert response["context"] == {"domain": "legal", "tier": "pro", "category": "analysis"}
	definition = response["tools"][0]
	assert definition["name"] == tool.slug
	assert definition["input_schema"] == tool.input_schema
	assert definition["output_schema"] == tool.output_schema
	assert definition["input_contract"] == tool.input_contract
	assert definition["provides"] == ["summary"]
	assert definition["requires"] == ["document_text"]
	assert definition["timeout_class"] == "slow"
	assert definition["side_effect"] == "read"
	assert definition["contract_role"] == "producer"
	assert definition["selection_visibility"] == "auto_selectable"
	assert definition["usage_examples"] == ["Summarize this agreement"]
	assert definition["selection_hint"] == "Use when a scoped document needs a summary"
	assert definition["similar_tools_note"] == "Unlike retrieval, this produces an answer"


@pytest.mark.parametrize(
	"mutate_tool,domain,tier,error_code",
	[
		(lambda tool: setattr(tool, "enabled", False), "legal", "pro", "TOOL_DISABLED"),
		(lambda tool: setattr(tool, "tier", "enterprise"), "legal", "free", "UPGRADE_REQUIRED"),
		(lambda tool: setattr(tool, "vertical", "ca"), "legal", "pro", "DOMAIN_MISMATCH"),
	],
)
async def test_tool_execution_gateway_enforces_access_before_executor(mutate_tool, domain, tier, error_code):
	tool = template_tool()
	mutate_tool(tool)
	executor = _FakeExecutor()
	mcp, _ = await _registered_gateway(catalog=_FakeCatalog([tool]), executor=executor)

	response = await mcp.tools["execute_tool"](
		tool_name=tool.slug,
		arguments={"query": "draft issues"},
		domain=domain,
		tier=tier,
		business_id="biz_123",
	)

	assert response["success"] is False
	assert response["error_code"] == error_code
	assert executor.calls == []


async def test_tool_execution_gateway_returns_not_found_without_executor_call():
	executor = _FakeExecutor()
	mcp, _ = await _registered_gateway(catalog=_FakeCatalog(), executor=executor)

	response = await mcp.tools["execute_tool"](
		tool_name="missing_tool",
		arguments={},
		domain="legal",
		tier="pro",
		business_id="biz_123",
	)

	assert response == {
		"success": False,
		"error": "Tool not found: missing_tool",
		"error_code": "TOOL_NOT_FOUND",
	}
	assert executor.calls == []


async def test_tool_execution_gateway_passes_runtime_context_to_executor():
	tool = template_tool()
	executor = _FakeExecutor(ExecutionResult.success_result({"answer": "ready"}, latency_ms=25, tokens_used=11))
	mcp, _ = await _registered_gateway(catalog=_FakeCatalog([tool]), executor=executor)

	response = await mcp.tools["execute_tool"](
		tool_name=tool.slug,
		arguments={"query": "summarize"},
		domain="legal",
		tier="pro",
		business_id="biz_123",
		session_id="session_1",
		query_id="query_1",
		trace_id="trace_1",
		idempotency_key="idem_1",
	)

	assert response == {
		"success": True,
		"data": {"answer": "ready"},
		"error": None,
		"error_code": None,
		"latency_ms": 25,
		"tokens_used": 11,
	}
	assert executor.calls == [
		{
			"tool_slug": tool.slug,
			"business_id": "biz_123",
			"input_data": {"query": "summarize"},
			"query_id": "query_1",
			"session_id": "session_1",
			"domain": "legal",
			"trace_id": "trace_1",
			"idempotency_key": "idem_1",
		}
	]


async def test_tool_execution_gateway_maps_executor_exception_to_failure_contract():
	tool = template_tool()
	mcp, _ = await _registered_gateway(
		catalog=_FakeCatalog([tool]),
		executor=_FakeExecutor(error=RuntimeError("executor exploded")),
	)

	response = await mcp.tools["execute_tool"](
		tool_name=tool.slug,
		arguments={"query": "summarize"},
		domain="legal",
		tier="pro",
		business_id="biz_123",
	)

	assert response == {
		"success": False,
		"error": "executor exploded",
		"error_code": "EXECUTION_ERROR",
	}
