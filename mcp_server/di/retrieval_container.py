# mcp_server/di/providers.py
from typing import Generator
import boto3
from fastapi import Depends

from mcp_server.core.settings import settings
from shared_layer.aws.adapters.bedrock_adapter import BedrockEmbeddingAdapter
from shared_layer.aws.adapters.aoss_adapter import AOSSAdapter
from mcp_server.service.retrieval_service import RetrievalService
# providers.py (or wherever your DI lives)
from mcp_server.helpers.embedding import BedrockEmbedding, EmbeddingPort

def get_boto3_session() -> boto3.Session:
    # If you don’t use profiles (e.g., running in ECS/Lambda), you can remove profile_name
    return boto3.Session(profile_name=settings.aws_profile)

def get_bedrock_client(session: boto3.Session = Depends(get_boto3_session)):
    return session.client("bedrock-runtime", region_name=settings.aws_region)




def get_embedding_adapter(bedrock_client = Depends(get_bedrock_client)) -> EmbeddingPort:
    return BedrockEmbedding(
        bedrock_client=bedrock_client,
        region=settings.aws_region,
        model_id=settings.bedrock_model_id,
    )


def get_aoss_adapter() -> AOSSAdapter:
    cfg = {
        "aoss": {
            "endpoint": settings.aoss_endpoint,
            "index_name": settings.aoss_index_name,
        }
    }
    # Let the adapter lazily create its internal client if needed
    return AOSSAdapter(aoss_client=None, config=cfg)

def get_retrieval_service(
    embedding: BedrockEmbeddingAdapter = Depends(get_embedding_adapter),
    aoss: AOSSAdapter = Depends(get_aoss_adapter),
) -> RetrievalService:
    return RetrievalService(embedding_adapter=embedding, aoss_adapter=aoss)
