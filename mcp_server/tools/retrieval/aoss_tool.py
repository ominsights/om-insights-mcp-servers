from fastapi import APIRouter, Depends



from mcp_server.di.retrieval_container import get_retrieval_service
from mcp_server.model.retrieval.aoss import AOSSQueryOutput, AOSSQueryInput
from mcp_server.service.retrieval_service import RetrievalService

router = APIRouter(prefix="/aoss", tags=["aoss"])

@router.post("/query", response_model=AOSSQueryOutput, description="Aoss Call")
async def query_aoss(
    payload: AOSSQueryInput,
    svc: RetrievalService = Depends(get_retrieval_service),
) -> AOSSQueryOutput:
    return await svc.query(payload)
