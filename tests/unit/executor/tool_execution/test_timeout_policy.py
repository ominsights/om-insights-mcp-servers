from mcp_server.executor.tool_execution.completion_logger import (
	SLOW_EXECUTION_ERROR_MS,
	SLOW_EXECUTION_WARNING_MS,
)
from mcp_server.executor.llm.constants import (
	LLM_SLOW_ERROR_MS,
	LLM_SLOW_WARNING_MS,
)
from mcp_server.executor.tool_execution.timeout_policy import ToolExecutionTimeoutPolicy
from mcp_server.models.tool import Tool


def _tool(*, timeout_class: str = "standard", input_contract: dict | None = None) -> Tool:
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
		timeout_class=timeout_class,
		input_contract=input_contract or {},
	)

def test_timeout_policy_uses_tool_timeout_class_and_falls_back_to_standard():
	policy = ToolExecutionTimeoutPolicy({"fast": 1, "standard": 7, "slow": 30})

	assert policy.timeout_for(_tool(timeout_class="fast")) == 1
	assert policy.timeout_for(_tool(timeout_class="unknown")) == 7

def test_slow_execution_thresholds_match_gateway_latency_budget():
	assert SLOW_EXECUTION_WARNING_MS == 25000
	assert SLOW_EXECUTION_ERROR_MS == 30000
	assert LLM_SLOW_WARNING_MS == 25000
	assert LLM_SLOW_ERROR_MS == 30000
