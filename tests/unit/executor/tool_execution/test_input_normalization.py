from mcp_server.executor.tool_execution.input_normalization import apply_schema_defaults, strip_null_inputs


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
