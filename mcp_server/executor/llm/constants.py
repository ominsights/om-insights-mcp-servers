"""Shared constants and logger for MCP LLM clients."""

from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.llm-client")

# Performance thresholds for LLM calls.
# gpt-4.1 on complex legal/financial analysis regularly takes 8-15s.
# These thresholds avoid false alarms while catching real hangs.
LLM_SLOW_WARNING_MS = 12000
LLM_SLOW_ERROR_MS = 30000
