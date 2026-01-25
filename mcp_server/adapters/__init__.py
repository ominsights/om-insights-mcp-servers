"""
Adapters Module
===============

Data source adapters that abstract data fetching from various sources.
Tools use adapters instead of directly accessing data sources.

Architecture:
    ┌─────────────────────────────────────────────────────────┐
    │                      DataAdapter                         │
    │  (Main interface - tools import this)                    │
    └─────────────────────────┬───────────────────────────────┘
                              │
    ┌─────────────────────────┼───────────────────────────────┐
    │                   AdapterFactory                         │
    │  (Creates appropriate adapter based on source type)      │
    └─────────────────────────┬───────────────────────────────┘
                              │
    ┌─────────────┬───────────┼───────────┬───────────────────┐
    │             │           │           │                    │
    ▼             ▼           ▼           ▼                    │
┌─────────┐ ┌─────────┐ ┌─────────┐ ┌─────────┐              │
│ MongoDB │ │   API   │ │  File   │ │ Custom  │              │
│ Adapter │ │ Adapter │ │ Adapter │ │ Adapter │              │
└─────────┘ └─────────┘ └─────────┘ └─────────┘              │
                              │                                │
    ┌─────────────────────────┼───────────────────────────────┘
    │                    DataCache                             │
    │  (Caching layer for all adapters)                        │
    └─────────────────────────────────────────────────────────┘

Components:
- base.py: Abstract base class (interface) for all adapters
- mongodb_adapter.py: Adapter for MongoDB data source
- api_adapter.py: Adapter for external REST APIs
- file_adapter.py: Adapter for file-based data (S3, local)
- cache.py: In-memory caching with TTL
- factory.py: Factory for creating adapters
- data_adapter.py: Main interface used by tools

Usage:
    from mcp_server.adapters import DataAdapter
    
    # Fetch data (source-agnostic)
    menu = await DataAdapter.get_menu("business_123")
    faqs = await DataAdapter.get_faqs("business_123", query="wifi")
"""

from mcp_server.adapters.data_adapter import DataAdapter
from mcp_server.adapters.base import BaseDataSourceAdapter, AdapterConfig
from mcp_server.adapters.factory import AdapterFactory
from mcp_server.adapters.cache import DataCache

__all__ = [
    "DataAdapter",
    "BaseDataSourceAdapter",
    "AdapterConfig",
    "AdapterFactory",
    "DataCache",
]
