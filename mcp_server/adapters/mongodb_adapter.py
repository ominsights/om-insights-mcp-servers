"""
MongoDB Adapter
===============

Adapter for fetching data from MongoDB (our primary database).
Handles various document structures and nested data.

Supported Patterns:
- Direct document fetch by _id
- Nested data within documents (e.g., menu within business_data)
- Pattern-based IDs for static resources (e.g., {business}_faqs)
"""

from typing import Dict, List, Any, Optional

from mcp_server.adapters.base import BaseDataSourceAdapter, AdapterConfig
from mcp_server.infrastructure.database import get_db


class MongoDBAdapter(BaseDataSourceAdapter):
    """
    Adapter for MongoDB data source.
    
    Configuration Options:
    - collection: MongoDB collection name
    - id_field: Field used as document ID (default: "_id")
    - nested_path: Path to nested data (e.g., "menu" or "data.items")
    - id_pattern: Pattern for document ID (e.g., "{business_short_id}_faqs")
    """
    
    async def fetch_data(
        self,
        config: AdapterConfig,
        business_config: Any
    ) -> List[Dict[str, Any]]:
        """
        Fetch data from MongoDB.
        
        Handles three patterns:
        1. Pattern-based IDs (for static resources)
        2. Nested data within a document
        3. Direct document fetch
        """
        db = get_db()
        source_config = config.source_config
        collection = source_config.get("collection", "business_data")
        
        # Pattern 1: Pattern-based IDs (e.g., "drunken_monkey_faqs")
        if "id_pattern" in source_config:
            return await self._fetch_by_pattern(
                db, collection, source_config, business_config
            )
        
        # Pattern 2: Nested data within a document
        if "nested_path" in source_config:
            return await self._fetch_nested(
                db, collection, source_config, business_config
            )
        
        # Pattern 3: Direct document fetch
        return await self._fetch_direct(
            db, collection, business_config.business_id
        )
    
    async def fetch_single(
        self,
        config: AdapterConfig,
        business_config: Any,
        item_id: str
    ) -> Optional[Dict[str, Any]]:
        """Fetch a single document from MongoDB by ID."""
        db = get_db()
        collection = config.source_config.get("collection", "business_data")
        return db[collection].find_one({"_id": item_id})
    
    async def _fetch_by_pattern(
        self,
        db,
        collection: str,
        source_config: Dict,
        business_config: Any
    ) -> List[Dict[str, Any]]:
        """
        Fetch document using pattern-based ID.
        
        Example: id_pattern = "{business_short_id}_faqs"
        For business "drunken_monkey_hyd_001" → "drunken_monkey_faqs"
        """
        # Extract short ID (remove location suffix)
        business_short_id = business_config.business_id.replace("_hyd_001", "")
        doc_id = source_config["id_pattern"].format(
            business_short_id=business_short_id
        )
        
        doc = db[collection].find_one({"_id": doc_id})
        
        if not doc:
            return []
        
        # Extract content
        content = doc.get("content", [])
        
        # Handle dict content (convert to list of key-value pairs)
        if isinstance(content, dict):
            return [{"key": k, "value": v} for k, v in content.items()]
        
        return content if isinstance(content, list) else [content]
    
    async def _fetch_nested(
        self,
        db,
        collection: str,
        source_config: Dict,
        business_config: Any
    ) -> List[Dict[str, Any]]:
        """
        Fetch nested data within a document.
        
        Example: nested_path = "menu"
        Fetches business_data document and extracts the "menu" field.
        """
        doc = db[collection].find_one({"_id": business_config.business_id})
        
        if not doc:
            return []
        
        # Navigate to nested path (supports dot notation: "data.items")
        nested_data = doc
        for path_part in source_config["nested_path"].split("."):
            nested_data = nested_data.get(path_part, {})
        
        # Flatten nested menu structure (category → items)
        if isinstance(nested_data, dict):
            items = []
            for category, category_items in nested_data.items():
                if isinstance(category_items, list):
                    for item in category_items:
                        item["category"] = category
                        items.append(item)
            return items
        
        return nested_data if isinstance(nested_data, list) else []
    
    async def _fetch_direct(
        self,
        db,
        collection: str,
        business_id: str
    ) -> List[Dict[str, Any]]:
        """Fetch document directly by business_id."""
        doc = db[collection].find_one({"_id": business_id})
        return [doc] if doc else []
    
    def validate_config(self, source_config: Dict[str, Any]) -> bool:
        """Validate MongoDB source configuration."""
        if "collection" not in source_config:
            raise ValueError("MongoDB adapter requires 'collection' in config")
        return True
    
    async def health_check(self, source_config: Dict[str, Any]) -> bool:
        """Check if MongoDB is accessible."""
        try:
            db = get_db()
            db.command("ping")
            return True
        except Exception:
            return False
