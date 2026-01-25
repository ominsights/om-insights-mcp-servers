# OmInsights MCP Server

> **Version:** 2.0.0 (Pivot)  
> **Tech Stack:** Python 3.11, FastMCP, MongoDB  
> **Port:** 8001  
> **Status:** Pivoting to Professional Intelligence Tools

---

## What This Is

**MCP Server is the toolbox of OmInsights - and tools ARE our product.**

Every query a user makes eventually calls a tool. The tools are what deliver value:
- Search documents
- Find precedents  
- Analyze contracts
- Generate drafts

**One sentence:** "MCP Server is WHERE tools live, HOW they execute, and the foundation of our business."

---

## Position in the Startup

```
┌─────────────────────────────────────────────────────────────────┐
│                     Tool Execution Flow                          │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  Context Engine: "Execute document_search for user_abc123"      │
│                              │                                   │
│                              ▼                                   │
│                     ┌─────────────────┐                         │
│                     │   MCP SERVER    │ ◀── THIS REPO           │
│                     │                 │                         │
│                     │ 1. Load tool def│                         │
│                     │ 2. Validate access                        │
│                     │ 3. Execute tool │                         │
│                     │ 4. Log execution│                         │
│                     └────────┬────────┘                         │
│                              │                                   │
│              ┌───────────────┼───────────────┐                  │
│              │               │               │                  │
│              ▼               ▼               ▼                  │
│     ┌─────────────┐   ┌───────────┐   ┌───────────┐            │
│     │   MongoDB   │   │    LLM    │   │ External  │            │
│     │ (user docs) │   │ (Bedrock) │   │   APIs    │            │
│     └─────────────┘   └───────────┘   └───────────┘            │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## Business Justification

**Why this repo exists:**
- Tools are our product - this is where they live
- Need to add tools without code deploys (TEMPLATE type)
- Must track tool usage for analytics and billing
- Scale from 9 tools to 9,000 tools without architecture changes

**Key differentiator:** Tools as Data - definitions in MongoDB, not hardcoded. Add new tools by inserting a document, not deploying code.

---

## The Big Insight: Tools as Data

**Problem with tools-as-code:**
- Adding a tool = code change + deploy
- Can't A/B test tools
- Can't track tool performance easily
- Doesn't scale to 100s of tools

**Solution: Tools as Data**
- Tool definitions stored in MongoDB
- Multiple implementation types (code, template, composite)
- Add tools without deploying
- Full analytics on every execution

---

## Four Implementation Types

| Type | When to Use | Deploy Needed? | Example |
|------|-------------|----------------|---------|
| **NATIVE** | Complex logic (vector search, multi-step) | Yes | document_search |
| **TEMPLATE** | LLM prompt-based (summarize, extract) | No | document_summary |
| **COMPOSITE** | Chain of other tools | No | find_and_summarize |
| **EXTERNAL** | Call external API | No | legal_database_search |

**TEMPLATE is our scaling superpower:** Most new tools can be TEMPLATE type - just insert a MongoDB document.

---

## Tool Schema (MongoDB)

```javascript
// Collection: tools
{
  "_id": "tool_document_search",
  
  // Identity
  "name": "Document Search",
  "slug": "document_search",
  "description": "Search across all your uploaded documents",
  "version": "1.0.0",
  
  // Classification
  "vertical": "all",           // "all", "legal", "ca", "consulting"
  "category": "search",        // "search", "analysis", "generation", "lookup"
  "tier": "free",              // "free", "pro", "enterprise"
  "tags": ["search", "documents", "semantic"],
  
  // UI Display (for Business Service)
  "icon": "search",
  "display_order": 1,
  "short_description": "Search your documents",
  
  // Input/Output Schema (JSON Schema)
  "input_schema": {
    "type": "object",
    "properties": {
      "query": {"type": "string", "description": "What to search for"},
      "limit": {"type": "integer", "default": 5}
    },
    "required": ["query"]
  },
  
  // Implementation
  "implementation": {
    "type": "native",  // "native", "template", "composite", "external"
    "handler": "tools.core.document_search.DocumentSearchTool"
  },
  
  // State
  "enabled": true,
  
  // Analytics (updated by system)
  "analytics": {
    "total_executions": 15420,
    "success_rate": 0.97,
    "avg_latency_ms": 450
  }
}
```

---

## Tool Tiers (Business Model)

| Tier | Who Gets It | Examples |
|------|-------------|----------|
| **Free** | All users | document_search, document_summary |
| **Pro** | Paid users | precedent_finder, contract_analyzer |
| **Enterprise** | Custom deals | Custom tools, API access |

Tier enforcement at execution time:
```
User requests tool → Check user.subscription.tier → Allow or reject
```

---

## Data Ownership

| Collection | MCP Server Role | Business Service Role |
|------------|-----------------|----------------------|
| `tools` | READ + WRITE (analytics) | READ (for UI) |
| `tool_executions` | WRITE | - |
| `tool_requests` | READ | WRITE |
| `document_chunks` | READ | - |
| `users` | READ (tier check) | WRITE |

---

## Caching Strategy

```
┌─────────────────────────────────────────────────────────────────┐
│                    TOOL DEFINITION CACHING                       │
├─────────────────────────────────────────────────────────────────┤
│                                                                  │
│  LAYER 1: In-Memory (per instance)                              │
│  • TTL: 5 minutes                                               │
│  • Invalidate on Redis pub/sub signal                           │
│                                                                  │
│  LAYER 2: Redis (shared)                                        │
│  • TTL: 15 minutes                                              │
│  • Key: tools:all or tools:{tool_id}                            │
│                                                                  │
│  LAYER 3: MongoDB (source of truth)                             │
│  • Read on cache miss                                           │
│                                                                  │
│  INVALIDATION:                                                  │
│  Admin updates tool → Redis pub/sub → All instances clear cache │
│                                                                  │
└─────────────────────────────────────────────────────────────────┘
```

---

## Execution Logging

Every tool execution logged to `tool_executions`:

```javascript
{
  "tool_id": "document_search",
  "user_id": "user_abc123",
  "input": {"query": "limitation period"},
  "output_summary": "Found 5 documents",
  "success": true,
  "latency_ms": 450,
  "timestamp": ISODate
}
```

**Why log everything:**
- Analytics: Which tools are popular?
- Performance: Which tools are slow?
- Billing: Per-execution pricing possible
- Debugging: What went wrong?

---

## Tool Requests Pipeline

User requests become tools through admin workflow:

```
User requests "contract comparison tool"
    → Stored in tool_requests
    → Admin reviews (sees 15 users requested similar)
    → Admin creates TEMPLATE tool
    → Tool is LIVE immediately
    → Users notified
