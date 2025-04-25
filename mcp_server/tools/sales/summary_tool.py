# mcp_server/tools/sales/summary_tool.py

from fastapi import APIRouter
from mcp_server.model.sales.summary_schema import SalesSummaryInput, SalesSummaryOutput, SalesMetric

router = APIRouter()  # Important for MCP + OpenAPI

@router.post(
    "/sales/summary",
    tags=["tools"],
    response_model=SalesSummaryOutput,
    operation_id="get_sales_summary",
    summary="Generate AI-powered sales summary for a given date range"
)
async def get_sales_summary(data: SalesSummaryInput) -> SalesSummaryOutput:
    """
    Tool that returns a summary of sales over a date range for an SMB.
    """
    print(f"📥 SummaryTool called with: {data}")
    # �� Placeholder logic for generating sales summary (replace with service call)
    # 🧪 Dummy mock response (in real case, you'd call service)
    return SalesSummaryOutput(
        summary=f"Sales from {data.date_range.start_date} to {data.date_range.end_date} were excellent.",
        total_sales=123456.78,
        top_metrics=[
            SalesMetric(label="Top Product", value=34000.00, unit="INR"),
            SalesMetric(label="Repeat Customers", value=240),
        ]
    )