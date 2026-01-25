# MCP Server - Pivot Reference

> **Purpose:** Decision document for pivot alignment  
> **Not:** Code specification (that lives in code)

---

## Why This Repo Exists

**MCP Server is the toolbox of OmInsights - and tools are our product.**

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

## Key Decisions Made

### Decision 1: Tool Definitions in MongoDB

**What:** Tool metadata, schemas, and configuration stored in MongoDB, not hardcoded.

**Why:**
- Add tools without code deploy (TEMPLATE type)
- Single source of truth for Business Service and MCP Server
- Enable tool analytics and versioning
- Scale to 1000s of tools

**Trade-off accepted:** Slightly more complex than hardcoded tools, but infinitely more scalable.

### Decision 2: Four Implementation Types

**What:** Tools can be implemented four ways:

| Type | When to Use | Deploy Needed? |
|------|-------------|----------------|
| NATIVE | Complex logic (vector search, multi-step) | Yes |
| TEMPLATE | LLM prompt-based (summarize, extract) | No |
| COMPOSITE | Chain of other tools | No |
| EXTERNAL | Call external API | No |

**Why:**
- TEMPLATE lets us add tools instantly (just insert MongoDB doc)
- NATIVE for complex tools that need Python
- COMPOSITE for workflows
- EXTERNAL for third-party integrations

**This is our scaling superpower:** Most new tools can be TEMPLATE type.

### Decision 3: Vertical-Agnostic Core, Vertical-Specific Tools

**What:** MCP Server infrastructure is vertical-agnostic. Tools are tagged by vertical.

**Why:**
- Same codebase serves Legal, CA, Consulting, etc.
- Tools filtered by `vertical` field
- Easy to add new verticals

**Structure:**
```
tools/
├── core/           # Vertical-agnostic (document_search, etc.)
└── implementations/
    ├── legal/      # Legal-specific native tools
    ├── ca/         # CA-specific native tools
    └── ...
```

### Decision 4: Execution Logging for Everything

**What:** Every tool execution logged to `tool_executions` collection.

**Why:**
- Analytics: Which tools are popular?
- Performance: Which tools are slow?
- Billing: Per-execution pricing possible
- Debugging: What went wrong?
- Learning: What queries fail?

### Decision 5: Tool Requests → Tools Pipeline

**What:** User requests become tools through admin workflow.

**Flow:**
```
User requests "contract comparison tool"
    → Stored in tool_requests
    → Admin reviews (sees 15 users requested similar)
    → Admin creates TEMPLATE tool
    → Tool is LIVE immediately
    → Users notified
```

**Why:** This is our moat - tools built from real user needs.

### Decision 6: Three-Layer Caching

**What:** Tool definitions cached at three levels.

```
In-Memory (5 min) → Redis (15 min) → MongoDB (source of truth)
```

**Why:**
- Tool definitions rarely change
- Don't hit MongoDB on every execution
- Invalidate via Redis pub/sub when admin updates

---

## Tool Schema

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
  "output_schema": {...},
  
  // Implementation
  "implementation": {
    "type": "native",  // "native", "template", "composite", "external"
    "handler": "tools.core.document_search.DocumentSearchTool"
  },
  
  // State
  "enabled": true,
  "deprecated": false,
  
  // Analytics (updated by system)
  "analytics": {
    "total_executions": 15420,
    "success_rate": 0.97,
    "avg_latency_ms": 450
  },
  
  // Metadata
  "created_at": ISODate,
  "updated_at": ISODate
}
```

---

## Implementation Types

### NATIVE (Complex Tools)

For tools needing custom Python logic:

```python
class DocumentSearchTool(BaseTool):
    async def execute(self, user_id: str, query: str, limit: int = 5):
        results = await self.vector_search(user_id, query, limit)
        return {"documents": results}
```

**Examples:** document_search, vector search, complex analysis

### TEMPLATE (Simple Tools) - Our Scaling Superpower

For tools that are LLM prompts:

```javascript
{
  "implementation": {
    "type": "template",
    "prompt_template": "Summarize this document:\n\n{document_text}\n\nSummary:",
    "model": "claude-haiku",
    "max_tokens": 500
  }
}
```

**Add new tool = Insert MongoDB document. No deploy.**

**Examples:** summarization, extraction, simple Q&A

### COMPOSITE (Tool Chains)

For tools that combine other tools:

```javascript
{
  "implementation": {
    "type": "composite",
    "steps": [
      {"tool": "document_search", "input_map": {"query": "$.query"}},
      {"tool": "document_summary", "input_map": {"document_id": "$.steps[0].documents[0].id"}}
    ]
  }
}
```

**Examples:** "find and summarize", multi-step workflows

### EXTERNAL (API Tools)

For tools calling external services:

```javascript
{
  "implementation": {
    "type": "external",
    "endpoint": "https://api.indiankanoon.org/search",
    "method": "POST",
    "auth": {"type": "bearer", "key_env": "INDIAN_KANOON_API_KEY"}
  }
}
```

**Examples:** legal databases, external APIs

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

## Tool Tiers

| Tier | Who Gets It | Examples |
|------|-------------|----------|
| Free | All users | document_search, document_summary, client_lookup |
| Pro | Paid users | precedent_finder, contract_analyzer, draft_generator |
| Enterprise | Custom deals | Custom tools, API access |

Tier enforcement happens at execution time:
```
User requests tool → Check user.subscription.tier → Allow or reject
```

---

## Caching Strategy

```
┌─────────────────────────────────────────────────────────────────┐
│                    TOOL CACHING                                  │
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

## What We KEEP (Repurpose)

| Component | Current Use | New Use |
|-----------|-------------|---------|
| `tools/base.py` | BaseTool class | Same - enhanced |
| `server/mcp_server.py` | Server factory | Same |
| `middleware/access_control.py` | Access validation | Update for user-based |
| `adapters/mongodb_adapter.py` | MongoDB operations | Same |
| FastMCP integration | MCP protocol | Same |

## What We REMOVE

| Component | Why |
|-----------|-----|
| Hardcoded tool definitions | Move to MongoDB |
| Business-centric registries | Replace with user-centric |
| Domain/subdomain hierarchy | Replace with vertical tags |

## What We BUILD

| Component | Purpose |
|-----------|---------|
| `registry/tool_registry.py` | Load tools from MongoDB |
| `executor/tool_executor.py` | Route to correct implementation type |
| `executor/template_executor.py` | Execute TEMPLATE tools |
| `executor/composite_executor.py` | Execute COMPOSITE tools |
| `executor/external_executor.py` | Execute EXTERNAL tools |
| `cache/tool_cache.py` | Three-layer caching |
| `analytics/execution_logger.py` | Log all executions |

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

## Code-to-README Mapping

| This Document Says | Code Location |
|--------------------|---------------|
| Tool registry | `registry/tool_registry.py` |
| Tool executor | `executor/tool_executor.py` |
| Template executor | `executor/template_executor.py` |
| Access control | `middleware/access_control.py` |
| Tool cache | `cache/tool_cache.py` |
| Execution logger | `analytics/execution_logger.py` |
| Native tools | `tools/core/`, `tools/implementations/` |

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