```

**This is our moat** - tools built from real user needs.

---

## Project Structure (Pivot) - IMPLEMENTED

```
om-insights-mcp-servers/
├── mcp_server/
│   ├── __init__.py
│   ├── app.py                      # Legacy entry point
│   ├── pivot_app.py                # ✅ NEW: Pivot entry point
│   │
│   ├── server/
│   │   └── mcp_server.py           # Server factory
│   │
│   ├── models/                     # ✅ NEW: Data models
│   │   ├── __init__.py
│   │   ├── tool.py                 # Tool definition model
│   │   └── execution.py            # Execution log model
│   │
│   ├── registry/
│   │   ├── tool_registry.py        # Legacy registry
│   │   └── pivot/                  # ✅ NEW: Pivot registry
│   │       ├── __init__.py
│   │       └── tool_registry.py    # MongoDB-based registry
│   │
│   ├── executor/                   # ✅ NEW: Execution routing
│   │   ├── __init__.py
│   │   ├── tool_executor.py        # Main executor (routes by type)
│   │   ├── template_executor.py    # TEMPLATE tools (LLM prompts)
│   │   └── native_executor.py      # NATIVE tools (Python code)
│   │
│   ├── tools/
│   │   ├── base.py                 # BaseTool class
│   │   ├── registry.py             # Legacy metadata registry
│   │   ├── mcp_wrappers.py         # Legacy MCP wrappers
│   │   ├── pivot_wrappers.py       # ✅ NEW: Pivot MCP wrappers
│   │   └── core/                   # ✅ NEW: Core NATIVE tools
│   │       ├── __init__.py
│   │       └── document_search.py  # Semantic document search
│   │
│   ├── middleware/
│   │   └── access_control.py       # Access validation
│   │
│   ├── adapters/
│   │   ├── mongodb_adapter.py      # MongoDB operations
│   │   └── ...
│   │
│   └── infrastructure/
│       ├── config.py
│       └── database.py
│
├── scripts/
│   ├── seed_pivot_tools.py         # ✅ NEW: Seed MVP tools
│   └── test_pivot_mcp.py           # ✅ NEW: Test pivot components
│
├── shared_layer/                   # Shared utilities
├── requirements.txt
└── pyproject.toml
```

---

## MVP Tools

### Core Tools (All Verticals)

| Tool | Type | Description |
|------|------|-------------|
| `document_search` | NATIVE | Semantic search across user's documents |
| `document_summary` | TEMPLATE | Summarize a document |
| `document_qa` | TEMPLATE | Answer questions about a document |

### Legal Vertical (Phase 1)

| Tool | Type | Description |
|------|------|-------------|
| `precedent_finder` | NATIVE | Find relevant case precedents |
| `contract_analyzer` | TEMPLATE | Analyze contract clauses |
| `limitation_lookup` | TEMPLATE | Find limitation periods |

### CA Vertical (Phase 2)

| Tool | Type | Description |
|------|------|-------------|
| `compliance_checker` | TEMPLATE | Check compliance requirements |
| `tax_calculator` | NATIVE | Calculate tax implications |

---

## Adding a New TEMPLATE Tool (No Deploy!)

Just insert into MongoDB:

```javascript
db.tools.insertOne({
  "_id": "tool_contract_summary",
  "name": "Contract Summary",
  "slug": "contract_summary",
  "description": "Summarize key terms from a contract",
  "version": "1.0.0",
  "vertical": "legal",
  "category": "analysis",
  "tier": "pro",
  "input_schema": {
    "type": "object",
    "properties": {
      "document_id": {"type": "string"},
      "focus_areas": {"type": "array", "items": {"type": "string"}}
    },
    "required": ["document_id"]
  },
  "implementation": {
    "type": "template",
    "prompt_template": "Summarize the following contract, focusing on: {focus_areas}\n\nContract:\n{document_text}\n\nKey Terms:",
    "model": "claude-haiku",
    "max_tokens": 1000
  },
  "enabled": true
})
```

**Tool is live immediately. No code deploy.**

---

## Configuration

### Environment Variables

```bash
# Transport
MCP_TRANSPORT=sse
MCP_PORT=8001

