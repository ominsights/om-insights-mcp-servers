# mcp_server/executor/handlers/base.py
"""
Base Native Handler
===================

Base class for all native tool handlers.
Mirrors BaseResolver pattern for consistency.

Usage:
    class DocumentSearchHandler(BaseNativeHandler):
        @property
        def slug(self) -> str:
            return "document_search"
        
        async def execute(self, context, input_data) -> Dict:
            # Capability logic lives here
            return {"results": [...]}
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional

from mcp_server.executor.handlers.protocols import NativeToolProtocol
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.handlers")


class BaseNativeHandler(NativeToolProtocol, ABC):
	"""
	Base class for native tool handlers.
	
	Handlers encode capability-specific logic as Python code.
	They receive enriched input (resolvers already ran).
	
	Dependencies are injected via __init__ (DI-ready).
	"""
	
	def __init__(self, db: Optional[Any] = None, vector_store: Optional[Any] = None, cache: Optional[Any] = None,
				 **kwargs):
		"""
		Initialize handler with dependencies.
		
		Args:
			db: Database connection
			vector_store: Vector store for semantic search
			cache: Cache for performance
			**kwargs: Additional dependencies
		"""
		self._db=db
		self._vector_store=vector_store
		self._cache=cache
		self._kwargs=kwargs
	
	@property
	@abstractmethod
	def slug(self) -> str:
		"""
		Handler identifier.
		
		Must match tool.implementation.handler in MongoDB.
		Example: "document_search", "clause_finder"
		"""
		...
	
	@abstractmethod
	async def execute(self, context: Dict[str, Any], input_data: Dict[str, Any]) -> Dict[str, Any]:
		"""
		Execute the tool logic.
		
		Args:
			context: Execution context
				- business_id: Business executing the tool
				- user_id: User executing the tool
			input_data: ENRICHED input (resolvers already ran)
				- document_text: Resolved document content
				- query: User query
				- etc.
		
		Returns:
			Tool output data (will be wrapped in ExecutionResult)
		"""
		...
	
	def __repr__(self) -> str:
		return f"{self.__class__.__name__}(slug={self.slug})"
