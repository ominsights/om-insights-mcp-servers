"""
Feature Enablement System
=========================

Provides layered feature/tool enablement for multi-tenant applications.

Components:
- LayerProvider: Interface for fetching layer data
- LayeredFeatureRegistry: Computes enabled features from layers
- SSMLayerProvider: AWS SSM-backed provider (production)
- MongoDBLayerProvider: MongoDB-backed provider (alternative)
- FileLayerProvider: Local JSON fallback (development)

Usage:
    from mcp_server.registry.feature import LayeredFeatureRegistry, SSMLayerProvider
    
    provider = SSMLayerProvider(ssm_adapter, cache)
    registry = LayeredFeatureRegistry(provider)
    
    enabled = await registry.get_enabled_features(
        layers=["/context-engine/tools/universal", "/context-engine/tools/food_beverage"],
        additions=["custom_tool"],
        exclusions=["disabled_tool"]
    )
"""

from mcp_server.registry.feature.base import LayerProvider
from mcp_server.registry.layered_registry import LayeredFeatureRegistry
from mcp_server.registry.feature.ssm_provider import SSMLayerProvider
from mcp_server.registry.feature.mongodb_provider import MongoDBLayerProvider
from mcp_server.registry.feature.file_provider import FileLayerProvider

__all__ = [
    "LayerProvider",
    "LayeredFeatureRegistry",
    "SSMLayerProvider",
    "MongoDBLayerProvider",
    "FileLayerProvider",
]
