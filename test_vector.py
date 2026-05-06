import asyncio
import os
from motor.motor_asyncio import AsyncIOMotorClient

# Make sure we can import from mcp_server
import sys
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from mcp_server.executor.embeddings import embed_text

async def main():
    # Use the connection string from env or fallback to local
    # We should grab the real connection string if possible, 
    # but the codebase probably expects some env vars. Let's see if we need a specific URI.
    # Actually, we can just use the standard URI.
    from dotenv import load_dotenv
    load_dotenv()
    
    mongo_uri = os.environ.get("MONGODB_URI", "mongodb+srv://...") # wait, let's just use os.environ.get("MONGODB_URI")
    print(f"MONGODB_URI exists: {'MONGODB_URI' in os.environ}")
    
    client = AsyncIOMotorClient(os.getenv("MONGODB_URI", "mongodb://localhost:27017"))
    db = client["business-service"]
    collection = db["document_chunks"]
    
    query = "partition and separate possession of share"
    business_id = "aditri_associates_gun_001"
    
    try:
        query_embedding = embed_text(query)
        print(f"Generated embedding of length {len(query_embedding)}")
    except Exception as e:
        print(f"Failed to generate embedding: {e}")
        return

    vector_filter = {"business_id": business_id}
    limit = 10
    
    pipeline = [
        {
            "$vectorSearch": {
                "index": "vector_index", 
                "path": "embedding", 
                "queryVector": query_embedding,
                "numCandidates": limit * 10, 
                "limit": limit
            }
        }, 
        {
            "$project": {
                "content": 1, 
                "document_filename": 1, 
                "document_id": 1, 
                "heading": 1, 
                "page_number": 1,
                "chunk_index": 1, 
                "score": {"$meta": "vectorSearchScore"}
            }
        }
    ]
    
    print("Running pipeline...")
    try:
        doc_count = await collection.count_documents({})
        print(f"Total documents in collection: {doc_count}")
        doc_count_omfirm = await collection.count_documents({"business_id": "omfirm_gun_001"})
        print(f"Documents for omfirm_gun_001: {doc_count_omfirm}")
        
        doc = await collection.find_one({"business_id": "omfirm_gun_001", "embedding": {"$exists": True}})
        if doc:
            print(f"Found document with embedding of length {len(doc.get('embedding', []))}")
        else:
            print("No document found with embedding")
        
        cursor = collection.aggregate(pipeline)
        results = await cursor.to_list(length=10)
        print(f"Vector search returned {len(results)} results")
        for res in results:
            print(f"- Doc ID: {res.get('document_id')} Score: {res.get('score')}")
    except Exception as e:
        print(f"Vector search failed: {type(e).__name__} - {e}")

if __name__ == "__main__":
    asyncio.run(main())
