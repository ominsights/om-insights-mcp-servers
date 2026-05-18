"""
Input Resolver Registry
=======================

Ordered chain for resolvers that enrich tool input before execution.
"""

from typing import Any, Dict, List

from mcp_server.executor.resolvers.protocols import InputResolverProtocol, InputResolverRegistryProtocol
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.input-resolver-registry")


class InputResolverRegistry(InputResolverRegistryProtocol):
	"""
	Registry for input resolvers.

	Manages multiple resolvers and applies them in order.

	Usage:
		registry = InputResolverRegistry()
		registry.register(DocumentResolver(corpus=document_corpus))
		registry.register(UserResolver(user_source=user_source))  # future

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
