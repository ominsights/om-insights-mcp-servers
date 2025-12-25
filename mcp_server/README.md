# Context Engine MCP Server

Native MCP server for multi-tenant business data integration.

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Start server (SSE transport)
python -m mcp_server.app

# Or with specific transport
python -m mcp_server.app --transport sse
python -m mcp_server.app --transport streamable-http
python -m mcp_server.app --transport stdio
```

MCP endpoint: `http://localhost:8000/sse`

## Architecture

```
mcp_server/
├── app.py                    # MCP server entry point
├── registry/                 # Configuration layer
│   ├── domain_registry.py    # Domain definitions
│   └── business_registry.py  # Business configurations
├── adapters/                 # Data access layer
│   ├── base.py              # Adapter interface
│   ├── mongodb_adapter.py   # MongoDB adapter
│   ├── api_adapter.py       # External API adapter
│   ├── file_adapter.py      # File upload adapter
│   ├── cache.py             # Caching layer
│   ├── factory.py           # Adapter factory
│   └── data_adapter.py      # Main interface
├── infrastructure/           # Core infrastructure
│   ├── config.py            # Configuration
│   └── database.py          # MongoDB client
└── tools/domain/            # Business logic
    └── logic.py             # Tool implementations
```

## Tools

| Tool | Description |
|------|-------------|
| `search_menu` | Search menu items (Food & Beverage) |
| `get_business_info` | Get location, hours, contact (Universal) |
| `search_faqs` | Search FAQs (Universal) |
| `get_policies` | Get business policies (Universal) |
| `get_promotions` | Get promotions (Universal) |

## Testing

```bash
python scripts/test_mcp_protocol.py
python scripts/test_full_mcp_flow.py
```

## Adding a Business

No code changes needed - add to MongoDB `business_registry`:

```bash
python scripts/register_drunken_monkey.py
```
