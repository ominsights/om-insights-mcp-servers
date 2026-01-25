"""
MongoDB Database Client
Shared MongoDB connection for all tools
"""

from pymongo import MongoClient
from pymongo.database import Database
from mcp_server.infrastructure.config import config


class MongoDB:
    """MongoDB client singleton"""
    
    _client: MongoClient = None
    _db: Database = None
    
    @classmethod
    def get_client(cls) -> MongoClient:
        """Get MongoDB client (singleton)"""
        if cls._client is None:
            cls._client = MongoClient(
                config.get_mongo_uri(),
                tlsAllowInvalidCertificates=config.MONGO_TLS_ALLOW_INVALID
            )
        return cls._client
    
    @classmethod
    def get_db(cls) -> Database:
        """Get MongoDB database (singleton)"""
        if cls._db is None:
            client = cls.get_client()
            cls._db = client[config.get_db_name()]
        return cls._db
    
    @classmethod
    def close(cls):
        """Close MongoDB connection"""
        if cls._client:
            cls._client.close()
            cls._client = None
            cls._db = None


# Convenience function for tools
def get_db() -> Database:
    """Get MongoDB database instance"""
    return MongoDB.get_db()
