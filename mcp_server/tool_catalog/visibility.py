"""Visibility and entitlement policy for data-defined tools."""

from __future__ import annotations

from typing import List, Optional

from mcp_server.models.tool import Tool


def visible_tools_for_business(
	tools: List[Tool],
	*,
	business_id: str,
	domain: str = "all",
	tier: str = "free",
	category: Optional[str] = None,
) -> List[Tool]:
	"""Return tools visible to one business/domain/tier/category request."""
	visible_tools = [tool for tool in tools if tool_visible_to_business(tool, business_id)]
	visible_tools = [
		tool for tool in visible_tools
		if getattr(tool, "selection_visibility", "auto_selectable") != "hidden"
	]

	domain_tools = [tool for tool in visible_tools if tool.vertical == "all" or tool.vertical == domain]
	allowed_tiers = _allowed_tiers(tier)
	tier_tools = [tool for tool in domain_tools if tool.tier in allowed_tiers]

	if category:
		tier_tools = [tool for tool in tier_tools if tool.category == category]

	tier_tools.sort(key=lambda tool: tool.display_order)
	return tier_tools


def filter_enabled(tools: List[Tool], enabled_only: bool) -> List[Tool]:
	"""Apply enabled filtering without mutating cache contents."""
	if not enabled_only:
		return tools
	return [tool for tool in tools if tool.enabled]


def tool_visible_to_business(tool: Tool, business_id: Optional[str]) -> bool:
	"""System tools are global; custom tools must match the current business."""
	owner = getattr(tool, "business_id", None)
	created_by = getattr(tool, "created_by", None)
	if created_by == "system":
		return True
	return bool(owner and business_id and owner == business_id)


def _allowed_tiers(tier: str) -> list[str]:
	tier_hierarchy = {
		"free": ["free"],
		"starter": ["free"],
		"pro": ["free", "pro"],
		"professional": ["free", "pro"],
		"enterprise": ["free", "pro", "enterprise"],
	}
	return tier_hierarchy.get(tier.lower(), ["free"])
