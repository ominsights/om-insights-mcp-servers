"""
Data Cache
==========

In-memory caching layer for adapter responses.
Reduces database/API calls for frequently accessed data.

Features:
- TTL-based expiration
- Per-business, per-data-type caching
- Cache invalidation support
"""

from typing import Dict, Any, Optional
from datetime import datetime, timedelta
import json
import hashlib


class DataCache:
    """
    Simple in-memory cache with TTL (Time To Live).
    
    Cache keys are generated from:
    - business_id
    - data_type
    - optional filters/params
    
    Usage:
        # Check cache
        data = DataCache.get("business_123", "menu")
        
        # Set cache
        DataCache.set("business_123", "menu", menu_items, ttl=300)
        
        # Invalidate
        DataCache.invalidate("business_123", "menu")
    """
    
    _cache: Dict[str, Dict[str, Any]] = {}
    _default_ttl: int = 300  # 5 minutes
    
    @classmethod
    def _generate_key(
        cls,
        business_id: str,
        data_type: str,
        params: Optional[Dict] = None
    ) -> str:
        """
        Generate a unique cache key.
        
        Args:
            business_id: Business identifier
            data_type: Type of data (menu, faqs, etc.)
            params: Optional parameters/filters
        
        Returns:
            MD5 hash as cache key
        """
        param_str = json.dumps(params or {}, sort_keys=True)
        key_string = f"{business_id}:{data_type}:{param_str}"
        return hashlib.md5(key_string.encode()).hexdigest()
    
    @classmethod
    def get(
        cls,
        business_id: str,
        data_type: str,
        params: Optional[Dict] = None
    ) -> Optional[Any]:
        """
        Get cached data if not expired.
        
        Args:
            business_id: Business identifier
            data_type: Type of data
            params: Optional parameters used in the original request
        
        Returns:
            Cached data or None if not found/expired
        """
        key = cls._generate_key(business_id, data_type, params)
        
        if key not in cls._cache:
            return None
        
        entry = cls._cache[key]
        
        # Check expiration
        if datetime.utcnow() > entry["expires_at"]:
            del cls._cache[key]
            return None
        
        return entry["data"]
    
    @classmethod
    def set(
        cls,
        business_id: str,
        data_type: str,
        data: Any,
        ttl: Optional[int] = None,
        params: Optional[Dict] = None
    ) -> None:
        """
        Cache data with TTL.
        
        Args:
            business_id: Business identifier
            data_type: Type of data
            data: Data to cache
            ttl: Time to live in seconds (default: 300)
            params: Optional parameters used in the request
        """
        key = cls._generate_key(business_id, data_type, params)
        ttl = ttl or cls._default_ttl
        
        cls._cache[key] = {
            "data": data,
            "expires_at": datetime.utcnow() + timedelta(seconds=ttl),
            "created_at": datetime.utcnow()
        }
    
    @classmethod
    def invalidate(
        cls,
        business_id: str,
        data_type: Optional[str] = None
    ) -> int:
        """
        Invalidate cache entries for a business.
        
        Args:
            business_id: Business identifier
            data_type: Optional - invalidate only this data type
        
        Returns:
            Number of entries invalidated
        """
        keys_to_delete = []
        
        for key in cls._cache:
            # Keys contain business_id in the hash input
            # We need to check the stored metadata or regenerate
            # For simplicity, we'll iterate and check
            entry = cls._cache[key]
            if "business_id" in entry and entry["business_id"] == business_id:
                if data_type is None or entry.get("data_type") == data_type:
                    keys_to_delete.append(key)
        
        # Alternative: invalidate by key pattern (less precise but faster)
        # This works because business_id is part of the key generation
        for key in list(cls._cache.keys()):
            if business_id in str(cls._cache.get(key, {})):
                if data_type is None:
                    keys_to_delete.append(key)
        
        # Remove duplicates and delete
        keys_to_delete = list(set(keys_to_delete))
        for key in keys_to_delete:
            cls._cache.pop(key, None)
        
        return len(keys_to_delete)
    
    @classmethod
    def clear(cls) -> int:
        """
        Clear all cache entries.
        
        Returns:
            Number of entries cleared
        """
        count = len(cls._cache)
        cls._cache.clear()
        return count
    
    @classmethod
    def stats(cls) -> Dict[str, Any]:
        """
        Get cache statistics.
        
        Returns:
            Dictionary with cache stats
        """
        now = datetime.utcnow()
        expired = sum(
            1 for entry in cls._cache.values()
            if now > entry["expires_at"]
        )
        
        return {
            "total_entries": len(cls._cache),
            "expired_entries": expired,
            "active_entries": len(cls._cache) - expired,
            "default_ttl": cls._default_ttl
        }
    
    @classmethod
    def set_default_ttl(cls, ttl: int) -> None:
        """Set the default TTL for new cache entries."""
        cls._default_ttl = ttl
