"""
Base Adapter Interface
======================

Abstract base class that all data source adapters must implement.
This ensures consistent behavior across all adapter types.

Design Pattern: Strategy Pattern
- Each adapter implements the same interface
- Adapters can be swapped without changing tool code
- Easy to add new data source types
"""

from abc import ABC, abstractmethod
from typing import Dict, List, Any, Optional
from dataclasses import dataclass


@dataclass
class AdapterConfig:
    """Configuration passed to adapters"""
    business_id: str
    data_type: str
    source_config: Dict[str, Any]
    filters: Optional[Dict[str, Any]] = None


class BaseDataSourceAdapter(ABC):
    """
    Abstract base class for all data source adapters.
    
    All adapters must implement:
    - fetch_data(): Fetch multiple items
    - fetch_single(): Fetch a single item by ID
    
    Optional overrides:
    - validate_config(): Validate source configuration
    - health_check(): Check if data source is accessible
    """
    
    @abstractmethod
    async def fetch_data(
        self,
        config: AdapterConfig,
        business_config: Any  # BusinessConfig from registry
    ) -> List[Dict[str, Any]]:
        """
        Fetch data from the source.
        
        Args:
            config: Adapter configuration with business_id, data_type, source_config
            business_config: Full business configuration from registry
        
        Returns:
            List of data items as dictionaries
        """
        pass
    
    @abstractmethod
    async def fetch_single(
        self,
        config: AdapterConfig,
        business_config: Any,
        item_id: str
    ) -> Optional[Dict[str, Any]]:
        """
        Fetch a single item by ID.
        
        Args:
            config: Adapter configuration
            business_config: Full business configuration
            item_id: ID of the item to fetch
        
        Returns:
            Single item as dictionary, or None if not found
        """
        pass
    
    def validate_config(self, source_config: Dict[str, Any]) -> bool:
        """
        Validate the source configuration.
        Override in subclasses for specific validation.
        
        Args:
            source_config: Configuration for this data source
        
        Returns:
            True if valid, raises ValueError if invalid
        """
        return True
    
    async def health_check(self, source_config: Dict[str, Any]) -> bool:
        """
        Check if the data source is accessible.
        Override in subclasses for specific health checks.
        
        Args:
            source_config: Configuration for this data source
        
        Returns:
            True if healthy, False otherwise
        """
        return True
