import asyncio
from typing import Any, Literal, cast

import pytest

from mcp_server.tool_catalog.protocols import ToolCatalogProtocol
from mcp_server.executor.protocols import ToolImplementationExecutorProtocol
from mcp_server.executor.tool_executor import ToolExecutor
from mcp_server.models.execution_result import ExecutionResult, ExecutionStatus
from mcp_server.models.tool import Tool


def _tool(
	*,
	side_effect: Literal["none", "read", "write", "external_read", "external_write"] = "read",
	timeout_class: str = "standard",
	input_schema: dict | None = None,
	implementation_type: str = "native",
) -> Tool:
	return Tool(
		tool_id="tool_1",
		name="Test Tool",
		slug="test_tool",
		description="A test tool",
		short_description="Test",
		category="analysis",
		input_schema=input_schema or {"type": "object", "properties": {}},
		output_schema=None,
		implementation=(
			{"type": "native", "handler": "test_handler"}
			if implementation_type == "native"
			else {
				"type": implementation_type,
				"endpoint": "https://example.invalid/tool",
				"method": "POST",
				"request_template": {},
				"response_map": {},
			}
		),
		selection_hint=None,
		similar_tools_note=None,
		success_criteria=None,
		deprecation_message=None,
		business_id=None,
		side_effect=side_effect,
		timeout_class=timeout_class,
	)


class _ExecutionsCollection:
	def __init__(self, *, duplicate: bool = False, fail_insert: bool = False):
		self.duplicate = duplicate
		self.fail_insert = fail_insert
		self.inserted = []

	async def find_one(self, query, projection=None):
		return {"_id": "existing"} if self.duplicate else None

	async def insert_one(self, doc):
		if self.fail_insert:
			raise RuntimeError("log sink unavailable")
		self.inserted.append(doc)
		return None


class _DB:
	def __init__(self, executions: _ExecutionsCollection):
		self.executions = executions

	def __getitem__(self, name):
		assert name == "tool_executions"
		return self.executions


class _Catalog:
	def __init__(self, tool: Tool):
		self.tool = tool

	async def get_tool(self, tool_slug, business_id=None):
		return self.tool


class _AnalyticsRecorder:
	def __init__(self):
		self.records = []

	async def record(self, **kwargs):
		self.records.append(kwargs)


class _SlowExecutor:
	async def execute(self, tool, context, input_data) -> ExecutionResult:
		await asyncio.sleep(0.05)
		return ExecutionResult.success_result({})


class _RecordingExecutor:
	def __init__(self):
		self.called = False

	async def execute(self, tool, context, input_data) -> ExecutionResult:
		self.called = True
		raise AssertionError("duplicate write should not execute")


class _CapturingExecutor:
	def __init__(self):
		self.input_data = None

	async def execute(self, tool, context, input_data) -> ExecutionResult:
		self.input_data = input_data
		return ExecutionResult.success_result({})


@pytest.mark.asyncio
async def test_tool_executor_enforces_timeout_class():
	executions = _ExecutionsCollection()
	db = _DB(executions)
	tool = _tool(timeout_class="fast")
	catalog = _Catalog(tool)
	analytics = _AnalyticsRecorder()

	executor = ToolExecutor(
		db=cast(Any, db),
		native_executor=cast(ToolImplementationExecutorProtocol, _SlowExecutor()),
		tool_catalog=cast(ToolCatalogProtocol, catalog),
		analytics_recorder=cast(Any, analytics),
		timeout_seconds_by_class={"fast": 0.001, "standard": 30, "slow": 60},
	)

	result = await executor.execute("test_tool", business_id="biz-1", input_data={})

	assert result.success is False
	assert result.status == ExecutionStatus.TIMEOUT
	assert result.error_code == "TOOL_EXECUTION_TIMEOUT"
	assert len(executions.inserted) == 1
	assert analytics.records[0]["success"] is False


