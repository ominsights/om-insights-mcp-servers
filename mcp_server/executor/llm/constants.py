"""Shared constants and logger for MCP LLM clients."""

from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.llm-client")

# Performance thresholds for LLM calls.
# Synchronous request budgets treat 25s as latency risk and 30s as the gateway
# ceiling; warning-level logs below that range create noise for normal live
# model variance.
LLM_SLOW_WARNING_MS = 25000
LLM_SLOW_ERROR_MS = 30000
