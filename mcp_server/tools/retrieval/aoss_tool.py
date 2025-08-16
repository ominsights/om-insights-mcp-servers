from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import os
import boto3

from transformers import AutoTokenizer
from shared_layer.aws.adapters.bedrock_adapter import BedrockEmbeddingAdapter
from shared_layer.aws.adapters.aoss_adapter import AOSSAdapter  # Assume you have this

# ----------- Schema -----------

class AOSSFilter(BaseModel):
    business_id: str
    doc_type: Optional[str] = None

class AOSSQueryInput(BaseModel):
    query: str
    top_k: int = 5
    filters: AOSSFilter

class AOSSChunk(BaseModel):
    text: str
    score: float
    metadata: Dict[str, Any]

class AOSSQueryOutput(BaseModel):
    sources: List[str]
    raw_chunks: List[AOSSChunk]

# ----------- Tool Config -----------

from mcp_server.core.tool_registry import TOOL_TAGS

category = "retrieval"
method_name = "query_aoss"
tool_config = next((t for t in TOOL_TAGS[category]["tools"] if t["method_name"] == method_name), None)
if not tool_config:
    raise ValueError("Tool config for 'query_aoss' not found")

router = APIRouter(prefix="/retrieval")  # No tags here!

# ----------- Load Embedding Model -----------

session = boto3.Session()
bedrock_client = session.client("bedrock-runtime", region_name="us-east-1")
bedrock_config = {
    "aws_region": "us-east-1",  # Optional
    "model_id": "amazon.titan-embed-text-v1"
}
embedding_adapter = BedrockEmbeddingAdapter(bedrock_client=bedrock_client, config=bedrock_config)

os.environ.setdefault("AOSS_ENDPOINT", "https://search-ominsightstest-4uga2ounjobiu5ycfm754l4zca.us-east-1.es.amazonaws.com")

aoss_config = {
    "aoss": {
        "endpoint": os.environ["AOSS_ENDPOINT"],
        "index_name": os.environ.get("AOSS_INDEX_NAME", "sales_template_v1")
    }
}
aoss_adapter = AOSSAdapter(aoss_client=None, config=aoss_config)

# ----------- Endpoint -----------
#TODO: impl logic should be in service and db calls from adapters/repositories like file processing
#TODO: Move Initilization into DI


@router.post(
    tool_config["endpoint"],
    tags=tool_config["tags"],  # ['aoss', 'retrieval', 'vectorstore']
    response_model=AOSSQueryOutput,
    operation_id=tool_config["method_name"],
    summary=tool_config.get("description", "AOSS vector retrieval tool")
)
async def query_aoss(input: AOSSQueryInput) -> AOSSQueryOutput:
    print(f"📥 AOSS Query: '{input.query}' | Filters: {input.filters}")

    #TODO: Implement keyword search Algorithm retrival functionality if Legal vertical
    #TODO: Implement Vector KNN Algorithm retrival functionality if product vertical

    # Step 1: Embed the query using the same Bedrock Titan method
    embedding = embedding_adapter.embed_batch([input.query])[0]

    # Step 2: Query OpenSearch using KNN vector + metadata filters
    chunks = aoss_adapter.knn_query(
        vector=embedding,
        business_id=input.filters.business_id,
        doc_type=input.filters.doc_type,
        top_k=input.top_k
    )  # Expects List[Dict[text, score, metadata]]

    # Step 3: Deduplication and reranking (example: by recency or score)
    seen = set()
    final_chunks = []
    for chunk in sorted(chunks, key=lambda x: -x["score"]):
        if chunk["text"] not in seen:
            seen.add(chunk["text"])
            final_chunks.append(AOSSChunk(**chunk))
        if len(final_chunks) >= input.top_k:
            break

    # Step 4: Optional LLM generation
    context = [chunk.text for chunk in final_chunks]
    #answer = summarizer.summarize(input.query, context) if context else None

    return AOSSQueryOutput(
        #answer=answer,
        sources=[c.metadata.get("source", "") for c in final_chunks],
        raw_chunks=final_chunks
    )
