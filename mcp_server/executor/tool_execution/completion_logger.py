"""Completion and slow-path logging for tool executions."""

from __future__ import annotations

from typing import Optional

from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.tool-executor")

# Performance thresholds for alerting.
# These are intentionally generous for gpt-4.1 which takes 8-15s on complex tasks.
# Tune per tool type if needed: template tools can be inherently slower than
# native retrieval tools.
SLOW_EXECUTION_WARNING_MS = 8000
SLOW_EXECUTION_ERROR_MS = 25000


class ToolExecutionCompletionLogger:
	"""Log execution completion with performance alerting."""

	def log(
		self,
		*,
		tool_slug: str,
		business_id: Optional[str],
		execution_id: str,
		success: bool,
		latency_ms: int,
		tokens_used: int,
		impl_type: str,
	) -> None:
		log_data={
			"tool_slug": tool_slug,
			"business_id": business_id,
			"execution_id": execution_id,
			"success": success,
			"latency_ms": latency_ms,
			"tokens_used": tokens_used,
			"impl_type": impl_type,
		}

		if latency_ms >= SLOW_EXECUTION_ERROR_MS:
			logger.error("SLOW EXECUTION - Critical", alert_type="slow_execution_critical",
						 threshold_ms=SLOW_EXECUTION_ERROR_MS, **log_data)
		elif latency_ms >= SLOW_EXECUTION_WARNING_MS:
			logger.warning("SLOW EXECUTION - Warning", alert_type="slow_execution_warning",
						   threshold_ms=SLOW_EXECUTION_WARNING_MS, **log_data)
		else:
			logger.info("Tool execution complete", **log_data)
