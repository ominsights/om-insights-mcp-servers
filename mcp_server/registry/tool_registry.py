"""
Tool Registry
=============

MCP-specific tool enablement using the shared LayeredFeatureRegistry.
Determines which tools are available for each business.

Supports multiple providers:
- SSM (production with AWS)
- MongoDB (production without AWS)
- File (local development)

Usage:
    from mcp_server.registry.tool_registry import ToolRegistry
    
    # Initialize with MongoDB (recommended)
    await ToolRegistry.initialize(mongodb_db=db)
    
    # Or with SSM
    await ToolRegistry.initialize(ssm_client=ssm)
    
    # Get enabled tools for a business
    tools = await ToolRegistry.get_enabled_tools(
        business_id="drunken_monkey_hyd_001",
        domain="food_beverage",
        subdomain="cafe"
    )
"""

import os
from typing import List, Optional, Dict

from mcp_server.registry.feature import (
    LayeredFeatureRegistry,
    SSMLayerProvider,
    MongoDBLayerProvider,
    FileLayerProvider
)


class ToolRegistry:
    """
    MCP tool enablement registry.
    
    Uses LayeredFeatureRegistry to compute enabled tools based on:
    1. Universal tools (all businesses)
    2. Domain tools (food_beverage, retail, etc.)
    3. Subdomain tools (cafe, restaurant, etc.)
    4. Business-specific additions/exclusions
    
    Provider priority:
    1. SSM (if ssm_client provided)
    2. MongoDB (if mongodb_db provided)
    3. File (fallback)
    """

    # Base path for tool layers
    BASE_PATH = "/context-engine/tools"

    # Fallback config file path
    FALLBACK_CONFIG = os.path.join(os.path.dirname(__file__), "..", "config", "tools_fallback.json")

    # Singleton instances
    _registry: Optional[LayeredFeatureRegistry] = None
    _initialized: bool = False
    _logger = None
    _provider_type: str = "file"

    @classmethod
    async def initialize(
        cls,
        ssm_client=None,
        mongodb_db=None,
        redis_client=None,
        logger=None,
        fallback_path: Optional[str] = None
    ):
        """
        Initialize the tool registry.
        
        Provider selection (in order of priority):
        1. SSM if ssm_client provided
        2. MongoDB if mongodb_db provided
        3. File fallback
        
        Args:
            ssm_client: boto3 SSM client (optional)
            mongodb_db: MongoDB database instance (optional)
            redis_client: Async Redis client for caching (optional)
            logger: Logger instance
            fallback_path: Path to fallback JSON config
        """
        cls._logger = logger
        
        # Create cache if Redis provided
        cache = None
        if redis_client:
            from shared_layer.cache.redis_cache import RedisCache
            cache = RedisCache(
                redis_client,
                prefix="context-engine:tools",
                default_ttl=300,
                logger=logger
            )

        # Create file fallback provider (always available)
        config_path = fallback_path or cls.FALLBACK_CONFIG
        file_provider = FileLayerProvider(config_path, logger)

        # Determine primary provider
        primary_provider = None
        
        # Option 1: SSM (AWS production)
        if ssm_client is not None:
            from shared_layer.aws.adapters.ssm_adapter import SSMAdapter
            ssm_adapter = SSMAdapter(ssm_client, logger)
            primary_provider = SSMLayerProvider(ssm_adapter, cache, logger=logger)
            cls._provider_type = "ssm"
            cls._log("info", "ToolRegistry using SSM provider")
        
        # Option 2: MongoDB (non-AWS production)
        elif mongodb_db is not None:
            primary_provider = MongoDBLayerProvider(mongodb_db, cache, logger=logger)
            cls._provider_type = "mongodb"
            cls._log("info", "ToolRegistry using MongoDB provider")
        
        # Option 3: File fallback (development)
        else:
            cls._provider_type = "file"
            cls._log("info", "ToolRegistry using File provider (fallback)")

        # Create registry
        if primary_provider:
            cls._registry = LayeredFeatureRegistry(
                provider=primary_provider,
                fallback_provider=file_provider,
                logger=logger
            )
        else:
            cls._registry = LayeredFeatureRegistry(
                provider=file_provider,
                logger=logger
            )

        cls._initialized = True
        cls._log("info", f"ToolRegistry initialized with {cls._provider_type} provider")

    @classmethod
    def _log(cls, level: str, message: str):
        """Log message if logger is available"""
        if cls._logger:
            getattr(cls._logger, level, print)(message)

    @classmethod
    def _ensure_initialized(cls):
        """Ensure registry is initialized"""
        if not cls._initialized:
            raise RuntimeError("ToolRegistry not initialized. Call initialize() first.")

    @classmethod
    def get_provider_type(cls) -> str:
        """Get the current provider type (ssm, mongodb, or file)"""
        return cls._provider_type

    @classmethod
    async def get_enabled_tools(
        cls,
        business_id: str,
        domain: str,
        subdomain: str,
        custom_tools: Optional[List[str]] = None,
        disabled_tools: Optional[List[str]] = None
    ) -> List[str]:
        """
        Get enabled tools for a business.
        
        Args:
            business_id: Business identifier
            domain: Business domain (e.g., "food_beverage")
            subdomain: Business subdomain (e.g., "cafe")
            custom_tools: Business-specific tool additions
            disabled_tools: Business-specific tool exclusions
        
        Returns:
            List of enabled tool names
        """
        cls._ensure_initialized()

        # Build layer paths
        layers = cls._registry.build_layer_paths(cls.BASE_PATH, domain, subdomain)

        # Get enabled tools
        tools = await cls._registry.get_enabled_features(
            layers=layers,
            additions=custom_tools or [],
            exclusions=disabled_tools or []
        )

        cls._log("debug", f"Business {business_id}: {len(tools)} tools enabled")
        return tools

    @classmethod
    async def get_enabled_tools_for_config(cls, business_config) -> List[str]:
        """
        Get enabled tools using BusinessConfig object.
        
        Args:
            business_config: BusinessConfig instance
        
        Returns:
            List of enabled tool names
        """
        return await cls.get_enabled_tools(
            business_id=business_config.business_id,
            domain=business_config.domain,
            subdomain=business_config.subdomain,
            custom_tools=getattr(business_config, 'custom_tools', []),
            disabled_tools=getattr(business_config, 'disabled_tools', [])
        )

    @classmethod
    async def is_tool_enabled(
        cls,
        business_id: str,
        tool_name: str,
        domain: str,
        subdomain: str,
        custom_tools: Optional[List[str]] = None,
        disabled_tools: Optional[List[str]] = None
    ) -> bool:
        """
        Check if a specific tool is enabled for a business.
        
        Args:
            business_id: Business identifier
            tool_name: Tool name to check
            domain: Business domain
            subdomain: Business subdomain
            custom_tools: Business-specific additions
            disabled_tools: Business-specific exclusions
        
        Returns:
            True if tool is enabled
        """
        enabled = await cls.get_enabled_tools(
            business_id, domain, subdomain, custom_tools, disabled_tools
        )
        return tool_name in enabled

    @classmethod
    async def get_layer_tools(cls, layer_path: str) -> List[str]:
        """
        Get tools for a specific layer.
        
        Args:
            layer_path: Layer path (e.g., "universal", "food_beverage/cafe")
        
        Returns:
            List of tool names in that layer
        """
        cls._ensure_initialized()
        return await cls._registry.get_layer_features(layer_path)

    @classmethod
    async def set_layer_tools(cls, layer_path: str, tools: List[str]) -> bool:
        """
        Set tools for a layer.
        
        Args:
            layer_path: Layer path
            tools: List of tool names
        
        Returns:
            True if successful
        """
        cls._ensure_initialized()
        return await cls._registry.set_layer_features(layer_path, tools)

    @classmethod
    async def get_all_layers(cls) -> Dict[str, List[str]]:
        """
        Get all tool layers.
        
        Returns:
            Dict of {layer_path: [tools]}
        """
        cls._ensure_initialized()
        return await cls._registry.get_all_layers(cls.BASE_PATH)

    @classmethod
    def get_universal_path(cls) -> str:
        """Get path for universal tools layer"""
        return f"{cls.BASE_PATH}/universal"

    @classmethod
    def get_domain_path(cls, domain: str) -> str:
        """Get path for domain tools layer"""
        return f"{cls.BASE_PATH}/{domain}"

    @classmethod
    def get_subdomain_path(cls, domain: str, subdomain: str) -> str:
        """Get path for subdomain tools layer"""
        return f"{cls.BASE_PATH}/{domain}/{subdomain}"