# MongoDB
MONGODB_URI=mongodb+srv://...
MONGODB_DATABASE=ominsights

# Redis (for caching)
REDIS_URL=redis://localhost:6379

# LLM (for TEMPLATE tools)
AWS_REGION=us-east-1
BEDROCK_MODEL_ID=anthropic.claude-3-haiku-20240307-v1:0
```

---

## Running Locally

### Pivot Server (Recommended)
```bash
cd om-insights-mcp-servers

# Install dependencies
pip install -r requirements.txt

# Seed tools (first time only)
python -m scripts.seed_pivot_tools

# Run tests
python -m scripts.test_pivot_mcp

# Start server
python -m mcp_server.pivot_app --transport sse --port 8001
```

### Legacy Server
```bash
python -m mcp_server.app --transport sse
```

**MCP Endpoint:** `http://localhost:8001/sse`

---

## MongoDB Collections

### tools (Tool Definitions)
```javascript
{
  "_id": "tool_document_search",
  "name": "Document Search",
  "slug": "document_search",
  "vertical": "all",
  "tier": "free",
  "implementation": {
    "type": "native",
    "handler": "tools.core.document_search.DocumentSearchTool"
  },
  "enabled": true,
  "analytics": {
    "total_executions": 15420,
    "success_rate": 0.97
  }
}
```

### tool_executions (Execution Logs)
```javascript
{
  "tool_id": "document_search",
  "user_id": "user_abc123",
  "input": {"query": "limitation period"},
  "success": true,
  "latency_ms": 450,
  "timestamp": ISODate
}
```

### tool_requests (User Requests)
```javascript
{
  "user_id": "user_abc123",
  "request": "I need a tool to compare two contracts",
  "status": "pending",  // pending, approved, rejected, implemented
  "similar_requests": 15,
  "created_at": ISODate
}
```

---

## Related Services

| Service | Relationship |
|---------|--------------|
| **Context Engine** | Calls this for tool execution |
| **Business Service** | Reads tool definitions for UI display |
| **Admin Portal** | Manages tools, reviews requests |

---

## Scaling Considerations

| Challenge | Solution |
|-----------|----------|
| Adding new tools | TEMPLATE type - no deploy |
| Multiple verticals | `vertical` field filters |
| Tool popularity | Analytics in MongoDB |
| Performance | 3-layer caching |
| Tool requests → tools | Admin workflow |
| Versioning | Version field in schema |
| Billing | Execution logs |

---

## Summary

**MCP Server = The scalable toolbox**

Key principles:
- **Tools as Data:** Definitions in MongoDB, not hardcoded
- **Four implementation types:** NATIVE, TEMPLATE, COMPOSITE, EXTERNAL
- **TEMPLATE is our superpower:** Add tools without deploying
- **Everything logged:** Analytics on every execution
- **Vertical-agnostic core:** Same infrastructure serves all verticals

This architecture scales from 9 tools to 9,000 tools without fundamental changes.
