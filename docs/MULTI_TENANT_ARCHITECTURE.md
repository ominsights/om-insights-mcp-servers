# Multi-Tenant Domain-Aware Architecture

## Overview

Native MCP server enabling horizontal and vertical scaling:

- **Horizontal Scaling**: Onboard N businesses with ZERO new code
- **Vertical Scaling**: Add new domains with minimal new tools

## Architecture

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                              CONTEXT ENGINE                                  │
│         (Session Memory + Business Summaries + Tool Selection)               │
└─────────────────────────────────┬───────────────────────────────────────────┘
                                  │ MCP Protocol (SSE)
                                  ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                     MCP SERVER (Native MCP SDK)                              │
│                                                                              │
│  ┌────────────────────────────────────────────────────────────────────────┐ │
│  │                     DOMAIN TOOLS (Multi-Tenant)                         │ │
│  │  search_menu │ get_business_info │ search_faqs │ get_policies │ ...    │ │
│  │                                                                         │ │
│  │  Works for ALL businesses: Drunken Monkey, Starbucks, McDonald's, etc. │ │
│  └────────────────────────────────────────────────────────────────────────┘ │
│                                  │                                           │
│  ┌────────────────────────────────────────────────────────────────────────┐ │
│  │                        BUSINESS REGISTRY                                │ │
│  │  Drunken Monkey │ Starbucks │ McDonald's │ ... (config only)           │ │
│  └────────────────────────────────────────────────────────────────────────┘ │
│                                  │                                           │
│  ┌────────────────────────────────────────────────────────────────────────┐ │
│  │                         DATA ADAPTER LAYER                              │ │
│  │  MongoDB │ External API │ File Upload │ External DB │ Google Sheets    │ │
│  └────────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────────┘
```

## Project Structure

```
mcp_server/
├── app.py                      # MCP server (native SDK)
├── registry/                   # Configuration layer
│   ├── domain_registry.py      # Domain definitions
│   └── business_registry.py    # Business configurations
├── adapters/                   # Data access layer
│   ├── base.py                 # Adapter interface
│   ├── mongodb_adapter.py      # MongoDB
│   ├── api_adapter.py          # External APIs
│   ├── file_adapter.py         # File uploads
│   ├── cache.py                # Caching
│   ├── factory.py              # Factory pattern
│   └── data_adapter.py         # Main interface
├── infrastructure/             # Core infrastructure
│   ├── config.py               # Configuration
│   └── database.py             # MongoDB client
└── tools/domain/               # Business logic
    └── logic.py                # Tool implementations
```

## Onboarding a New Business

**No code changes needed!**

1. Add entry to MongoDB `business_registry` collection
2. Add business data to appropriate collections
3. Done - all domain tools work automatically

## Adding a New Domain

1. Define domain in `registry/domain_registry.py`
2. Add domain-specific logic to `tools/domain/logic.py`
3. Add MCP tool decorator in `app.py`

## Scaling

- **100 cafes** → 0 new tools
- **3 new domains** → ~15 new tools total
- **1000 businesses** → same codebase
- **Any data source** → same tools
