"""
MCP Server Configuration
Centralized configuration for database connections and server settings
"""

import os
from typing import Optional


class MCPConfig:
    """Configuration for MCP Server"""
    
    # Server Settings
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    RELOAD: bool = True
    
    # MongoDB Configuration
    MONGO_URI: str = os.getenv(
        "MONGO_URI",
        "mongodb+srv://ominsights1:xIbYfjmt4lvQebmP@ominsightscluster1.x9cy7ib.mongodb.net/"
    )
    MONGO_DB_NAME: str = "summarization"
    MONGO_TLS_ALLOW_INVALID: bool = True
    
    # Default Business ID (for testing)
    DEFAULT_BUSINESS_ID: str = "drunken_monkey_hyd_001"
    
    # CORS Settings
    CORS_ORIGINS: list = ["*"]  # Configure for production
    
    @classmethod
    def get_mongo_uri(cls) -> str:
        """Get MongoDB connection URI"""
        return cls.MONGO_URI
    
    @classmethod
    def get_db_name(cls) -> str:
        """Get MongoDB database name"""
        return cls.MONGO_DB_NAME


# Singleton config instance
config = MCPConfig()
