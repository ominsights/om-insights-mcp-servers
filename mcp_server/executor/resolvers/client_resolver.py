# mcp_server/executor/resolvers/client_resolver.py
"""
Client Resolver
===============

Resolves client_id -> client_profile for tools that need client context.

SECURITY: Enforces business_id for tenant isolation.
"""

from typing import Dict, Any, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from mcp_server.exceptions import ResolverError
from mcp_server.executor.resolvers.base import BaseResolver
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.client-resolver")


class ClientResolver(BaseResolver):
	"""
	Resolves client_id to client profile data.

	Collections used:
	- clients: client metadata/profile
	"""
	
	def __init__(self, db: AsyncIOMotorDatabase, collection_name: str = "clients"):
		self._db=db
		self._collection_name=collection_name
	
	@property
	def resolver_type(self) -> str:
		return "client"
	
	@property
	def input_field(self) -> str:
		return "client_id"
	
	@property
	def output_field(self) -> str:
		return "client_profile"
	
	async def _resolve_impl(self, input_value: Any, context: Dict[str, Any]) -> Dict[str, Any]:
		"""
		Fetch client profile from MongoDB with tenant isolation.
		"""
		client_id=str(input_value)
		business_id=context.get("business_id")
		system_mode=context.get("system_mode", False)
		
		# SECURITY: Enforce business_id unless explicitly in system mode
		if not business_id and not system_mode:
			raise ResolverError(message="business_id required for client access", resolver_type=self.resolver_type,
								input_field=self.input_field, error_code="MISSING_BUSINESS_ID",
								details={"client_id": client_id})
		
		client=await self._get_client(client_id, business_id, system_mode)
		if not client:
			raise ResolverError(message=f"Client not found or access denied: {client_id}",
								resolver_type=self.resolver_type, input_field=self.input_field,
								error_code="CLIENT_NOT_FOUND",
								details={"client_id": client_id, "business_id": business_id})
		
		profile=self._build_profile(client, client_id)
		logger.info("Resolved client", client_id=client_id, business_id=business_id, keys=list(profile.keys()))
		return profile
	
	async def _get_client(self, client_id: str, business_id: Optional[str], system_mode: bool = False) -> Optional[
		Dict[str, Any]]:
		"""Get client document with tenant-safe filtering."""
		query: Dict[str, Any]={"$or": [{"_id": client_id}, {"client_id": client_id}]}
		if business_id and not system_mode:
			query["business_id"]=business_id
		return await self._db[self._collection_name].find_one(query)
	
	def _build_profile(self, client_doc: Dict[str, Any], client_id: str) -> Dict[str, Any]:
		"""
		Build a clean profile payload for downstream tools.
		"""
		profile=dict(client_doc)
		profile.pop("_id", None)
		profile.setdefault("client_id", profile.get("client_id", client_id))
		return profile