"""
Document Search Tool
====================

Semantic search across user's uploaded documents.

This is a NATIVE tool because it requires:
- Vector embedding generation
- Vector similarity search
- Complex result ranking

Usage:
    tool = DocumentSearchTool(db=mongodb_db)
    results = await tool.execute(
        user_id="user_abc123",
        query="limitation period for property suits",
        limit=5
    )
"""

import logging
from typing import Dict, Any, List, Optional

import boto3
import json

from mcp_server.executor.native_executor import BaseNativeTool

logger = logging.getLogger(__name__)


class DocumentSearchTool(BaseNativeTool):
    """
    Semantic search across user's documents.
    
    Features:
    - Generates query embedding
    - Searches document_chunks collection
    - Returns relevant snippets with metadata
    - Filters by user_id (data isolation)
    """
    
    def __init__(self, db: Any = None, **kwargs):
        super().__init__(db, **kwargs)
        self._bedrock = kwargs.get("bedrock_client") or boto3.client(
            "bedrock-runtime",
            region_name="us-east-1"
        )
        self._embedding_model = kwargs.get(
            "embedding_model",
            "amazon.titan-embed-text-v2:0"
        )
    
    async def execute(
        self,
        user_id: str,
        query: str,
        limit: int = 5,
        document_types: Optional[List[str]] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """
        Search user's documents.
        
        Args:
            user_id: User ID (for data isolation)
            query: Search query
            limit: Maximum results
            document_types: Optional filter by document type
        
        Returns:
            Dict with results list
        """
        try:
            # 1. Generate query embedding
            query_embedding = await self._generate_embedding(query)
            
            # 2. Build search query
            search_results = await self._vector_search(
                user_id=user_id,
                embedding=query_embedding,
                limit=limit,
                document_types=document_types
            )
            
            # 3. Format results
            results = []
            for result in search_results:
                results.append({
                    "document_id": result.get("document_id"),
                    "filename": result.get("document_filename"),
                    "snippet": result.get("content", "")[:500],
                    "relevance_score": result.get("score", 0.0),
                    "page_number": result.get("page_number"),
                    "chunk_id": result.get("_id")
                })
            
            return {
                "results": results,
                "total_found": len(results),
                "query": query
            }
            
        except Exception as e:
            logger.exception(f"Document search failed for user {user_id}")
            raise
    
    async def _generate_embedding(self, text: str) -> List[float]:
        """Generate embedding for text using Bedrock."""
        try:
            body = {
                "inputText": text
            }
            
            response = self._bedrock.invoke_model(
                modelId=self._embedding_model,
                body=json.dumps(body),
                contentType="application/json",
                accept="application/json"
            )
            
            response_body = json.loads(response["body"].read())
            embedding = response_body.get("embedding", [])
            
            return embedding
            
        except Exception as e:
            logger.error(f"Failed to generate embedding: {e}")
            raise
    
    async def _vector_search(
        self,
        user_id: str,
        embedding: List[float],
        limit: int,
        document_types: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        Perform vector similarity search.
        
        Note: This uses MongoDB Atlas Vector Search.
        The vector index must be created in Atlas UI.
        """
        if not self._db:
            logger.warning("No database connection - returning empty results")
            return []
        
        collection = self._db["document_chunks"]
        
        # Build aggregation pipeline for vector search
        # This requires MongoDB Atlas with vector search index
        pipeline = [
            {
                "$vectorSearch": {
                    "index": "vector_index",  # Index name in Atlas
                    "path": "embedding",
                    "queryVector": embedding,
                    "numCandidates": limit * 10,
                    "limit": limit,
                    "filter": {
                        "user_id": user_id
                    }
                }
            },
            {
                "$project": {
                    "_id": 1,
                    "document_id": 1,
                    "document_filename": 1,
                    "content": 1,
                    "page_number": 1,
                    "chunk_index": 1,
                    "score": {"$meta": "vectorSearchScore"}
                }
            }
        ]
        
        # Add document type filter if specified
        if document_types:
            pipeline[0]["$vectorSearch"]["filter"]["document_type"] = {
                "$in": document_types
            }
        
        try:
            results = []
            async for doc in collection.aggregate(pipeline):
                results.append(doc)
            return results
            
        except Exception as e:
            # Fallback to text search if vector search fails
            logger.warning(f"Vector search failed, falling back to text search: {e}")
            return await self._text_search_fallback(user_id, embedding, limit)
    
    async def _text_search_fallback(
        self,
        user_id: str,
        embedding: List[float],
        limit: int
    ) -> List[Dict[str, Any]]:
        """
        Fallback text search when vector search is unavailable.
        
        This is a simple implementation for development/testing.
        In production, vector search should be used.
        """
        if not self._db:
            return []
        
        collection = self._db["document_chunks"]
        
        # Simple query - get recent chunks for user
        cursor = collection.find(
            {"user_id": user_id}
        ).sort("created_at", -1).limit(limit)
        
        results = []
        async for doc in cursor:
            doc["score"] = 0.5  # Placeholder score
            results.append(doc)
        
        return results


class MockDocumentSearchTool(DocumentSearchTool):
    """
    Mock implementation for testing without Bedrock/Atlas.
    """
    
    def __init__(self, db: Any = None, **kwargs):
        super().__init__(db, **kwargs)
    
    async def _generate_embedding(self, text: str) -> List[float]:
        """Return mock embedding."""
        # Return a simple hash-based mock embedding
        import hashlib
        hash_bytes = hashlib.sha256(text.encode()).digest()
        # Convert to list of floats (simplified)
        return [float(b) / 255.0 for b in hash_bytes[:128]]
    
    async def _vector_search(
        self,
        user_id: str,
        embedding: List[float],
        limit: int,
        document_types: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """Return mock results."""
        return [
            {
                "_id": f"chunk_{i}",
                "document_id": f"doc_{i}",
                "document_filename": f"document_{i}.pdf",
                "content": f"This is mock content for search result {i}. It contains relevant information about the query.",
                "page_number": i + 1,
                "chunk_index": i,
                "score": 0.9 - (i * 0.1)
            }
            for i in range(min(limit, 3))
        ]
