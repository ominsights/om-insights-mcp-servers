"""Tool analytics counter tests."""

from __future__ import annotations

import pytest

from mcp_server.models.tool import Tool, ToolAnalytics
from mcp_server.tool_catalog.analytics import ToolAnalyticsRecorder
from mcp_server.tool_catalog.repository import MongoToolCatalogRepository


class RecordingCollection:
	def __init__(self) -> None:
		self.updates: list[tuple[dict, dict]] = []

	async def update_one(self, query: dict, update: dict) -> None:
		self.updates.append((query, update))


class RecordingDb:
	def __init__(self, collection: RecordingCollection) -> None:
		self.collection = collection

	def __getitem__(self, name: str) -> RecordingCollection:
		assert name == "tools"
		return self.collection


def test_tool_analytics_derives_rates_from_raw_counters() -> None:
	analytics = ToolAnalytics(total_executions=4, total_successes=3, total_latency_ms=1000)

	assert analytics.success_rate == pytest.approx(0.75)
	assert analytics.avg_latency_ms == pytest.approx(250.0)


def test_tool_analytics_backfills_raw_counters_from_legacy_fields() -> None:
	analytics = ToolAnalytics(total_executions=4, success_rate=0.5, avg_latency_ms=125.0)

	assert analytics.total_successes == 2
	assert analytics.total_latency_ms == 500
	assert analytics.success_rate == pytest.approx(0.5)
	assert analytics.avg_latency_ms == pytest.approx(125.0)


def test_tool_mongo_serialization_omits_derived_analytics_fields() -> None:
	tool = Tool(
		tool_id="tool_test",
		name="Test",
		slug="test",
		description="Test",
		short_description="Test",
		category="analysis",
		input_schema={"type": "object"},
		implementation={"type": "native", "handler": "test"},
		analytics=ToolAnalytics(total_executions=2, total_successes=1, total_latency_ms=300),
	)

	analytics = tool.to_mongo_dict()["analytics"]

	assert analytics["total_executions"] == 2
	assert analytics["total_successes"] == 1
	assert analytics["total_latency_ms"] == 300
	assert "success_rate" not in analytics
	assert "avg_latency_ms" not in analytics


@pytest.mark.asyncio
async def test_tool_analytics_recorder_uses_single_atomic_counter_update() -> None:
	collection = RecordingCollection()
	recorder = ToolAnalyticsRecorder(MongoToolCatalogRepository(RecordingDb(collection)))

	await recorder.record("tool_test", success=False, latency_ms=123)

	assert len(collection.updates) == 1
	query, update = collection.updates[0]
	assert query == {"_id": "tool_test"}
	assert update["$inc"] == {
		"analytics.total_executions": 1,
		"analytics.executions_this_month": 1,
		"analytics.total_successes": 0,
		"analytics.total_latency_ms": 123,
	}
	assert "analytics.last_executed_at" in update["$set"]
	assert update["$unset"] == {"analytics.success_rate": "", "analytics.avg_latency_ms": ""}
