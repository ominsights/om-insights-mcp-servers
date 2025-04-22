# mcp_server/model/sales/summary_schema.py

from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import date

class DateRange(BaseModel):
    start_date: date = Field(..., description="Start date for the sales summary")
    end_date: date = Field(..., description="End date for the sales summary")

class SalesSummaryInput(BaseModel):
    business_id: str = Field(..., description="Unique ID of the SMB")
    region: Optional[str] = Field(None, description="Region or branch")
    date_range: DateRange = Field(..., description="Date range for the summary")

class SalesMetric(BaseModel):
    label: str
    value: float
    unit: Optional[str] = None

class SalesSummaryOutput(BaseModel):
    summary: str = Field(..., description="Natural language summary of sales performance")
    total_sales: float = Field(..., description="Total sales during this period")
    top_metrics: List[SalesMetric] = Field(..., description="Top metrics extracted")