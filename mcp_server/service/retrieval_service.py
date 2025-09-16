# mcp_server/service/retrieval_service.py
from typing import List
from mcp_server.model.retrieval.aoss import AOSSQueryInput, AOSSQueryOutput, AOSSChunk
from shared_layer.aws.adapters.aoss_adapter import AOSSAdapter
from mcp_server.helpers.embedding import EmbeddingPort  # <-- use the port

class RetrievalService:
    def __init__(self, embedding_adapter: EmbeddingPort, aoss_adapter: AOSSAdapter):
        self.embedding = embedding_adapter
        self.aoss = aoss_adapter

    async def query(self, payload: AOSSQueryInput) -> AOSSQueryOutput:
        # 1) Embed the query (note method name change)
        query_vec = self.embedding.embed(payload.query)

        # 2) Build AOSS filter
        aoss_filter = {}
        if payload.filter:
            aoss_filter["business_id"] = payload.filter.business_id
            if payload.filter.doc_type:
                aoss_filter["doc_type"] = payload.filter.doc_type

        # 3) Vector search
        results = self.aoss.search(vector=query_vec, top_k=payload.top_k, filter=aoss_filter or None)

        # 4) Deduplicate and shape output
        seen = set()
        chunks: List[AOSSChunk] = []
        for r in results or []:
            txt = r.get("text", "")
            if not txt or txt in seen:
                continue
            seen.add(txt)
            chunks.append(AOSSChunk(
                text=txt,
                score=float(r.get("score", 0.0)),
                metadata=r.get("metadata", {}) or {}
            ))
            if len(chunks) >= payload.top_k:
                break

        sources = [c.metadata.get("source", "") for c in chunks]
        return AOSSQueryOutput(sources=sources, raw_chunks=chunks)
