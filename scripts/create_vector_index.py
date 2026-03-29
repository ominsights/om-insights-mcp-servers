"""
Create Atlas Vector Search Index on document_chunks.embedding
=============================================================

Creates a vector search index for semantic document search.
Requires Atlas M10+ cluster for programmatic creation.
For M0/free tier, create manually in Atlas UI (see instructions below).

Run: python -m scripts.create_vector_index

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
      "numDimensions": 1536,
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
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))


async def create_vector_index():
    from dotenv import load_dotenv
    load_dotenv()

    from motor.motor_asyncio import AsyncIOMotorClient
    import certifi

    mongodb_uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017")
    db_name = os.getenv("BUSINESS_DATABASE", "business-service")

    print(f"Connecting to MongoDB...")
    print(f"Database: {db_name}")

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

        if any(idx.get("name") == "vector_index" for idx in existing):
            print("\n✅ vector_index already exists!")
            client.close()
            return
    except Exception as e:
        print(f"  Could not list search indexes: {e}")

    # Create vector search index
    print("\nCreating vector search index...")
    try:
        from pymongo.operations import SearchIndexModel

        vector_index = SearchIndexModel(
            definition={
                "fields": [
                    {
                        "type": "vector",
                        "path": "embedding",
                        "numDimensions": 1536,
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
                ]
            },
            name="vector_index",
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
            print("  M0 FREE TIER — Create index manually in Atlas UI")
            print("=" * 60)
        
        print("\nManual steps:")
        print("1. Go to Atlas → Database → Browse Collections")
        print("2. Select business-service.document_chunks")
        print("3. Click 'Search Indexes' tab → 'Create Search Index'")
        print("4. Choose 'JSON Editor', select 'Atlas Vector Search'")
        print("5. Index name: vector_index")
        print("6. Paste this definition:")
        print("""
{
  "fields": [
    {
      "type": "vector",
      "path": "embedding",
      "numDimensions": 1536,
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
}""")
        print("\n7. Click 'Create Search Index'")

    client.close()


if __name__ == "__main__":
    asyncio.run(create_vector_index())
