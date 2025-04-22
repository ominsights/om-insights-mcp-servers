# mcp_server/model/sales/compare_schema.py

from pydantic import BaseModel, Field
from typing import Optional
from datetime import date


class SalesComparisonInput(BaseModel):
    business_id: str = Field(..., description="Unique ID of the SMB")
    metric: str = Field(..., description="Sales metric to compare (e.g., revenue, quantity)")
    date_1: date = Field(..., description="First date to compare")
    date_2: date = Field(..., description="Second date to compare")
    region: Optional[str] = Field(None, description="Optional region or branch")

class SalesComparisonOutput(BaseModel):
    comparison_summary: str = Field(..., description="Natural language summary of the comparison")
    metric: str = Field(..., description="Compared metric")
    value_date_1: float = Field(..., description="Metric value on first date")
    value_date_2: float = Field(..., description="Metric value on second date")
    delta: float = Field(..., description="Difference between the two values")
    delta_percent: Optional[float] = Field(None, description="Optional percentage change")