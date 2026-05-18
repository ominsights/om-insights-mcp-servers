# mcp_server/executor/resolvers/base.py
"""
Base Resolver and Registry
==========================

Base class for input resolvers and registry for managing them.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List

from mcp_server.exceptions import ResolverError
from mcp_server.executor.resolvers.protocols import InputResolverProtocol, ResolverRegistryProtocol
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.resolvers")


class BaseResolver(InputResolverProtocol, ABC):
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


class ResolverRegistry(ResolverRegistryProtocol):
	"""
	Registry for input resolvers.
	
	Manages multiple resolvers and applies them in order.
	
	Usage:
		registry = ResolverRegistry()
		registry.register(DocumentResolver(db))
		registry.register(UserResolver(db))  # future
		
		enriched = await registry.resolve_all(input_data, context)
	"""
	
	def __init__(self):
		self._resolvers: List[InputResolverProtocol]=[]
	
	def register(self, resolver: InputResolverProtocol) -> None:
		"""Register a resolver."""
		self._resolvers.append(resolver)
		logger.info(f"Registered resolver: {resolver.resolver_type} "
					f"({resolver.input_field} → {resolver.output_field})")
	
	def get_applicable_resolvers(self, input_data: Dict[str, Any]) -> List[InputResolverProtocol]:
		"""Get resolvers that can handle this input."""
		return [r for r in self._resolvers if r.can_resolve(input_data)]
	
	async def resolve_all(self, input_data: Dict[str, Any], context: Dict[str, Any]) -> tuple[
		Dict[str, Any], List[str]]:
		"""
		Apply all applicable resolvers to enrich input.
		
		Args:
			input_data: Original input parameters
			context: Execution context
		
		Returns:
			Tuple of (enriched_input, list_of_applied_resolver_types)
		"""
		result=input_data.copy()
		applied_resolvers: List[str]=[]
		
		for resolver in self._resolvers:
			if resolver.can_resolve(result):
				had_output=bool(result.get(resolver.output_field))
				resolved=await resolver.resolve(result, context)
				has_output=bool(resolved.get(resolver.output_field))
				result=resolved
				if has_output and not had_output:
					applied_resolvers.append(resolver.resolver_type)
		
		return result, applied_resolvers
