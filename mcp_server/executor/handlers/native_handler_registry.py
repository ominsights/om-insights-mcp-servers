"""
Native Handler Registry
=======================

Registry for native tool handlers.
Native handlers are Python implementations for tools whose logic cannot live
as a data-defined template.

Usage:
    registry = NativeHandlerRegistry()
    registry.register(DocumentSearchHandler(corpus=document_corpus, embedding_provider=embedding_provider))
    
    handler = registry.get("document_search")
    result = await handler.execute(context, input_data)
"""

from typing import Dict, List, Optional

from mcp_server.executor.handlers.protocols import NativeHandlerRegistryProtocol, NativeToolHandlerProtocol
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.native-handler-registry")


class NativeHandlerRegistry(NativeHandlerRegistryProtocol):
	"""
	Registry for native tool handlers.
	
	Features:
	- Register handlers by slug
	- Retrieve handlers for execution
	- List available handlers
	- DI-ready (inject via container)
	"""
	
	def __init__(self):
		self._handlers: Dict[str, NativeToolHandlerProtocol]={}
	
	def register(self, handler: NativeToolHandlerProtocol) -> None:
		"""
		Register a handler.
		
		Args:
			handler: Handler instance implementing NativeToolHandlerProtocol
		"""
		slug=handler.slug
		if slug in self._handlers:
			logger.warning("Handler already registered, overwriting", slug=slug)
		
		self._handlers[slug]=handler
		logger.info("Handler registered", slug=slug)
	
	def get(self, slug: str) -> Optional[NativeToolHandlerProtocol]:
		"""
		Get handler by slug.
		
		Args:
			slug: Handler identifier
		
		Returns:
			Handler instance or None if not found
		"""
		return self._handlers.get(slug)
	
	def list_handlers(self) -> List[str]:
		"""List registered handler slugs."""
		return list(self._handlers.keys())
	
	def __len__(self) -> int:
		return len(self._handlers)
	
	def __contains__(self, slug: str) -> bool:
		return slug in self._handlers
