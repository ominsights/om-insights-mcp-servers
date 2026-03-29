# tests/executor/test_client_resolver.py
"""
Tests for ClientResolver.
"""

import pytest

from mcp_server.exceptions import ResolverError
from mcp_server.executor.resolvers.client_resolver import ClientResolver


class FakeCollection:
	def __init__(self, docs):
		self._docs=docs
	
	async def find_one(self, query):
		candidates=[]
		for or_clause in query.get("$or", []):
			for key, value in or_clause.items():
				candidates.extend([d for d in self._docs if d.get(key)==value])
		
		if not candidates:
			return None
		
		business_id=query.get("business_id")
		if business_id:
			for doc in candidates:
				if doc.get("business_id")==business_id:
					return doc
			return None
		
		return candidates[0]


class FakeDB:
	def __init__(self, docs):
		self._collection=FakeCollection(docs)
	
	def __getitem__(self, name):
		assert name=="clients"
		return self._collection


@pytest.mark.asyncio
async def test_client_resolver_requires_business_id():
	db=FakeDB(docs=[])
	resolver=ClientResolver(db=db)
	
	with pytest.raises(ResolverError) as exc_info:
		await resolver.resolve({"client_id": "c1"}, context={})
	
	assert "business_id required" in str(exc_info.value)


@pytest.mark.asyncio
async def test_client_resolver_resolves_profile():
	db=FakeDB(docs=[{"_id": "c1", "business_id": "b1", "name": "Alice"}])
	resolver=ClientResolver(db=db)
	
	result=await resolver.resolve({"client_id": "c1"}, context={"business_id": "b1"})
	
	assert result["client_id"]=="c1"
	assert result["client_profile"]["name"]=="Alice"
	assert result["client_profile"]["client_id"]=="c1"


@pytest.mark.asyncio
async def test_client_resolver_not_found():
	db=FakeDB(docs=[{"_id": "c1", "business_id": "b2", "name": "Alice"}])
	resolver=ClientResolver(db=db)
	
	with pytest.raises(ResolverError) as exc_info:
		await resolver.resolve({"client_id": "c1"}, context={"business_id": "b1"})
	
	assert "not found" in str(exc_info.value).lower()
