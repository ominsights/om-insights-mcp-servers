from fastapi import APIRouter

from mcp_server.core.tool_registry import TOOL_TAGS
from mcp_server.model.sales.summary_schema import SalesSummaryInput, SalesSummaryOutput, SalesMetric

# Find the tool config for this method
tool_config = next(
    (tool for tool in TOOL_TAGS["sales"]["tools"] if tool["method_name"] == "get_sales_summary"),
    None
)

if not tool_config:
    raise ValueError("Tool configuration for 'get_sales_summary' not found in TOOL_TAGS")

router = APIRouter(
    prefix="/sales",  # This could also be dynamic if needed
    tags=["tools", "sales"]
)

@router.post(
    tool_config["endpoint"],  # dynamically use "/sales/summary"
    tags=["tools"],
    response_model=SalesSummaryOutput,
    operation_id=tool_config["method_name"],
    summary=tool_config.get("description", "AI-powered sales summary")
)
async def get_sales_summary(data: SalesSummaryInput) -> SalesSummaryOutput:
    """
    Tool that returns a summary of sales over a date range for an SMB.
    """
    print(f"📥 SummaryTool called with: {data}")
    # 🧪 Dummy logic for demo purposes
    return SalesSummaryOutput(
        summary=f"Sales from {data.date_range.start_date} to {data.date_range.end_date} were excellent.",
        total_sales=123456.78,
        top_metrics=[
            SalesMetric(label="Top Product", value=34000.00, unit="INR"),
            SalesMetric(label="Repeat Customers", value=240),
        ]
    )