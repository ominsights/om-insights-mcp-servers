"""
Create Atlas Vector Search Index on document_chunks.embedding
=============================================================

Creates a vector search index for semantic document search.
Requires Atlas Search/Vector Search support on the target Atlas cluster.
For local/free-tier experiments, programmatic creation may fail and the script
will print the exact JSON definition for manual creation.

Run: python -m scripts.create_vector_index

Provider alignment:
  MCP_VECTOR_INDEX_NAME=vector_index
  MCP_EMBEDDING_PROVIDER=openai|bedrock
  MCP_EMBEDDING_DIMENSIONS=1536|1024

Production Bedrock launch must create a fresh production index with Bedrock
dimensions before the first real document is processed. Do not migrate local
OpenAI-shaped demo vectors into that corpus.

Atlas UI Manual Steps (if programmatic creation fails):
1. Go to Atlas → Database → Browse Collections → business-service.document_chunks
2. Click "Search Indexes" tab → "Create Search Index"
3. Choose "JSON Editor" → Select "Atlas Vector Search"
4. Index name: "vector_index"
5. Paste this definition:
{
  "fields": [
    {
      "type": "vector",
      "path": "embedding",
      "numDimensions": ${EMBEDDING_DIMENSIONS},
      "similarity": "cosine"
    },
    {
      "type": "filter",
      "path": "business_id"
    },
    {
      "type": "filter",
      "path": "document_id"
    }
  ]
}
6. Click "Create Search Index"
"""

import asyncio
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))


def _settings():
    from mcp_server.config.loader import load_config
    from mcp_server.config.settings import load_settings

    return load_settings(load_config())


def _embedding_provider() -> str:
    try:
        return _settings().retrieval.embedding.provider
    except Exception:
        return "openai"


def _embedding_model() -> str:
    try:
        return _settings().retrieval.embedding.model
    except Exception:
        return "text-embedding-3-small"


def _embedding_dimensions() -> int:
    try:
        return _settings().retrieval.embedding.resolved_dimensions
    except Exception:
        return 1536


def _vector_index_name() -> str:
    try:
        return _settings().retrieval.vector_index_name
    except Exception:
        return "vector_index"


def _vector_index_definition(dimensions: int) -> dict:
    return {
        "fields": [
            {
                "type": "vector",
                "path": "embedding",
                "numDimensions": dimensions,
                "similarity": "cosine",
            },
            {
                "type": "filter",
                "path": "business_id",
            },
            {
                "type": "filter",
                "path": "document_id",
            },
            {
                "type": "filter",
                "path": "embedding_provider",
            },
            {
                "type": "filter",
                "path": "embedding_model",
            },
        ]
    }


def _print_manual_steps(db_name: str, index_name: str, definition: dict) -> None:
    print("\nManual steps:")
    print("1. Go to Atlas -> Database -> Browse Collections")
    print(f"2. Select {db_name}.document_chunks")
    print("3. Click 'Search Indexes' tab -> 'Create Search Index'")
    print("4. Choose 'JSON Editor', select 'Atlas Vector Search'")
    print(f"5. Index name: {index_name}")
    print("6. Paste this definition:")
    print(json.dumps(definition, indent=2))
    print("\n7. Click 'Create Search Index'")


async def create_vector_index():
    from dotenv import load_dotenv
    load_dotenv()

    from motor.motor_asyncio import AsyncIOMotorClient
    import certifi

    mongodb_uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    db_name = os.getenv("BUSINESS_DATABASE", "business-service")
    index_name = _vector_index_name()
    dimensions = _embedding_dimensions()
    index_definition = _vector_index_definition(dimensions)

    print("Connecting to MongoDB...")
    print(f"Database: {db_name}")
    print(f"Index: {index_name}")
    print(f"Embedding provider: {_embedding_provider()}")
    print(f"Embedding model: {_embedding_model()}")
    print(f"Embedding dimensions: {dimensions}")

    client = AsyncIOMotorClient(mongodb_uri, tlsCAFile=certifi.where())
    db = client[db_name]
    collection = db["document_chunks"]

    # Check existing search indexes
    print("\nChecking existing search indexes...")
    try:
        existing = []
        async for idx in collection.list_search_indexes():
            existing.append(idx)
            print(f"  Found: {idx.get('name')} (type: {idx.get('type', 'search')})")

        if any(idx.get("name") == index_name for idx in existing):
            print(f"\n✅ {index_name} already exists!")
            client.close()
            return
    except Exception as e:
        print(f"  Could not list search indexes: {e}")

    # Create vector search index
    print("\nCreating vector search index...")
    try:
        from pymongo.operations import SearchIndexModel

        vector_index = SearchIndexModel(
            definition=index_definition,
            name=index_name,
            type="vectorSearch",
        )

        result = await collection.create_search_index(model=vector_index)
        print(f"\n✅ Vector search index created: {result}")
        print("   Note: Index may take a few minutes to become READY on Atlas.")

    except Exception as e:
        error_msg = str(e)
        print(f"\n❌ Programmatic creation failed: {error_msg}")

        if "free" in error_msg.lower() or "M0" in error_msg or "not supported" in error_msg.lower():
            print("\n" + "=" * 60)
            print("  ATLAS TIER DOES NOT SUPPORT THIS PROGRAMMATIC PATH")
            print("=" * 60)

        _print_manual_steps(db_name, index_name, index_definition)

    client.close()


if __name__ == "__main__":
    asyncio.run(create_vector_index())
