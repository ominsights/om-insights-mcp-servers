from mcp_server.executor.tool_execution.completion_logger import (
	SLOW_EXECUTION_ERROR_MS,
	SLOW_EXECUTION_WARNING_MS,
)
from mcp_server.executor.llm.constants import (
	LLM_SLOW_ERROR_MS,
	LLM_SLOW_WARNING_MS,
)
from mcp_server.executor.tool_execution.execution_log_sanitizer import ToolExecutionLogSanitizer
from mcp_server.executor.tool_execution.input_normalization import apply_schema_defaults, strip_null_inputs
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


def test_strip_null_inputs_preserves_falsey_non_null_values():
	assert strip_null_inputs({"a": None, "b": "", "c": 0, "d": False}) == {"b": "", "c": 0, "d": False}
	assert strip_null_inputs(None) == {}


def test_apply_schema_defaults_fills_only_missing_top_level_values():
	schema = {
		"type": "object",
		"properties": {
			"mode": {"type": "string", "default": "qa"},
			"limit": {"type": "integer", "default": 10},
			"query": {"type": "string"},
		},
	}

	assert apply_schema_defaults({"query": "hello", "limit": 0}, schema) == {
		"query": "hello",
		"limit": 0,
		"mode": "qa",
	}


def test_timeout_policy_uses_tool_timeout_class_and_falls_back_to_standard():
	policy = ToolExecutionTimeoutPolicy({"fast": 1, "standard": 7, "slow": 30})

	assert policy.timeout_for(_tool(timeout_class="fast")) == 1
	assert policy.timeout_for(_tool(timeout_class="unknown")) == 7


def test_slow_execution_thresholds_match_gateway_latency_budget():
	assert SLOW_EXECUTION_WARNING_MS == 25000
	assert SLOW_EXECUTION_ERROR_MS == 30000
	assert LLM_SLOW_WARNING_MS == 25000
	assert LLM_SLOW_ERROR_MS == 30000


def test_log_sanitizer_hashes_raw_text_and_keeps_structural_metadata_only():
	sanitized = ToolExecutionLogSanitizer().sanitize_input(
		_tool(),
		{
			"query": "client secret terms",
			"document_id": "doc-sensitive",
			"limit": 5,
			"document_filenames": ["a.pdf", "b.pdf"],
		},
	)

	assert sanitized["limit"] == 5
	assert sanitized["query_length"] == len("client secret terms")
	assert sanitized["document_id_length"] == len("doc-sensitive")
	assert sanitized["document_filenames_count"] == 2
	assert "query" not in sanitized
	assert "document_id" not in sanitized


def test_log_sanitizer_records_artifact_context_without_raw_payload():
	tool = _tool(
		input_contract={
			"accepted_context": {
				"evidence_chunks": {
					"target_arg": "evidence",
				}
			}
		}
	)
	sanitized = ToolExecutionLogSanitizer().sanitize_input(
		tool,
		{
			"evidence": {"chunks": [{"text": "secret one"}, {"text": "secret two"}]},
			"_artifact_context_meta": {
				"evidence_chunks": {
					"artifact_id": "artifact-1",
					"schema_version": "evidence_chunks.v1",
					"producer_tool": "document_search",
					"truncated": True,
				}
			},
		},
	)

	artifact = sanitized["_artifact_context"]["evidence_chunks"]
	assert artifact["target_arg"] == "evidence"
	assert artifact["artifact_id"] == "artifact-1"
	assert artifact["item_count"] == 2
	assert artifact["truncated"] is True
	assert "evidence" not in sanitized
