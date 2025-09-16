# mcp_server/model/retrieval/aoss.py
from typing import Any, Dict, List, Optional
from pydantic import BaseModel

class AOSSFilter(BaseModel):
    business_id: str
    doc_type: Optional[str] = None

class AOSSQueryInput(BaseModel):
    query: str
    top_k: int = 5
    filter: Optional[AOSSFilter] = None

class AOSSChunk(BaseModel):
    text: str
    score: float
    metadata: Dict[str, Any] = {}

class AOSSQueryOutput(BaseModel):
    # answer: Optional[str] = None   # if you later enable LLM generation
    sources: List[str]
    raw_chunks: List[AOSSChunk]
