from typing import Any

import pytest

from mcp_server.executor.tool_execution.execution_log_writer import ToolExecutionLogWriter
from mcp_server.models.execution_result import ExecutionResult
from mcp_server.models.tool import Tool


def _tool() -> Tool:
	return Tool(
		tool_id="tool_1",
		name="Test Tool",
		slug="test_tool",
		description="A test tool",
		short_description="Test",
		category="analysis",
		input_schema={"type": "object", "properties": {}},
		output_schema=None,
		implementation={"type": "native", "handler": "test_handler"},
		selection_hint=None,
		similar_tools_note=None,
		success_criteria=None,
		deprecation_message=None,
		business_id=None,
	)


class _ExecutionCollection:
	def __init__(self):
		self.inserted: list[dict[str, Any]] = []

	async def insert_one(self, doc: dict[str, Any]):
		self.inserted.append(doc)
		return None


class _DB:
	def __init__(self):
		self.executions = _ExecutionCollection()

	def __getitem__(self, name: str):
		assert name == "tool_executions"
		return self.executions


@pytest.mark.asyncio
async def test_execution_log_writer_persists_successful_execution_with_optional_fields():
	db = _DB()
	writer = ToolExecutionLogWriter(db)  # type: ignore[arg-type]
	result = ExecutionResult.success_result(
		{"response": "done"},
		latency_ms=42,
		tokens_used=11,
		model_used="test-model",
	)

	await writer.write(
		execution_id="exec_1",
		tool=_tool(),
		business_id="biz_1",
		user_id="user_1",
		input_data={"query": "sensitive user text", "limit": 5},
		result=result,
		query_id="query_1",
		session_id="session_1",
		trace_id="trace_1",
		idempotency_key="idem_1",
	)

	assert len(db.executions.inserted) == 1
	doc = db.executions.inserted[0]
	assert doc["execution_id"] == "exec_1"
	assert doc["success"] is True
	assert doc["latency_ms"] == 42
	assert doc["tokens_used"] == 11
	assert doc["model_used"] == "test-model"
	assert doc["error_type"] is None
	assert doc["input"]["limit"] == 5
	assert doc["input"]["query_length"] == len("sensitive user text")
	assert "query" not in doc["input"]
