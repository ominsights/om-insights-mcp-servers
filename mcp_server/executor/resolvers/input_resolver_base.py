"""
Input Resolver Base
===================

Shared base class for resolvers that enrich tool input before execution.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any

from mcp_server.exceptions import ResolverError
from mcp_server.executor.resolvers.protocols import InputResolverProtocol
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.resolvers")


class InputResolverBase(InputResolverProtocol, ABC):
	"""
	Base class for input resolvers.
	
	Subclasses must implement:
	- resolver_type: Type identifier
	- input_field: Field this resolver handles
	- output_field: Field this resolver produces
	- _resolve_impl: Actual resolution logic
	"""
	
	@property
	@abstractmethod
	def resolver_type(self) -> str:
		"""Type identifier for this resolver."""
		...
	
	@property
	@abstractmethod
	def input_field(self) -> str:
		"""Input field this resolver handles (e.g., 'document_id')."""
		...
	
	@property
	@abstractmethod
	def output_field(self) -> str:
		"""Output field this resolver produces (e.g., 'document_text')."""
		...
	
	def can_resolve(self, input_data: Dict[str, Any]) -> bool:
		"""
		Check if this resolver can handle the input.
		
		Returns True if:
		- input_field is present in input_data
		- output_field is NOT already present (avoid re-resolving)
		"""
		has_input=self.input_field in input_data and input_data[self.input_field]
		has_output=self.output_field in input_data and input_data[self.output_field]
		return has_input and not has_output
	
	async def resolve(self, input_data: Dict[str, Any], context: Dict[str, Any]) -> Dict[str, Any]:
		"""
		Resolve input and return enriched data.
		
		Creates a copy of input_data with resolved content added.
		Does NOT modify the original input_data.
		"""
		if not self.can_resolve(input_data):
			return input_data
		
		try:
			resolved_value=await self._resolve_impl(input_value=input_data[self.input_field], context=context)
			
			# Return new dict with resolved value
			result=input_data.copy()
			result[self.output_field]=resolved_value
			
			logger.debug("Resolver completed", resolver_type=self.resolver_type, input_field=self.input_field,
						 output_field=self.output_field, business_id=context.get("business_id"))
			
			return result
		
		except ResolverError:
			# Re-raise typed exceptions
			raise
		except Exception as e:
			logger.error("Resolver failed", resolver_type=self.resolver_type, input_field=self.input_field,
						 error=str(e))
			raise ResolverError(message=f"Failed to resolve {self.input_field}: {e}", resolver_type=self.resolver_type,
								input_field=self.input_field, cause=e)
	
	@abstractmethod
	async def _resolve_impl(self, input_value: Any, context: Dict[str, Any]) -> Any:
		"""
		Actual resolution logic. Subclasses implement this.
		
		Args:
			input_value: Value of the input field
			context: Execution context
		
		Returns:
			Resolved value for output_field
		"""
		...
