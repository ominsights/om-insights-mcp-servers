"""
SSM Layer Provider
==================

AWS SSM Parameter Store-backed layer provider.
Production-ready with Redis caching.

Usage:
    from shared_layer.feature import SSMLayerProvider
    from shared_layer.aws.adapters.ssm_adapter import SSMAdapter
    from shared_layer.cache.redis_cache import RedisCache
    
    ssm = SSMAdapter(ssm_client, logger)
    cache = RedisCache(redis_client, prefix="tools")
    
    provider = SSMLayerProvider(ssm, cache)
    tools = await provider.get_layer("/context-engine/tools/universal")
"""

from typing import List, Dict, Optional

from mcp_server.registry.feature.base import LayerProvider
from shared_layer.aws.adapters.ssm_adapter import SSMAdapter
from shared_layer.cache.base_cache import BaseCache


class SSMLayerProvider(LayerProvider):
    """
    AWS SSM Parameter Store-backed layer provider.
    
    Features:
    - Fetches layer data from SSM parameters
    - Redis caching with configurable TTL
    - Automatic cache invalidation on set
    
    SSM Parameter format:
    - Name: /context-engine/tools/universal
    - Value: '["get_business_info", "search_faqs", ...]' (JSON array)
    """
    
    def __init__(
        self,
        ssm_adapter: SSMAdapter,
        cache: Optional[BaseCache] = None,
        cache_ttl: int = 300,
        logger=None
    ):
        """
        Initialize SSM provider.
        
        Args:
            ssm_adapter: SSM adapter instance
            cache: Optional cache instance (Redis recommended)
            cache_ttl: Cache TTL in seconds (default: 5 minutes)
            logger: Optional logger instance
        """
        self.ssm = ssm_adapter
        self.cache = cache
        self.cache_ttl = cache_ttl
        self.logger = logger
    
    def _log(self, level: str, message: str):
        """Log message if logger is available"""
        if self.logger:
            getattr(self.logger, level, print)(message)
    
    def _cache_key(self, layer_path: str) -> str:
        """Generate cache key for a layer"""
        return f"layer:{layer_path}"
    
    async def get_layer(self, layer_path: str) -> List[str]:
        """
        Get features for a layer from SSM.
        
        Args:
            layer_path: SSM parameter name (e.g., "/context-engine/tools/universal")
        
        Returns:
            List of feature names
        """
        # Check cache first
        if self.cache:
            cache_key = self._cache_key(layer_path)
            cached = await self.cache.get(cache_key)
            if cached is not None:
                self._log("debug", f"SSMProvider cache hit: {layer_path}")
                return cached
        
        # Fetch from SSM
        features = self.ssm.get_parameter_json(layer_path, default=[])
        
        if not isinstance(features, list):
            self._log("warning", f"SSM parameter {layer_path} is not a list, got: {type(features)}")
            features = []
        
        # Cache the result
        if self.cache and features:
            cache_key = self._cache_key(layer_path)
            await self.cache.set(cache_key, features, ttl=self.cache_ttl)
            self._log("debug", f"SSMProvider cached: {layer_path} ({len(features)} features)")
        
        return features
    
    async def get_all_layers(self, base_path: str) -> Dict[str, List[str]]:
        """
        Get all layers under a base path.
        
        Args:
            base_path: SSM path prefix (e.g., "/context-engine/tools/")
        
        Returns:
            Dict of {layer_path: [features]}
        """
        # Fetch all parameters under path
        params = self.ssm.get_parameters_by_path(base_path, recursive=True)
        
        layers = {}
        for name, value in params.items():
            try:
                import json
                features = json.loads(value)
                if isinstance(features, list):
                    # Reconstruct full path
                    full_path = f"{base_path.rstrip('/')}/{name}"
                    layers[full_path] = features
            except (json.JSONDecodeError, TypeError):
                self._log("warning", f"Invalid JSON in SSM parameter: {name}")
        
        self._log("debug", f"SSMProvider fetched {len(layers)} layers from {base_path}")
        return layers
    
    async def set_layer(self, layer_path: str, features: List[str]) -> bool:
        """
        Set features for a layer in SSM.
        
        Args:
            layer_path: SSM parameter name
            features: List of feature names
        
        Returns:
            True if successful
        """
        success = self.ssm.put_parameter_json(
            layer_path,
            features,
            overwrite=True,
            description=f"Tool layer: {layer_path.split('/')[-1]}"
        )
        
        # Invalidate cache
        if success and self.cache:
            cache_key = self._cache_key(layer_path)
            await self.cache.delete(cache_key)
            self._log("debug", f"SSMProvider invalidated cache: {layer_path}")
        
        return success
    
    async def is_available(self) -> bool:
        """
        Check if SSM is accessible.
        
        Returns:
            True if SSM is available
        """
        try:
            # Try to get a known parameter or just check connectivity
            self.ssm.get_parameter("/context-engine/tools/universal", default=None)
            return True
        except Exception as e:
            self._log("debug", f"SSM not available: {e}")
            return False
    
    async def invalidate_cache(self, layer_path: Optional[str] = None) -> int:
        """
        Invalidate cached layer data.
        
        Args:
            layer_path: Specific layer to invalidate, or None for all
        
        Returns:
            Number of cache entries invalidated
        """
        if not self.cache:
            return 0
        
        if layer_path:
            cache_key = self._cache_key(layer_path)
            deleted = await self.cache.delete(cache_key)
            return 1 if deleted else 0
        else:
            # Invalidate all layer cache entries
            return await self.cache.invalidate_pattern("layer:*")
