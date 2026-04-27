"""
Shared embedding helpers for MCP document retrieval.

The current OmInsights document pipeline stores OpenAI text-embedding-3-small
vectors in MongoDB, so retrieval defaults must stay aligned with that family.
Deployments can still override the provider/model explicitly via env vars.
"""

from __future__ import annotations

import json
import os
from typing import List

import boto3

from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.embeddings")

_openai_client=None
_bedrock_client=None


def embedding_provider() -> str:
	return (os.getenv("EMBEDDING_PROVIDER") or os.getenv("MCP_EMBEDDING_PROVIDER") or "openai").lower()


def embedding_model() -> str:
	if embedding_provider()=="openai":
		return os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
	return os.getenv("EMBEDDING_MODEL_ID", "amazon.titan-embed-text-v2:0")


def embed_text(text: str) -> List[float]:
	"""Embed text with the configured provider."""
	if embedding_provider()=="openai":
		return _embed_with_openai(text)
	return _embed_with_bedrock(text)


def _embed_with_openai(text: str) -> List[float]:
	global _openai_client
	if _openai_client is None:
		import openai
		api_key=os.environ.get("OPENAI_API_KEY", "")
		if not api_key:
			raise RuntimeError("OPENAI_API_KEY is required when EMBEDDING_PROVIDER=openai")
		_openai_client=openai.OpenAI(api_key=api_key)
	response=_openai_client.embeddings.create(model=embedding_model(), input=text)
	return response.data[0].embedding


def _embed_with_bedrock(text: str) -> List[float]:
	global _bedrock_client
	if _bedrock_client is None:
		_bedrock_client=boto3.client("bedrock-runtime", region_name=os.getenv("AWS_REGION", "ap-south-1"))
	response=_bedrock_client.invoke_model(
		modelId=embedding_model(),
		body=json.dumps({"inputText": text}),
		contentType="application/json",
		accept="application/json",
	)
	payload=json.loads(response["body"].read())
	embedding=payload.get("embedding") or payload.get("vector")
	if not embedding:
		raise RuntimeError("Bedrock embedding response did not include an embedding vector")
	logger.debug("Generated embedding", provider=embedding_provider(), model=embedding_model(), dimensions=len(embedding))
	return embedding
