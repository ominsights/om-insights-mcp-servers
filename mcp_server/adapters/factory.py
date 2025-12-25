"""
Adapter Factory
===============

Factory for creating and managing data source adapters.
Implements the Factory Pattern for adapter instantiation.

Usage:
    adapter = AdapterFactory.get_adapter("mongodb")
    data = await adapter.fetch_data(config, business_config)
"""

from typing import Dict, Type

from mcp_server.adapters.base import BaseDataSourceAdapter
from mcp_server.adapters.mongodb_adapter import MongoDBAdapter
from mcp_server.adapters.api_adapter import ExternalAPIAdapter
from mcp_server.adapters.file_adapter import FileUploadAdapter
from mcp_server.registry.domain_registry import DataSourceType


class AdapterFactory:
    """
    Factory for creating data source adapters.
    
    Supports:
    - MongoDB (our database)
    - External APIs (business's own API)
    - File uploads (S3, local, GCS)
    
    Extensible:
    - Register custom adapters with register_adapter()
    """
    
    # Registry of adapter classes
    _adapters: Dict[str, Type[BaseDataSourceAdapter]] = {
        DataSourceType.MONGODB: MongoDBAdapter,
        DataSourceType.EXTERNAL_API: ExternalAPIAdapter,
        DataSourceType.FILE_UPLOAD: FileUploadAdapter,
    }
    
    # Singleton instances (lazy initialization)
    _instances: Dict[str, BaseDataSourceAdapter] = {}
    
    @classmethod
    def get_adapter(cls, source_type: str) -> BaseDataSourceAdapter:
        """
        Get an adapter instance for the given source type.
        
        Args:
            source_type: Type of data source (mongodb, external_api, file_upload)
        
        Returns:
            Adapter instance
        
        Raises:
            ValueError: If no adapter registered for source type
        """
        if source_type not in cls._adapters:
            raise ValueError(
                f"No adapter registered for source type: {source_type}. "
                f"Available types: {list(cls._adapters.keys())}"
            )
        
        # Lazy instantiation (singleton per type)
        if source_type not in cls._instances:
            cls._instances[source_type] = cls._adapters[source_type]()
        
        return cls._instances[source_type]
    
    @classmethod
    def register_adapter(
        cls,
        source_type: str,
        adapter_class: Type[BaseDataSourceAdapter]
    ) -> None:
        """
        Register a custom adapter.
        
        Args:
            source_type: Unique identifier for this source type
            adapter_class: Class that implements BaseDataSourceAdapter
        
        Example:
            class MyCustomAdapter(BaseDataSourceAdapter):
                ...
            
            AdapterFactory.register_adapter("my_custom", MyCustomAdapter)
        """
        if not issubclass(adapter_class, BaseDataSourceAdapter):
            raise TypeError(
                f"Adapter class must inherit from BaseDataSourceAdapter"
            )
        
        cls._adapters[source_type] = adapter_class
        
        # Clear cached instance if exists
        cls._instances.pop(source_type, None)
    
    @classmethod
    def list_adapters(cls) -> Dict[str, str]:
        """
        List all registered adapters.
        
        Returns:
            Dictionary of source_type -> adapter class name
        """
        return {
            source_type: adapter_class.__name__
            for source_type, adapter_class in cls._adapters.items()
        }
    
    @classmethod
    def is_registered(cls, source_type: str) -> bool:
        """Check if an adapter is registered for the given source type."""
        return source_type in cls._adapters
