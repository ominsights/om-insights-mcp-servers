"""
File Layer Provider
===================

Local JSON file-based layer provider for development.
Fallback when SSM is not available.

Usage:
    from shared_layer.feature import FileLayerProvider
    
    provider = FileLayerProvider("config/tools_fallback.json")
    tools = await provider.get_layer("universal")
"""

import json
import os
from typing import List, Dict, Optional

from mcp_server.registry.feature.base import LayerProvider


class FileLayerProvider(LayerProvider):
    """
    Local JSON file-based layer provider.
    
    File format:
    {
        "universal": ["tool1", "tool2"],
        "food_beverage": ["tool3"],
        "food_beverage/cafe": ["tool4", "tool5"]
    }
    
    Layer paths are simplified (no prefix needed).
    """
    
    def __init__(self, file_path: str, logger=None):
        """
        Initialize file provider.
        
        Args:
            file_path: Path to JSON config file
            logger: Optional logger instance
        """
        self.file_path = file_path
        self.logger = logger
        self._cache: Optional[Dict[str, List[str]]] = None
        self._last_modified: float = 0
    
    def _log(self, level: str, message: str):
        """Log message if logger is available"""
        if self.logger:
            getattr(self.logger, level, print)(message)
    
    def _load_config(self) -> Dict[str, List[str]]:
        """Load config from file, with caching based on modification time"""
        try:
            if not os.path.exists(self.file_path):
                self._log("warning", f"Config file not found: {self.file_path}")
                return {}
            
            # Check if file was modified
            mtime = os.path.getmtime(self.file_path)
            if self._cache is not None and mtime <= self._last_modified:
                return self._cache
            
            # Load fresh
            with open(self.file_path, "r") as f:
                self._cache = json.load(f)
                self._last_modified = mtime
                self._log("debug", f"Loaded config from {self.file_path}")
                return self._cache
                
        except json.JSONDecodeError as e:
            self._log("error", f"Invalid JSON in {self.file_path}: {e}")
            return {}
        except Exception as e:
            self._log("error", f"Error loading config: {e}")
            return {}
    
    def _normalize_path(self, layer_path: str) -> str:
        """
        Normalize layer path to match file keys.
        
        Removes common prefixes like "/context-engine/tools/"
        """
        # Remove leading slash
        path = layer_path.lstrip("/")
        
        # Remove common prefixes
        prefixes = ["context-engine/tools/", "context-engine/", "tools/"]
        for prefix in prefixes:
            if path.startswith(prefix):
                path = path[len(prefix):]
                break
        
        return path
    
    async def get_layer(self, layer_path: str) -> List[str]:
        """
        Get features for a layer.
        
        Args:
            layer_path: Layer path (e.g., "/context-engine/tools/universal" or "universal")
        
        Returns:
            List of feature names
        """
        config = self._load_config()
        normalized = self._normalize_path(layer_path)
        
        features = config.get(normalized, [])
        self._log("debug", f"FileProvider: {normalized} -> {len(features)} features")
        return features
    
    async def get_all_layers(self, base_path: str) -> Dict[str, List[str]]:
        """
        Get all layers.
        
        Args:
            base_path: Ignored for file provider (returns all)
        
        Returns:
            Dict of all layers
        """
        return self._load_config()
    
    async def set_layer(self, layer_path: str, features: List[str]) -> bool:
        """
        Set features for a layer (updates file).
        
        Args:
            layer_path: Layer path
            features: List of feature names
        
        Returns:
            True if successful
        """
        try:
            config = self._load_config()
            normalized = self._normalize_path(layer_path)
            
            config[normalized] = features
            
            # Write back to file
            with open(self.file_path, "w") as f:
                json.dump(config, f, indent=2)
            
            # Invalidate cache
            self._cache = None
            self._log("info", f"FileProvider: Updated {normalized} with {len(features)} features")
            return True
            
        except Exception as e:
            self._log("error", f"Error saving config: {e}")
            return False
    
    async def is_available(self) -> bool:
        """
        Check if config file exists.
        
        Returns:
            True if file exists
        """
        return os.path.exists(self.file_path)
