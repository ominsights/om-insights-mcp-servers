"""
Shared embedding helpers for MCP document retrieval.

The current OmInsights document pipeline stores OpenAI text-embedding-3-small
vectors in MongoDB, so retrieval defaults must stay aligned with that family.
YAML is the source of truth. Environment overrides are applied in
`mcp_server.config.loader` before settings validation.
"""

from __future__ import annotations

import json
from typing import List

import boto3

from mcp_server.config.settings import MCPServerSettings, load_settings
from shared_layer.logging import StructuredLogger

logger=StructuredLogger.get_logger("mcp-server.retrieval.embedding-runtime")

_openai_client=None
_bedrock_client=None


def _settings(settings: MCPServerSettings | None = None) -> MCPServerSettings:
	return settings if settings is not None else load_settings()


def embedding_provider(settings: MCPServerSettings | None = None) -> str:
	return _settings(settings).retrieval.embedding.provider


def embedding_model(settings: MCPServerSettings | None = None) -> str:
	return _settings(settings).retrieval.embedding.model


def embedding_dimensions(settings: MCPServerSettings | None = None) -> int:
	return _settings(settings).retrieval.embedding.resolved_dimensions


def validate_embedding_runtime_contract(settings: MCPServerSettings | None = None) -> None:
	"""Fail fast when MCP query embeddings drift from the FP corpus contract.

	When prod writes chunks with one provider/model/dimension set and MCP queries
	with another, search fails silently. Required contract values are optional
	deployment guardrails; local/dev can omit them for fast iteration.
	"""
	active_settings = _settings(settings)
	embedding = active_settings.retrieval.embedding
	mismatches=[]

	actual_provider=embedding_provider(active_settings)
	actual_model=embedding_model(active_settings)
	actual_dimensions=embedding_dimensions(active_settings)

	if embedding.required_provider and actual_provider != embedding.required_provider:
		mismatches.append(
			f"provider required={embedding.required_provider} actual={actual_provider}"
		)
	if embedding.required_model and actual_model != embedding.required_model:
		mismatches.append(f"model required={embedding.required_model} actual={actual_model}")
	if embedding.required_dimensions and actual_dimensions != embedding.required_dimensions:
		mismatches.append(f"dimensions required={embedding.required_dimensions} actual={actual_dimensions}")

	if mismatches:
		raise RuntimeError("MCP embedding runtime contract mismatch: " + "; ".join(mismatches))

	logger.info("MCP embedding runtime contract validated", provider=actual_provider, model=actual_model,
				dimensions=actual_dimensions)


def embed_text(text: str) -> List[float]:
	"""Embed text with the configured provider."""
	settings = load_settings()
	if embedding_provider(settings)=="openai":
		return _embed_with_openai(text, settings)
	return _embed_with_bedrock(text, settings)


def _embed_with_openai(text: str, settings: MCPServerSettings) -> List[float]:
	global _openai_client
	if _openai_client is None:
		import openai
		api_key=settings.llm.openai_api_key
		if not api_key:
			raise RuntimeError("OPENAI_API_KEY is required when EMBEDDING_PROVIDER=openai")
		_openai_client=openai.OpenAI(api_key=api_key)
	response=_openai_client.embeddings.create(model=embedding_model(settings), input=text)
	return response.data[0].embedding


def _embed_with_bedrock(text: str, settings: MCPServerSettings) -> List[float]:
	global _bedrock_client
	if _bedrock_client is None:
		_bedrock_client=boto3.client("bedrock-runtime", region_name=settings.llm.bedrock_region)
	response=_bedrock_client.invoke_model(
		modelId=embedding_model(settings),
		body=json.dumps({"inputText": text}),
		contentType="application/json",
		accept="application/json",
	)
	payload=json.loads(response["body"].read())
	embedding=payload.get("embedding") or payload.get("vector")
	if not embedding:
		raise RuntimeError("Bedrock embedding response did not include an embedding vector")
	logger.debug(
		"Generated embedding",
		provider=embedding_provider(settings),
		model=embedding_model(settings),
		dimensions=len(embedding),
	)
	return embedding
