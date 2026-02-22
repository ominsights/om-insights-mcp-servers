"""
Document Search Tool
====================

Semantic search across user's uploaded documents.

This is a NATIVE tool because it requires:
- Complex retrieval logic communicating with AWS Bedrock Knowledge Bases
- Complex result formatting

Usage:
    tool = DocumentSearchTool()
    results = await tool.execute(
        user_id="user_abc123",
        query="limitation period for property suits",
        limit=5
    )
"""

import logging
import os
from typing import Dict, Any, List, Optional

import boto3

from mcp_server.executor.native_executor import BaseNativeTool

logger=logging.getLogger(__name__)


class DocumentSearchTool(BaseNativeTool):
	"""
	Semantic search across user's documents.
	
	Features:
	- Uses Amazon Bedrock Knowledge Bases Retrieve API
	- Automatic semantic chunking and embedding handled by AWS
	- Filters by user_id (strict data isolation)
	"""
	
	def __init__(self, db: Any = None, **kwargs):
		super().__init__(db, **kwargs)
		self._bedrock_agent_runtime=kwargs.get("bedrock_agent_runtime_client") or boto3.client("bedrock-agent-runtime",
			region_name=os.environ.get("AWS_REGION", "us-east-1"))
		
		# Knowledge Base ID should ideally be injected, but we'll try env vars and SSM fallback
		self._knowledge_base_id=kwargs.get("knowledge_base_id") or os.environ.get("KNOWLEDGE_BASE_ID")
		
		if not self._knowledge_base_id:
			try:
				ssm=boto3.client('ssm', region_name=os.environ.get("AWS_REGION", "us-east-1"))
				self._knowledge_base_id=ssm.get_parameter(Name="/om-insights/bedrock/kb_id")['Parameter']['Value']
			except Exception as e:
				logger.warning(f"Failed to load Knowledge Base ID from SSM: {e}")
				self._knowledge_base_id="MISSING_KB_ID"
	
	async def execute(self, user_id: str, query: str, limit: int = 5, document_types: Optional[List[str]] = None,
			**kwargs) -> Dict[str, Any]:
		"""
		Search user's documents via Bedrock Knowledge Base.
		
		Args:
			user_id: User ID (for data isolation)
			query: Search query
			limit: Maximum results
			document_types: Optional filter by document type
		
		Returns:
			Dict with results list
		"""
		try:
			if self._knowledge_base_id=="MISSING_KB_ID":
				logger.error("Cannot perform retrieval: KNOWLEDGE_BASE_ID is missing.")
				return {"results": [], "total_found": 0, "query": query, "error": "Configuration missing"}
			
			# Build metadata filter for strictly isolated multi-tenancy
			filter_config={"equals": {"key": "user_id", "value": user_id}}
			
			# If document_types are specified, add an AND condition
			if document_types:
				filter_config={"andAll": [filter_config, {"in": {"key": "data_type", "value": document_types}}]}
			
			logger.info(f"Invoking Bedrock Retrieve API for user {user_id}. Query: {query[:50]}")
			
			# The Retrieve API handles embeddings, vector search, and payload hydration natively
			response=self._bedrock_agent_runtime.retrieve(knowledgeBaseId=self._knowledge_base_id,
				retrievalQuery={'text': query}, retrievalConfiguration={
					'vectorSearchConfiguration': {'numberOfResults': limit, 'filter': filter_config}})
			
			results=[]
			for item in response.get("retrievalResults", []):
				metadata=item.get("metadata", {})
				
				results.append({"document_id": metadata.get("document_id", "Unknown"),
					"filename": item.get("location", {}).get("s3Location", {}).get("uri", "Unknown File").split("/")[
						-1], "snippet": item.get("content", {}).get("text", "")[:500],
					"relevance_score": item.get("score", 0.0), "chunk_id": metadata.get("chunk_id", "Unknown")})
			
			return {"results": results, "total_found": len(results), "query": query,
				"provider": "bedrock-knowledge-bases"}
		
		except Exception as e:
			logger.exception(f"Document search failed for user {user_id}: {e}")
			raise


class MockDocumentSearchTool(DocumentSearchTool):
	"""
	Mock implementation for testing without Bedrock/Atlas.
	"""
	
	def __init__(self, db: Any = None, **kwargs):
		super().__init__(db, **kwargs)
		self._knowledge_base_id="MOCK_KB_ID"
	
	async def execute(self, user_id: str, query: str, limit: int = 5, document_types: Optional[List[str]] = None,
			**kwargs) -> Dict[str, Any]:
		"""Return mock results."""
		results=[{"document_id": f"doc_{i}", "filename": f"mock_contract_{i}.pdf",
			"snippet": f"This is mock content for search result {i} matching query: {query}",
			"relevance_score": 0.9 - (i * 0.1), "chunk_id": f"chunk_{i}"} for i in range(min(limit, 3))]
		
		return {"results": results, "total_found": len(results), "query": query, "provider": "mock"}