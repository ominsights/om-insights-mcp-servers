# mcp_server/tools/sales/compare_tool.py

from fastapi import APIRouter
from mcp_server.model.sales.compare_schema import (
    SalesComparisonInput,
    SalesComparisonOutput,
)

router = APIRouter(tags=["tools"])  # Required for MCP tool discoverability

@router.post(
    "/sales/compare",
    response_model=SalesComparisonOutput,
    operation_id="compare_sales_metrics",
    summary="Compare a sales metric between two dates"
)
async def compare_sales_metrics(data: SalesComparisonInput) -> SalesComparisonOutput:
    """
    Tool to compare a sales metric between two different dates.
    """

    print(f"📥 CompareTool called with: {data}")
    # �� Placeholder logic for comparing sales metrics (replace with service call)
    # 🔁 Dummy logic (replace with service call)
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