@pytest.mark.asyncio
async def test_tool_executor_blocks_duplicate_write_with_idempotency_key():
	executions = _ExecutionsCollection(duplicate=True)
	db = _DB(executions)
	tool = _tool(side_effect="external_write")
	catalog = _Catalog(tool)
	impl = _RecordingExecutor()

	executor = ToolExecutor(
		db=cast(Any, db),
		native_executor=cast(ToolImplementationExecutorProtocol, impl),
		tool_catalog=cast(ToolCatalogProtocol, catalog),
		analytics_recorder=cast(Any, _AnalyticsRecorder()),
	)

	result = await executor.execute(
		"test_tool",
		business_id="biz-1",
		input_data={},
		idempotency_key="idem-1",
	)

	assert result.success is False
	assert result.error_code == "DUPLICATE_IDEMPOTENCY_KEY"
	assert impl.called is False
	assert executions.inserted == []


@pytest.mark.asyncio
async def test_tool_executor_does_not_block_read_tool_with_duplicate_idempotency_key():
	executions = _ExecutionsCollection(duplicate=True)
	db = _DB(executions)
	tool = _tool(side_effect="read")
	catalog = _Catalog(tool)
	impl = _CapturingExecutor()

	executor = ToolExecutor(
		db=cast(Any, db),
		native_executor=cast(ToolImplementationExecutorProtocol, impl),
		tool_catalog=cast(ToolCatalogProtocol, catalog),
		analytics_recorder=cast(Any, _AnalyticsRecorder()),
	)

	result = await executor.execute(
		"test_tool",
		business_id="biz-1",
		input_data={},
		idempotency_key="idem-1",
	)

	assert result.success is True
	assert impl.input_data == {}
	assert len(executions.inserted) == 1


@pytest.mark.asyncio
async def test_tool_executor_reports_unconfigured_external_executor():
	executions = _ExecutionsCollection()
	db = _DB(executions)
	tool = _tool(implementation_type="external")
	catalog = _Catalog(tool)

	executor = ToolExecutor(
		db=cast(Any, db),
		native_executor=cast(ToolImplementationExecutorProtocol, _CapturingExecutor()),
		tool_catalog=cast(ToolCatalogProtocol, catalog),
		analytics_recorder=cast(Any, _AnalyticsRecorder()),
	)

	result = await executor.execute("test_tool", business_id="biz-1", input_data={})

	assert result.success is False
	assert result.error_code == "EXECUTOR_NOT_CONFIGURED"
	assert executions.inserted[0]["success"] is False


@pytest.mark.asyncio
async def test_tool_executor_log_write_failure_does_not_hide_successful_execution():
	executions = _ExecutionsCollection(fail_insert=True)
	db = _DB(executions)
	tool = _tool()
	catalog = _Catalog(tool)
	analytics = _AnalyticsRecorder()
	impl = _CapturingExecutor()

	executor = ToolExecutor(
		db=cast(Any, db),
		native_executor=cast(ToolImplementationExecutorProtocol, impl),
		tool_catalog=cast(ToolCatalogProtocol, catalog),
		analytics_recorder=cast(Any, analytics),
	)

	result = await executor.execute("test_tool", business_id="biz-1", input_data={"query": "hello"})

	assert result.success is True
	assert impl.input_data == {"query": "hello"}
	assert analytics.records[0]["success"] is True


@pytest.mark.asyncio
async def test_tool_executor_applies_schema_defaults_before_execution():
	executions = _ExecutionsCollection()
	db = _DB(executions)
	tool = _tool(input_schema={
		"type": "object",
		"properties": {
			"query": {"type": "string"},
			"analysis_type": {"type": "string", "default": "qa"},
		},
	})
	catalog = _Catalog(tool)
	impl = _CapturingExecutor()

	executor = ToolExecutor(
		db=cast(Any, db),
		native_executor=cast(ToolImplementationExecutorProtocol, impl),
		tool_catalog=cast(ToolCatalogProtocol, catalog),
		analytics_recorder=cast(Any, _AnalyticsRecorder()),
	)

	result = await executor.execute("test_tool", business_id="biz-1", input_data={"query": "hello"})

	assert result.success is True
	assert impl.input_data == {"query": "hello", "analysis_type": "qa"}
	assert executions.inserted[0]["input"]["analysis_type"] == "qa"
