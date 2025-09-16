# mcp_server/helpers/embedding.py
from shared_layer.aws.adapters.bedrock_adapter import BedrockEmbeddingAdapter

class EmbeddingPort:
    def embed(self, text: str) -> list[float]:
        raise NotImplementedError

class BedrockEmbedding(EmbeddingPort):
    def __init__(self, bedrock_client, region: str, model_id: str):
        self._adapter = BedrockEmbeddingAdapter(
            bedrock_client=bedrock_client,
            config={"aws_region": region, "model_id": model_id},
        )

    def embed(self, text: str) -> list[float]:
        return self._adapter.embed_batch([text])[0]
