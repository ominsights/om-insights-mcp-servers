from fastapi import APIRouter

from mcp_server.core.tool_registry import TOOL_TAGS
from mcp_server.model.sales.compare_schema import (
    SalesComparisonInput,
    SalesComparisonOutput,
)

# ✅ Find tool config dynamically
tool_config = next(
    (tool for tool in TOOL_TAGS["sales"]["tools"] if tool["method_name"] == "compare_sales_metrics"),
    None
)
if not tool_config:
    raise ValueError("Tool configuration for 'compare_sales_metrics' not found in TOOL_TAGS")

router = APIRouter(prefix="/sales")  # No tags here!

@router.post(
    tool_config["endpoint"],  # "/compare"
    tags=tool_config["tags"],  # ['sales', 'summary'] or whatever is in your registry
    response_model=SalesComparisonOutput,
    operation_id=tool_config["method_name"],
    summary=tool_config.get("description", "Compare sales metrics")
)
async def compare_sales_metrics(data: SalesComparisonInput) -> SalesComparisonOutput:
    """
    Tool to compare a sales metric between two different dates.
    """
    print(f"📥 CompareTool called with: {data}")
    # 🧪 Dummy comparison logic (replace with actual service call)
    value_1 = 15000.0
    value_2 = 18000.0
    delta = value_2 - value_1
    delta_percent = (delta / value_1) * 100 if value_1 != 0 else None

    return SalesComparisonOutput(
        comparison_summary=f"{data.metric.capitalize()} increased from {value_1} on {data.date_1} to {value_2} on {data.date_2}.",
        metric=data.metric,
        value_date_1=value_1,
        value_date_2=value_2,
        delta=delta,
        delta_percent=delta_percent
    )
