"""
Layered Feature Registry
========================

Core logic for computing enabled features from multiple layers.
Generic - works for tools, permissions, features, etc.

Usage:
    from shared_layer.feature import LayeredFeatureRegistry, SSMLayerProvider
    
    provider = SSMLayerProvider(ssm, cache)
    registry = LayeredFeatureRegistry(provider)
    
    # Compute enabled features for a business
    enabled = await registry.get_enabled_features(
        layers=[
            "/context-engine/tools/universal",
            "/context-engine/tools/food_beverage",
            "/context-engine/tools/food_beverage/cafe"
        ],
        additions=["custom_smoothie_builder"],
        exclusions=["reservations"]
    )
"""

from typing import List, Optional, Dict

from mcp_server.registry.feature.base import LayerProvider


class LayeredFeatureRegistry:
    """
    Computes enabled features by combining layers.
    
    Algorithm:
    1. Fetch features from each layer (cached)
    2. Union all layer features
    3. Add business-specific additions
    4. Remove business-specific exclusions
    5. Return final set
    
    This is the core computation logic - provider handles data fetching.
    """

    def __init__(self, provider: LayerProvider, fallback_provider: Optional[LayerProvider] = None, logger=None):
        """
        Initialize registry.
        
        Args:
            provider: Primary layer provider (e.g., SSMLayerProvider)
            fallback_provider: Fallback provider if primary fails (e.g., FileLayerProvider)
            logger: Optional logger instance
        """
        self.provider = provider
        self.fallback_provider = fallback_provider
        self.logger = logger

    def _log(self, level: str, message: str):
        """Log message if logger is available"""
        if self.logger:
            getattr(self.logger, level, print)(message)

    async def _get_provider(self) -> LayerProvider:
        """Get available provider (primary or fallback)"""
        if await self.provider.is_available():
            return self.provider

        if self.fallback_provider and await self.fallback_provider.is_available():
            self._log("warning", "Primary provider unavailable, using fallback")
            return self.fallback_provider

        self._log("error", "No layer provider available")
        return self.provider  # Return primary anyway, will return empty lists

    async def get_enabled_features(self, layers: List[str], additions: Optional[List[str]] = None,
            exclusions: Optional[List[str]] = None) -> List[str]:
        """
        Compute enabled features from layers + overrides.
        
        Args:
            layers: List of layer paths to combine
                   (e.g., ["/context-engine/tools/universal", "/context-engine/tools/food_beverage"])
            additions: Features to add (business-specific)
            exclusions: Features to remove (business-specific)
        
        Returns:
            List of enabled feature names
        """
        provider = await self._get_provider()

        # Collect features from all layers
        all_features = set()

        for layer_path in layers:
            try:
                layer_features = await provider.get_layer(layer_path)
                all_features.update(layer_features)
                self._log("debug", f"Layer {layer_path}: {len(layer_features)} features")
            except Exception as e:
                self._log("error", f"Error fetching layer {layer_path}: {e}")

        # Add business-specific additions
        if additions:
            all_features.update(additions)
            self._log("debug", f"Added {len(additions)} custom features")

        # Remove business-specific exclusions
        if exclusions:
            all_features -= set(exclusions)
            self._log("debug", f"Removed {len(exclusions)} excluded features")

        result = sorted(list(all_features))
        self._log("debug", f"Final enabled features: {len(result)}")

        return result

    async def get_layer_features(self, layer_path: str) -> List[str]:
        """
        Get features for a single layer.
        
        Args:
            layer_path: Layer path
        
        Returns:
            List of feature names
        """
        provider = await self._get_provider()
        return await provider.get_layer(layer_path)

    async def set_layer_features(self, layer_path: str, features: List[str]) -> bool:
        """
        Set features for a layer.
        
        Args:
            layer_path: Layer path
            features: List of feature names
        
        Returns:
            True if successful
        """
        provider = await self._get_provider()
        return await provider.set_layer(layer_path, features)

    async def get_all_layers(self, base_path: str) -> Dict[str, List[str]]:
        """
        Get all layers under a base path.
        
        Args:
            base_path: Base path prefix
        
        Returns:
            Dict of {layer_path: [features]}
        """
        provider = await self._get_provider()
        return await provider.get_all_layers(base_path)

    def build_layer_paths(self, base_path: str, domain: str, subdomain: Optional[str] = None) -> List[str]:
        """
        Build layer paths for a business based on domain/subdomain.
        
        Helper method to construct standard layer paths.
        
        Args:
            base_path: Base path (e.g., "/context-engine/tools")
            domain: Business domain (e.g., "food_beverage")
            subdomain: Optional subdomain (e.g., "cafe")
        
        Returns:
            List of layer paths in order of precedence
        """
        base = base_path.rstrip("/")

        paths = [f"{base}/universal", f"{base}/{domain}", ]

        if subdomain:
            paths.append(f"{base}/{domain}/{subdomain}")

        return paths
