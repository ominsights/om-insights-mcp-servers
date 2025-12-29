"""
Layer Provider Interface
========================

Abstract interface for fetching layer data.
Implementations can use SSM, files, databases, etc.
"""

from abc import ABC, abstractmethod
from typing import List, Optional


class LayerProvider(ABC):
    """
    Abstract interface for getting layer data.
    
    A "layer" is a list of features/tools that should be enabled
    for a particular scope (universal, domain, subdomain, etc.)
    
    Implementations:
    - SSMLayerProvider: Fetches from AWS SSM Parameter Store
    - FileLayerProvider: Fetches from local JSON file (dev fallback)
    """
    
    @abstractmethod
    async def get_layer(self, layer_path: str) -> List[str]:
        """
        Get features/tools for a layer.
        
        Args:
            layer_path: Path identifying the layer
                       (e.g., "/context-engine/tools/universal")
        
        Returns:
            List of feature/tool names enabled for this layer
        """
        pass
    
    @abstractmethod
    async def get_all_layers(self, base_path: str) -> dict:
        """
        Get all layers under a base path.
        
        Args:
            base_path: Base path prefix
                      (e.g., "/context-engine/tools/")
        
        Returns:
            Dict of {layer_path: [features]}
        """
        pass
    
    @abstractmethod
    async def set_layer(self, layer_path: str, features: List[str]) -> bool:
        """
        Set features for a layer.
        
        Args:
            layer_path: Path identifying the layer
            features: List of feature/tool names
        
        Returns:
            True if successful
        """
        pass
    
    @abstractmethod
    async def is_available(self) -> bool:
        """
        Check if this provider is available/configured.
        
        Returns:
            True if provider can be used
        """
        pass
