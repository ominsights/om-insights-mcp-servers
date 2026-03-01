# MCP Server Architecture

> **Version:** 2.1.0 | **Status:** Production Ready (8.5/10)  
> **Last Updated:** March 2026

---

## Table of Contents

1. [Overview](#1-overview)
2. [System Architecture](#2-system-architecture)
3. [End-to-End Flow](#3-end-to-end-flow)
4. [The Gateway Pattern](#4-the-gateway-pattern)
5. [Executor Architecture](#5-executor-architecture)
6. [Data Models](#6-data-models)
7. [Security](#7-security)
8. [Design Decisions](#8-design-decisions)
9. [Production Readiness](#9-production-readiness)
10. [Future Roadmap](#10-future-roadmap)

---

## 1. Overview

### What MCP Server Does

MCP Server is the **tool execution engine** for OmInsights WorkBench. It:

- Stores tool definitions in MongoDB ("Tools as Data")
- Filters tools by business domain and subscription tier
- Executes tools (NATIVE Python handlers or TEMPLATE LLM prompts)
- Returns structured results to Context Engine

### Why It Exists Separately

| Concern | Solution |
|---------|----------|
| Separation of concerns | Context Engine = AI orchestration, MCP Server = tool execution |
| Independent scaling | Tools can scale separately from AI processing |
| Tools as Data | Add TEMPLATE tools without code deploy |
| Multi-client support | Other services can call MCP Server directly |

### Key Insight

**MCP Server is "dumb"** - it just serves tools and executes what it's told.  
**Context Engine is "smart"** - it decides which tool to use via LLM.

---

## 2. System Architecture

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         CONTEXT ENGINE (Port 8000)                       │
│                                                                          │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐                  │
│  │MCPToolLoader│───▶│LLMToolSelect│───▶│ToolInvoker  │                  │
│  └─────────────┘    └─────────────┘    └─────────────┘                  │
│         │                                      │                         │
└─────────│──────────────────────────────────────│─────────────────────────┘
          │ get_available_tools()                │ execute_tool()
          ▼                                      ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                         MCP SERVER (Port 8001)                           │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐   │
│  │                      TOOL GATEWAY                                 │   │
│  │  • get_available_tools() - Discovery with domain/tier filtering   │   │
│  │  • execute_tool() - Execution with access control                 │   │
│  └──────────────────────────────────────────────────────────────────┘   │
│                                    │                                     │
│  ┌──────────────────────────────────────────────────────────────────┐   │
│  │                       TOOL EXECUTOR (Router)                      │   │
│  └──────────────────────────────────────────────────────────────────┘   │
│                                    │                                     │
│         ┌──────────────────────────┴──────────────────────────┐         │
│         │                                                      │         │
│  ┌──────▼──────┐                                      ┌───────▼──────┐  │
│  │  TEMPLATE   │                                      │    NATIVE    │  │
│  │  Executor   │                                      │   Executor   │  │
│  │             │                                      │              │  │
│  │ • Fill prompt                                      │ • Get handler│  │
│  │ • Call LLM  │                                      │ • Execute    │  │
│  └──────┬──────┘                                      └───────┬──────┘  │
│         │                                                      │         │
│         └──────────────────┬───────────────────────────────────┘         │
│                            │                                             │
│                   ┌────────▼────────┐                                    │
│                   │ RESOLVER REGISTRY│ (Shared)                          │
│                   │ document_id → text                                   │
│                   │ client_id → profile                                  │
│                   └─────────────────┘                                    │
│                                                                          │
└─────────────────────────────────────────────────────────────────────────┘
                    │               │
                    ▼               ▼
            ┌───────────┐   ┌───────────┐
            │  MongoDB  │   │  OpenAI/  │
            │  (tools)  │   │  Bedrock  │
            └───────────┘   └───────────┘
```

---

## 3. End-to-End Flow

### Example: User Searches Documents

```
User: "Find all clauses about termination in my rental agreement"
```

#### Step 1: Admin Portal → Context Engine

```http
POST /api/v1/query
{
  "query": "Find all clauses about termination...",
  "session_id": "sess_abc123",
  "business_id": "kumar_law_001"
}
```

#### Step 2: Context Engine → MCP Server (Discovery)

```python
# Context Engine calls:
tools = await mcp.call_tool("get_available_tools", {
    "domain": "legal",
    "tier": "pro",
    "business_id": "kumar_law_001"
})

# MCP Server returns:
{
    "tools": [
        {"name": "document_search", "type": "NATIVE", ...},
        {"name": "contract_analyzer", "type": "TEMPLATE", ...},
        {"name": "precedent_finder", "type": "TEMPLATE", ...}
    ],
    "count": 7
}
```

#### Step 3: Context Engine (LLM Selection)

```
LLM decides: "Use document_search with query='termination clauses'"
```

#### Step 4: Context Engine → MCP Server (Execution)

```python
# Context Engine calls:
result = await mcp.call_tool("execute_tool", {
    "tool_name": "document_search",
    "arguments": {"query": "termination clauses"},
    "business_id": "kumar_law_001"
})

# MCP Server returns:
{
    "success": true,
    "data": {"results": [...]},
    "latency_ms": 450,
    "tokens_used": 0
}
```

#### Step 5: Context Engine → User

Context Engine feeds tool results to LLM, generates natural language response.

### How Routing Works

The routing decision is stored in the tool definition, not computed:

```
execute_tool("document_search")
        │
        ▼
┌───────────────────────────────┐
│ 1. Load tool from MongoDB     │
│    tool.implementation.type   │
│    = "native"                 │  ← STORED IN DATABASE
└───────────────────────────────┘
        │
        ▼
┌───────────────────────────────────────────────────────────────┐
│ 2. Route based on implementation type                         │
│                                                               │
│    NATIVE ──────► NativeExecutor                              │
│                   → Get handler from registry                 │
│                   → Execute Python code                       │
│                                                               │
│    TEMPLATE ────► TemplateExecutor                            │
│                   → Fill prompt template                      │
│                   → Call LLM (OpenAI/Bedrock)                 │
└───────────────────────────────────────────────────────────────┘
```

---

## 4. The Gateway Pattern

### Why Two Tools?

Context Engine only needs two operations:
1. **Discover** what tools a business can use
2. **Execute** a specific tool

Everything else (routing, validation, logging) is MCP Server's internal concern.

### get_available_tools

```python
@mcp.tool()
async def get_available_tools(
    domain: str = "all",      # legal, ca, consulting
    tier: str = "free",       # free, pro, enterprise
    business_id: str = None
) -> Dict[str, Any]:
    """
    Returns tools filtered by domain and tier.
    Used by Context Engine for LLM tool binding.
    """
    tools = await registry.get_tools_for_business(
        business_id=business_id,
        domain=domain,
        tier=tier
    )
    
    return {
        "tools": [tool.to_mcp_schema() for tool in tools],
        "count": len(tools)
    }
```

### execute_tool

```python
@mcp.tool()
async def execute_tool(
    tool_name: str,
    arguments: Dict[str, Any],
    domain: str = "all",
    tier: str = "free",
    business_id: str = None
) -> Dict[str, Any]:
    """
    Execute a tool with access control.
    All tool executions go through this gateway.
    """
    tool = await registry.get_tool(tool_name)
    
    # ACCESS CONTROL (Single Point)
    if not tool.is_available_for_tier(tier):
        return {"success": False, "error_code": "UPGRADE_REQUIRED"}
    
    if not tool.is_available_for_vertical(domain):
        return {"success": False, "error_code": "DOMAIN_MISMATCH"}
    
    # Execute (no more access checks needed)
    result = await executor.execute(tool_name, business_id, arguments)
    
    return result.to_dict()
```

### Access Control in One Place

All access control happens in `tool_gateway.py`. Executors trust the gateway.

```
┌─────────────────────────────────────────────────────────────┐
│                      TOOL GATEWAY                            │
│                                                              │
│  ┌─────────────────────────────────────────────────────┐    │
│  │ ACCESS CONTROL (Single Point)                        │    │
│  │                                                      │    │
│  │ 1. Tier check: tool.tier ≤ user.tier?               │    │
│  │ 2. Domain check: tool.vertical matches user.domain? │    │
│  │                                                      │    │
│  │ If either fails → Return error                       │    │
│  │ If both pass → Execute tool                          │    │
│  └─────────────────────────────────────────────────────┘    │
│                                                              │
└─────────────────────────────────────────────────────────────┘
```

---

## 5. Executor Architecture

### ToolExecutor (Router)

`ToolExecutor` is a router, not an executor:

```python
class ToolExecutor:
    def __init__(self, native_executor, template_executor):
        self._executors = {
            ToolImplementationType.NATIVE: native_executor,
            ToolImplementationType.TEMPLATE: template_executor,
        }
    
    async def execute(self, tool_slug, business_id, input_data):
        # 1. Load tool from registry
        tool = await registry.get_tool(tool_slug)
        
        # 2. Route to correct executor
        executor = self._executors[tool.implementation_type]
        
        # 3. Execute and return
        return await executor.execute(tool, context, input_data)
```

### TemplateExecutor

Executes TEMPLATE tools (LLM prompt wrappers):

```python
class TemplateExecutor:
    async def execute(self, tool, context, input_data):
        # 1. Validate input (JSON Schema)
        self._validate_input(tool, input_data)
        
        # 2. Resolve inputs (document_id → document_text)
        enriched_input = await self._resolver_registry.resolve_all(input_data, context)
        
        # 3. Fill prompt template
        prompt = self._fill_template(tool.implementation["prompt_template"], enriched_input)
        
        # 4. Call LLM
        response, tokens = await self._llm_client.invoke(prompt, ...)
        
        # 5. Return result
        return ExecutionResult.success_result(
            data={"response": response},
            tokens_used=tokens
        )
```

### NativeExecutor

Executes NATIVE tools (Python handlers):

```python
class NativeExecutor:
    async def execute(self, tool, context, input_data):
        # 1. Validate input (JSON Schema)
        self._validate_input(tool, input_data)
        
        # 2. Resolve inputs (shared with TemplateExecutor)
        enriched_input = await self._resolver_registry.resolve_all(input_data, context)
        
        # 3. Get handler from registry
        handler = self._handler_registry.get(tool.implementation["handler"])
        
        # 4. Execute handler
        result_data = await handler.execute(context, enriched_input)
        
        # 5. Return result
        return ExecutionResult.success_result(data=result_data)
```

### Shared Resolver Registry

Both executors share the same resolver registry (DRY):

```python
# DI Container
resolver_registry = providers.Singleton(_create_resolver_registry, ...)

template_executor = providers.Singleton(
    TemplateExecutor,
    resolver_registry=resolver_registry,  # SHARED
)

native_executor = providers.Singleton(
    NativeExecutor,
    resolver_registry=resolver_registry,  # SHARED
)
```

---

## 6. Data Models

### Tool (MongoDB)

```javascript
{
  "_id": "document_search",
  "tool_id": "document_search",
  "name": "Document Search",
  "slug": "document_search",
  "description": "Search across uploaded documents using semantic search",
  "short_description": "Search your documents",
  "version": "1.0.0",
  
  // Classification
  "vertical": "all",           // all, legal, ca
  "category": "search",        // search, analysis, generation, lookup
  "tier": "free",              // free, pro, enterprise
  "tags": ["search", "documents"],
  
  // UI
  "icon": "search",
  "display_order": 10,
  "is_featured": true,
  
  // Schema
  "input_schema": {
    "type": "object",
    "properties": {
      "query": {"type": "string", "description": "Search query"},
      "max_results": {"type": "integer", "default": 10}
    },
    "required": ["query"]
  },
  
  // Implementation
  "implementation": {
    "type": "native",          // or "template"
    "handler": "document_search"
  },
  
  // State
  "enabled": true,
  "deprecated": false,
  
  // Analytics
  "analytics": {
    "total_executions": 1500,
    "success_rate": 0.98,
    "avg_latency_ms": 450
  }
}
```

### ExecutionResult

```python
class ExecutionResult(BaseModel):
    success: bool
    status: ExecutionStatus  # success, failed, timeout
    data: Dict[str, Any]     # Result data (if success)
    error: Optional[str]     # Error message (if failed)
    error_code: Optional[str]
    latency_ms: int
    tokens_used: int         # For TEMPLATE tools
    model_used: Optional[str]
    resolvers_applied: List[str]
```

### ToolExecution (Audit Log)

```python
class ToolExecution(BaseModel):
    execution_id: str
    tool_id: str
    tool_slug: str
    business_id: str
    user_id: Optional[str]
    query_id: Optional[str]
    
    input: Dict[str, Any]
    output_summary: str
    
    success: bool
    error_message: Optional[str]
    latency_ms: int
    tokens_used: int
    
    implementation_type: str
    executed_at: datetime
```

---

## 7. Security

### Tenant Isolation

Document resolver requires `business_id` by default:

```python
async def _resolve_impl(self, document_id, context):
    business_id = context.get("business_id")
    
    # SECURITY: Enforce tenant isolation
    if not business_id and not context.get("system_mode"):
        raise ResolverError("business_id required for document access")
    
    # Query with business_id filter
    document = await self._db["documents"].find_one({
        "_id": document_id,
        "business_id": business_id  # Tenant isolation
    })
```

### System Mode Escape Hatch

For internal/admin tools:

```python
context = {
    "business_id": None,
    "system_mode": True  # Bypass business_id check
}
```

### Access Control Summary

| Check | Where | How |
|-------|-------|-----|
| Tier | Gateway | `tool.is_available_for_tier(user_tier)` |
| Domain | Gateway | `tool.is_available_for_vertical(user_domain)` |
| Tenant | Resolvers | `business_id` filter on all queries |

---

## 8. Design Decisions

### Why DI Container?

Following Context Engine's pattern for consistency:

```python
class ExecutorContainer(containers.DeclarativeContainer):
    config = providers.Configuration()
    db = providers.Dependency()
    
    resolver_registry = providers.Singleton(...)
    template_executor = providers.Singleton(TemplateExecutor, ...)
    native_executor = providers.Singleton(NativeExecutor, ...)
```

Benefits:
- Testable (inject mocks)
- Configurable (swap implementations)
- Consistent with platform patterns

### Why Typed Exceptions?

Clear error handling across the platform:

```
OmInsightsException (shared_layer)
└── ToolExecutionError
    ├── TemplateExecutionError
    ├── NativeExecutionError
    ├── ResolverError
    ├── LLMInvocationError
    ├── InputValidationError
    ├── ToolNotFoundError
    └── ToolDisabledError
```

### Why YAML Config?

Single source of truth for configuration:

```yaml
# mcp_server/config/mcp_server_config.yaml
llm:
  provider: "openai"  # or "bedrock"
  openai_api_key: "sk-..."
  openai_model: "gpt-4o-mini"

resolver:
  max_chunks: 10
  max_content_length: 50000
```

Environment variables override YAML for deployment flexibility.

---

## 9. Production Readiness

### Score: 8.5/10

| Category | Score | Notes |
|----------|-------|-------|
| Architecture | 9/10 | Clean gateway, DI, protocols |
| Security | 9/10 | Tenant isolation, access control |
| Error Handling | 9/10 | Typed exceptions, consistent format |
| Observability | 7/10 | Logging good, metrics missing |
| Resilience | 7/10 | Retry logic, no circuit breaker |

### What's Ready ✅

- Gateway pattern with clean contract
- Access control in single point
- JSON Schema input validation
- Tenant isolation via business_id
- Typed exceptions
- DI container
- Async LLM client with retry

### What's Missing ⚠️

| Gap | Priority | Effort |
|-----|----------|--------|
| Circuit breaker for LLM | High | 1 day |
| Langfuse integration | Medium | 1 day |
| Rate limiting | Medium | 0.5 day |
| Composite executor | Medium | 2 days |
| External executor | Low | 2 days |

---

## 10. Future Roadmap

### Composite Executor (Tool Chains)

```javascript
{
  "slug": "find_and_summarize",
  "implementation": {
    "type": "composite",
    "steps": [
      {"tool": "document_search", "input_map": {"query": "$.query"}},
      {"tool": "document_summary", "input_map": {"document_id": "$.steps[0].results[0].id"}}
    ]
  }
}
```

### External Executor (Third-Party APIs)

```javascript
{
  "slug": "indian_kanoon_search",
  "implementation": {
    "type": "external",
    "endpoint": "https://api.indiankanoon.org/search",
    "method": "POST",
    "headers": {"Authorization": "Bearer ${IK_API_KEY}"},
    "request_template": {"query": "$.query"},
    "response_map": {"results": "$.docs"}
  }
}
```

### Circuit Breaker

```python
from tenacity import CircuitBreaker

breaker = CircuitBreaker(fail_max=5, reset_timeout=60)

@breaker
async def invoke_llm(self, prompt, ...):
    return await self._client.invoke(prompt, ...)
```

---

## Quick Reference

### Adding a TEMPLATE Tool

```javascript
db.tools.insertOne({
  "_id": "my_tool",
  "slug": "my_tool",
  "implementation": {
    "type": "template",
    "prompt_template": "...",
    "model": "gpt-4o-mini"
  },
  "enabled": true
})
```

### Running Tests

```bash
python3 -m pytest tests/ -v
```

### Configuration

```yaml
# mcp_server/config/mcp_server_config.yaml
llm:
  provider: "openai"  # Change to "bedrock" for production
```

---

*Maintained by OmInsights Engineering Team*
