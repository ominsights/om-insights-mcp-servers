# MCP Server Project Structure

## Overview

Native MCP server using the official MCP Python SDK.
Designed for horizontal and vertical scaling to 100s of tools.

## Directory Structure

```
mcp_server/
├── app.py                      # MCP server entry point (native SDK)
│
├── registry/                   # 📋 CONFIGURATION LAYER
│   ├── domain_registry.py      # Domain definitions (F&B, Retail, Services)
│   └── business_registry.py    # Business configurations
│
├── adapters/                   # 🔌 DATA ACCESS LAYER
│   ├── base.py                 # Abstract adapter interface
│   ├── mongodb_adapter.py      # MongoDB data source
│   ├── api_adapter.py          # External REST API
│   ├── file_adapter.py         # File uploads (S3, local)
│   ├── cache.py                # In-memory caching with TTL
│   ├── factory.py              # Adapter factory pattern
│   └── data_adapter.py         # Main interface for tools
│
├── infrastructure/             # ⚙️ INFRASTRUCTURE LAYER
│   ├── config.py               # Centralized configuration
│   └── database.py             # MongoDB client singleton
│
└── tools/                      # 🔧 BUSINESS LOGIC LAYER
    ├── __init__.py             # Auto-discovery and exports
    ├── base.py                 # BaseTool class and registry
    ├── universal/              # Tools for ALL domains
    │   ├── business_info.py    # get_business_info
    │   ├── faqs.py             # search_faqs
    │   ├── policies.py         # get_policies
    │   └── promotions.py       # get_promotions
    ├── food_beverage/          # Food & Beverage domain
    │   └── menu.py             # search_menu
    ├── retail/                 # Retail domain (future)
    ├── services/               # Services domain (future)
    └── healthcare/             # Healthcare domain (future)
```

## Data Flow

```
MCP Client → MCP Server (app.py) → Tool Instance → DataAdapter → Adapter → Data Source
                                       ↓
                                  BusinessRegistry
                                  (validate business)
```

## Adding a New Business

No code changes! Add to MongoDB `business_registry` collection.

## Adding a New Tool

1. Create tool file in appropriate domain folder (e.g., `tools/retail/products.py`)
2. Define Input/Output Pydantic models
3. Create tool class extending `BaseTool` with `@register_tool` decorator
4. Import in domain's `__init__.py`
5. Import in `tools/__init__.py`
6. Add MCP wrapper in `app.py`

Example:

```python
# tools/retail/products.py
from mcp_server.tools.base import BaseTool, register_tool

@register_tool
class ProductSearchTool(BaseTool):
    name = "search_products"
    description = "Search products for retail businesses"
    
    @property
    def input_model(self):
        return ProductSearchInput
    
    @property
    def output_model(self):
        return ProductSearchOutput
    
    async def execute(self, **kwargs):
        # Implementation
        pass
```

## Key Design Principles

- **Modular Tools**: Each tool in its own file, organized by domain
- **Source Agnostic**: DataAdapter abstracts data sources
- **Configuration Driven**: Business differences via config, not code
- **Native MCP**: Uses official MCP SDK, no wrappers
- **Scalable**: Easy to add 100s of tools without monolithic files
