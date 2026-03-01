# OmInsights MCP Server - Architecture Documentation

> **Version:** 2.1.0 (February 2026)  
> **Production Readiness:** 8.5/10  
> **Status:** Ready for MVP, scaling path defined

---

## Quick Start for New Developers

```bash
# 1. Install dependencies
cd om-insights-mcp-servers
pip install -r requirements.txt

# 2. Set environment
export MONGODB_URI="mongodb://localhost:27017"
export AWS_REGION="us-east-1"

# 3. Seed tools
python -m scripts.seed_tools

# 4. Run server
python -m mcp_server.app --transport sse --port 8001
```

**What you just started:** The tool execution engine for OmInsights WorkBench.

---

## 1. Why MCP Server Exists

### The Business Problem

OmInsights WorkBench helps professionals (lawyers, CAs) work faster with AI tools. Every user query eventually needs to:

- Search documents
- Analyze contracts
- Find precedents
- Generate drafts

**MCP Server is WHERE these tools live and HOW they execute.**

### The Technical Solution

```
User: "Find cases about limitation period for recovery suits"
         │
         ▼
┌─────────────────────────────────────────────────────────────┐
│  Context Engine (AI Brain)                                   │
│  - Understands query                                         │
│  - Selects tools via LLM                                     │
│  - Manages conversation memory                               │
└─────────────────────────────────────────────────────────────┘
         │
         │ MCP Protocol: "execute_tool(precedent_finder, {...})"
         ▼
┌─────────────────────────────────────────────────────────────┐
│  MCP Server (This Service)                                   │
│  - Validates access (tier, domain)                           │
│  - Executes tool                                             │
│  - Returns structured result                                 │
└─────────────────────────────────────────────────────────────┘
         │
         ▼
Context Engine → LLM → Final Response → User
```

### Why Not Just Put Tools in Context Engine?

| Concern                    | Solution                                                       |
|----------------------------|----------------------------------------------------------------|
| **Separation of concerns** | Context Engine = AI orchestration, MCP Server = tool execution |
| **Scaling**                | Tools can scale independently                                  |
| **Tools as Data**          | Add TEMPLATE tools without code deploy                         |
| **Multi-client**           | Other services can call MCP Server directly                    |

---

## 2. End-to-End Flow: Document Search Example

This section explains exactly what happens when a user searches their documents, from frontend to final response.

### The Complete Journey

```
┌─────────────────────────────────────────────────────────────────────────────────┐
│  USER: "Find all clauses about termination in my rental agreement"              │
└─────────────────────────────────────────────────────────────────────────────────┘
                                        │
                                        ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│  STEP 1: ADMIN PORTAL (Angular - Port 4200)                                     │
│  ──────────────────────────────────────────                                     │
│  • User types query in WorkBench chat                                           │
│  • Frontend sends POST to Context Engine:                                       │
│                                                                                 │
│    POST /api/v1/query                                                           │
│    {                                                                            │
│      "query": "Find all clauses about termination in my rental agreement",      │
│      "session_id": "sess_abc123",                                               │
│      "business_id": "kumar_law_mum_001"                                         │
│    }                                                                            │
└─────────────────────────────────────────────────────────────────────────────────┘
                                        │
                                        ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│  STEP 2: CONTEXT ENGINE (Python - Port 8000)                                    │
│  ───────────────────────────────────────────                                    │
│                                                                                 │
│  Phase 1: LOAD TOOLS                                                            │
│  • Calls MCP Server: get_available_tools(business_id, domain="legal", tier)     │
│  • Gets back list of tools user can access                                      │
│                                                                                 │
│  Phase 2: SELECT TOOL (LLM decides)                                             │
│  • Sends to Claude: "User wants X. Available tools: [list]. Which tool?"        │
│  • Claude responds: "Use document_search with query='termination clauses'"      │
│                                                                                 │
│  Phase 3: EXECUTE TOOL                                                          │
│  • Calls MCP Server: execute_tool("document_search", {query, business_id})      │
│                                                                                 │
│  Phase 4: GENERATE RESPONSE                                                     │
│  • Gets tool result (matching document chunks)                                  │
│  • Sends to Claude: "Here's what the tool found. Generate helpful response."    │
│  • Claude creates natural language answer with citations                        │
└─────────────────────────────────────────────────────────────────────────────────┘
                                        │
                                        ▼
┌─────────────────────────────────────────────────────────────────────────────────┐
│  STEP 3: MCP SERVER (Python - Port 8001)                                        │
│  ──────────────────────────────────────────                                     │
│                                                                                 │
│  3a. get_available_tools() - DISCOVERY                                          │
│  ┌─────────────────────────────────────────────────────────────────────────┐    │
│  │ • Queries MongoDB "tools" collection                                    │    │
│  │ • Filters by: vertical (legal/ca/all), tier (free/pro/enterprise)       │    │
│  │ • Returns: [{tool_id, name, description, input_schema}, ...]            │    │
│  │                                                                         │    │
│  │ Example response:                                                       │    │
│  │ [                                                                       │    │
│  │   {tool_id: "document_search", type: NATIVE, desc: "Search docs..."},   │    │
│  │   {tool_id: "contract_analyzer", type: TEMPLATE, desc: "Analyze..."},   │    │
│  │   {tool_id: "summarize", type: TEMPLATE, desc: "Summarize..."},         │    │
│  │ ]                                                                       │    │
│  └─────────────────────────────────────────────────────────────────────────┘    │
│                                                                                 │
│  3b. execute_tool() - EXECUTION                                                 │
│  ┌─────────────────────────────────────────────────────────────────────────┐    │
│  │ Context Engine calls: execute_tool("document_search", {...})            │    │
│  │                                                                         │    │
│  │ 1. Load tool from MongoDB                                               │    │
│  │ 2. Read implementation_type field → "NATIVE"                            │    │
│  │ 3. Route to NativeExecutor                                              │    │
│  │ 4. NativeExecutor calls DocumentSearchHandler                           │    │
│  │ 5. Handler queries vector store                                         │    │
│  │ 6. Return: {success, data, latency_ms, tokens_used}                     │    │
│  └─────────────────────────────────────────────────────────────────────────┘    │
└─────────────────────────────────────────────────────────────────────────────────┘
```

### How MCP Server Decides: NATIVE vs TEMPLATE

The decision is NOT made by MCP Server - it's stored in the tool definition:

```
execute_tool("document_search", {...})
        │
        ▼
┌───────────────────────────────┐
│  1. Load tool from MongoDB    │
│     tool.implementation_type  │
│     = "NATIVE"                │  ← STORED IN DATABASE
└───────────────────────────────┘
        │
        ▼
┌───────────────────────────────┐
│  2. _route_execution()        │
│     impl_type = NATIVE        │
└───────────────────────────────┘
        │
        ▼
┌───────────────────────────────────────────────────────────────┐
│  3. Switch on implementation_type                             │
│                                                               │
│     NATIVE ──────► NativeExecutor.execute()                   │
│                    → Calls Python handler (DocumentSearch)    │
│                    → Queries vector store                     │
│                                                               │
│     TEMPLATE ────► TemplateExecutor.execute()                 │
│                    → Fills prompt template                    │
│                    → Calls Bedrock Claude                     │
│                                                               │
│     COMPOSITE ───► (Not implemented yet)                      │
│     EXTERNAL ────► (Not implemented yet)                      │
└───────────────────────────────────────────────────────────────┘
```

### Tool Definition Examples (MongoDB)

**NATIVE Tool** - Runs Python code:
```javascript
{
  "_id": "document_search",
  "name": "Document Search",
  "implementation_type": "NATIVE",      // ← This decides routing
  "vertical": "all",
  "tier": "free",
  "input_schema": {
    "type": "object",
    "properties": {
      "query": {"type": "string"},
      "document_ids": {"type": "array"}
    },
    "required": ["query"]
  },
  "handler_config": {
    "handler_name": "document_search",  // Which Python handler to call
    "resolvers": ["client"]
  }
}
```

**TEMPLATE Tool** - Runs LLM with prompt:
```javascript
{
  "_id": "contract_analyzer",
  "name": "Contract Analyzer",
  "implementation_type": "TEMPLATE",    // ← This decides routing
  "vertical": "legal",
  "tier": "pro",
  "input_schema": {
    "type": "object",
    "properties": {
      "document_id": {"type": "string"},
      "focus_areas": {"type": "array"}
    },
    "required": ["document_id"]
  },
  "template_config": {
    "prompt_template": "Analyze this contract:\n\n{{document_text}}\n\nFocus on: {{focus_areas}}",
    "resolvers": ["document"],          // Resolve document_id → content
    "model_id": "anthropic.claude-3-sonnet"
  }
}
```

### Summary: Who Decides What

| Decision | Who Decides | How |
|----------|-------------|-----|
| Which tools user can see | MCP Server | Filters by domain/tier in `get_available_tools()` |
| Which tool to use for query | Context Engine + LLM | Claude picks based on user intent |
| How to execute the tool | MCP Server | Reads `implementation_type` from MongoDB |

**Key insight:** MCP Server is "dumb" - it just serves tools and executes what it's told. The "intelligence" (which tool to use) lives in Context Engine's LLM.

---

## 3. Architecture Overview

### System Context

```
┌─────────────────────────────────────────────────────────────────────────┐
│                         CONTEXT ENGINE                                   │
│                   (AI Brain - Port 8000)                                 │
│                                                                          │
│  ┌─────────────┐    ┌─────────────┐    ┌─────────────┐                  │
│  │ MCPToolLoader│───▶│LLMToolSelector│───▶│ToolInvoker │                  │
│  │ (discovery) │    │ (selection) │    │ (execution) │                  │
│  └─────────────┘    └─────────────┘    └─────────────┘                  │
│         │                                      │                         │
└─────────│──────────────────────────────────────│─────────────────────────┘
          │                                      │
          │ get_available_tools()                │ execute_tool()
          ▼                                      ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                           MCP SERVER                                     │
│                      (Tool Engine - Port 8001)                           │
│                                                                          │
│  ┌──────────────────────────────────────────────────────────────────┐   │
│  │                      TOOL GATEWAY                                 │   │
│  │  get_available_tools() - Discovery with domain/tier filtering     │   │
│  │  execute_tool() - Execution with access control (SINGLE POINT)    │   │
│  └──────────────────────────────────────────────────────────────────┘   │
│                                    │                                     │
│  ┌──────────────────────────────────────────────────────────────────┐   │
│  │                       TOOL EXECUTOR                               │   │
│  │  Routes to correct executor based on implementation type          │   │
│  └──────────────────────────────────────────────────────────────────┘   │
│                                    │                                     │
│         ┌──────────────┬──────────────┬──────────────┬──────────────┐   │
│         │   TEMPLATE   │    NATIVE    │  COMPOSITE   │   EXTERNAL   │   │
│         │   Executor   │   Executor   │   Executor   │   Executor   │   │
│         │  ✅ Ready    │  ✅ Ready    │  🔜 Future   │  🔜 Future   │   │
│         └──────────────┴──────────────┴──────────────┴──────────────┘   │
│                │               │                                         │
│         ┌──────┴───────┐ ┌────┴─────┐                                   │
│         │ LLM Client   │ │ Handlers │                                   │
│         │ (Bedrock)    │ │ Registry │                                   │
│         └──────────────┘ └──────────┘                                   │
│                                                                          │
│         ┌────────────────────────────────────────────────────────────┐  │
│         │              SHARED: RESOLVER REGISTRY                      │  │
│         │  document_id → document_text (tenant-isolated)              │  │
│         └────────────────────────────────────────────────────────────┘  │
│                                                                          │
└─────────────────────────────────────────────────────────────────────────┘
                    │               │
                    ▼               ▼
            ┌───────────┐   ┌───────────┐
            │  MongoDB  │   │  Bedrock  │
            │ (tools,   │   │   (LLM)   │
            │  docs)    │   │           │
            └───────────┘   └───────────┘
```

### Key Design Decisions

| Decision                      | Why                                                          |
|-------------------------------|--------------------------------------------------------------|
| **Two-tool gateway**          | Clean contract: discover tools, execute tools. Nothing else. |
| **Access control in gateway** | Single point of enforcement. Executors trust the gateway.    |
| **Shared resolver registry**  | Both template and native executors need document resolution. |
| **DI container**              | Testable, configurable, follows Context Engine pattern.      |
| **Typed exceptions**          | Consistent error handling across the platform.               |

---

## 3. The Gateway Pattern

### Why Two Tools?

Context Engine only needs to know two things:

1. **What tools can this business use?** → `get_available_tools()`
2. **Execute this tool** → `execute_tool()`

Everything else (routing, validation, logging) is MCP Server's internal concern.

### get_available_tools

```python
# Context Engine calls:
result = await session.call_tool("get_available_tools", {
    "domain": "legal",      # Business vertical
    "tier": "pro",          # Subscription tier
    "business_id": "kumar_law_001"
})

# MCP Server returns:
{
    "tools": [
        {
            "name": "precedent_finder",
            "description": "Find relevant case precedents...",
            "input_schema": {...},  # JSON Schema for LLM binding
            "category": "search",
            "tier": "pro",
            "vertical": "legal"
        },
        ...
    ],
    "count": 7
}
```

### execute_tool

```python
# Context Engine calls:
result = await session.call_tool("execute_tool", {
    "tool_name": "precedent_finder",
    "arguments": {"query": "limitation period", "court": "supreme_court"},
    "domain": "legal",
    "tier": "pro",
    "business_id": "kumar_law_001"
})

# MCP Server returns:
{
    "success": true,
    "data": {"results": [...]},
    "latency_ms": 450,
    "tokens_used": 150
}
```

### Access Control (Single Point)

All access control happens in `tool_gateway.py`:

```python
# Tier check
if not tool.is_available_for_tier(tier):
    return {"success": False, "error_code": "UPGRADE_REQUIRED"}

# Domain check
if not tool.is_available_for_vertical(domain):
    return {"success": False, "error_code": "DOMAIN_MISMATCH"}

# If we get here, execute (no more checks needed)
result = await executor.execute(...)
```

---

## 4. Executor Architecture

### The Router Pattern

`ToolExecutor` is a router, not an executor:

```python
class ToolExecutor:
    def __init__(self, native_executor, template_executor, ...):
        self._executors = {
            ToolImplementationType.NATIVE: native_executor,
            ToolImplementationType.TEMPLATE: template_executor,
            # Future: composite_executor, external_executor
        }
    
    async def execute(self, tool_slug, business_id, input_data):
        tool = await registry.get_tool(tool_slug)
        executor = self._executors[tool.implementation_type]
        return await executor.execute(tool, context, input_data)
```

### Template Executor (Our Scaling Superpower)

TEMPLATE tools are LLM prompt wrappers. Add new tools by inserting MongoDB documents:

```javascript
// Add this to MongoDB → Tool is live immediately
db.tools.insertOne({
    "slug": "contract_summary",
    "implementation": {
        "type": "template",
        "prompt_template": "Summarize this contract:\n\n{document_text}",
        "model": "anthropic.claude-3-haiku-20240307-v1:0"
    }
})
```

**Pipeline:**

```
1. Validate input (JSON Schema)
2. Resolve inputs (document_id → document_text)
3. Fill prompt template
4. Call LLM (Bedrock)
5. Return structured result
```

### Native Executor (Domain Expertise)

NATIVE tools are Python handlers for complex logic:

```python
class DocumentSearchHandler(BaseNativeHandler):
    slug = "document_search"
    
    async def execute(self, context, input_data):
        # Vector search, ranking, filtering...
        return {"results": [...]}
```

**Pipeline:**

```
1. Validate input (JSON Schema)
2. Resolve inputs (document_id → document_text)
3. Get handler from registry
4. Execute handler
5. Return structured result
```

### Shared Resolver Registry

Both executors share the same resolver registry:

```python
# DI Container
resolver_registry=providers.Singleton(_create_resolver_registry, document_resolver=document_resolver, )

template_executor=providers.Singleton(TemplateExecutor, resolver_registry=resolver_registry,  # SHARED
)

native_executor=providers.Singleton(NativeExecutor, resolver_registry=resolver_registry,  # SHARED
)
```

**Why shared?** Both need to resolve `document_id → document_text`. DRY.

---

## 5. Security: Tenant Isolation

### business_id Enforcement

Document resolver requires `business_id` by default:

```python
async def _resolve_impl(self, input_value, context):
    business_id = context.get("business_id")
    system_mode = context.get("system_mode", False)
    
    # SECURITY: Enforce business_id for tenant isolation
    if not business_id and not system_mode:
        raise ResolverError(
            message="business_id required for document access",
            error_code="MISSING_BUSINESS_ID"
        )
    
    # Query with business_id filter
    document = await self._get_document(document_id, business_id)
```

### System Mode Escape Hatch

For internal/admin tools that need cross-tenant access:

```python
context = {
    "business_id": None,
    "system_mode": True  # Bypass business_id check
}
```

---

## 6. DI Container Pattern

### Following Context Engine's Pattern

MCP Server's `ExecutorContainer` mirrors Context Engine's `MCPClientContainer`:

```python
class ExecutorContainer(containers.DeclarativeContainer):
    # Configuration
    config = providers.Configuration()
    
    # External dependencies
    db = providers.Dependency()
    
    # Shared infrastructure
    resolver_registry = providers.Singleton(...)
    
    # Executors
    template_executor = providers.Singleton(
        TemplateExecutor,
        llm_client=llm_client,
        resolver_registry=resolver_registry,
    )
    
    native_executor = providers.Singleton(
        NativeExecutor,
        handler_registry=handler_registry,
        resolver_registry=resolver_registry,
    )
```

### Usage in app.py

```python
@asynccontextmanager
async def server_lifespan(server):
	# Initialize container
	container=ExecutorContainer()
	container.config.from_dict(DEFAULT_CONFIG)
	container.db.override(providers.Object(db))
	
	# Get executors from DI
	template_executor=container.template_executor()
	native_executor=container.native_executor()
	
	# Initialize tool executor with DI-provided executors
	executor=init_tool_executor(db=db, template_executor=template_executor, native_executor=native_executor)
```

---

## 7. Exception Hierarchy

### Typed Exceptions

All exceptions inherit from `OmInsightsException`:

```
OmInsightsException (shared_layer)
└── ToolExecutionError
    ├── TemplateExecutionError
    ├── NativeExecutionError
    ├── ResolverError
    ├── LLMInvocationError
    ├── InputValidationError
    ├── ToolNotFoundError
    ├── ToolAccessDeniedError
    └── ToolDisabledError
```

### Usage

```python
raise InputValidationError(message="Input validation failed: 'query' is required", tool_slug="document_search",
	field="query", expected_type="string")
```

### Error Response Format

```json
{
    "success": false,
    "error": "Input validation failed: 'query' is required",
    "error_code": "INPUT_VALIDATION_ERROR",
    "details": {
        "tool_slug": "document_search",
        "field": "query"
    }
}
```

---

## 8. Production Readiness Assessment

### Score: 8.5/10

| Category           | Score | Notes                                    |
|--------------------|-------|------------------------------------------|
| **Architecture**   | 9/10  | Clean gateway, DI, protocols             |
| **Security**       | 9/10  | Tenant isolation, access control         |
| **Error Handling** | 9/10  | Typed exceptions, consistent format      |
| **Observability**  | 7/10  | Logging good, metrics missing            |
| **Resilience**     | 7/10  | Retry logic, no circuit breaker          |
| **Scalability**    | 8/10  | Template tools scale, handlers need work |

### What's Production Ready ✅

1. **Gateway pattern** - Clean contract with Context Engine
2. **Access control** - Single point of enforcement
3. **Input validation** - JSON Schema validation
4. **Tenant isolation** - business_id enforcement
5. **Typed exceptions** - Consistent error handling
6. **DI container** - Testable, configurable
7. **Async LLM client** - Non-blocking with retry

### What's Missing for Scale ⚠️

| Gap                     | Priority | Effort  | Impact                      |
|-------------------------|----------|---------|-----------------------------|
| Circuit breaker for LLM | High     | 1 day   | Prevents cascading failures |
| Langfuse integration    | Medium   | 1 day   | Full observability          |
| Rate limiting           | Medium   | 0.5 day | Prevents abuse              |
| Composite executor      | Medium   | 2 days  | Tool chaining               |
| External executor       | Low      | 2 days  | Third-party APIs            |

---

## 9. Future: Composite & External Executors

### Composite Executor (Tool Chains)

For workflows that chain multiple tools:

```javascript
// MongoDB tool definition
{
    "slug": "find_and_summarize",
    "implementation": {
        "type": "composite",
        "steps": [
            {
                "tool": "document_search",
                "input_map": {"query": "$.query"}
            },
            {
                "tool": "document_summary",
                "input_map": {"document_id": "$.steps[0].results[0].id"}
            }
        ],
        "output_map": {
            "search_results": "$.steps[0].results",
            "summary": "$.steps[1].summary"
        }
    }
}
```

**Implementation approach:**

```python
class CompositeExecutor:
    async def execute(self, tool, context, input_data):
        results = {}
        for i, step in enumerate(tool.implementation["steps"]):
            # Map inputs from previous steps
            step_input = self._map_inputs(step["input_map"], input_data, results)
            
            # Execute step tool
            step_result = await self._tool_executor.execute(
                tool_slug=step["tool"],
                business_id=context["business_id"],
                input_data=step_input
            )
            results[f"steps[{i}]"] = step_result.data
        
        # Map final output
        return self._map_outputs(tool.implementation["output_map"], results)
```

### External Executor (Third-Party APIs)

For calling external services:

```javascript
// MongoDB tool definition
{
    "slug": "indian_kanoon_search",
    "implementation": {
        "type": "external",
        "endpoint": "https://api.indiankanoon.org/search",
        "method": "POST",
        "headers": {
            "Authorization": "Bearer ${IK_API_KEY}"
        },
        "request_template": {
            "query": "$.query",
            "pagenum": "$.page"
        },
        "response_map": {
            "results": "$.docs",
            "total": "$.total"
        },
        "timeout_seconds": 30
    }
}
```

**Implementation approach:**

```python
class ExternalExecutor:
    async def execute(self, tool, context, input_data):
        impl = tool.implementation
        
        # Build request
        url = impl["endpoint"]
        headers = self._resolve_env_vars(impl["headers"])
        body = self._map_request(impl["request_template"], input_data)
        
        # Call external API
        async with httpx.AsyncClient() as client:
            response = await client.request(
                method=impl["method"],
                url=url,
                headers=headers,
                json=body,
                timeout=impl.get("timeout_seconds", 30)
            )
        
        # Map response
        return self._map_response(impl["response_map"], response.json())
```

---

## 10. Project Structure

```
om-insights-mcp-servers/
├── mcp_server/
│   ├── app.py                      # FastMCP entry point
│   │
│   ├── core/
│   │   └── interfaces.py           # Protocol definitions
│   │
│   ├── di/
│   │   └── executor_container.py   # DI container
│   │
│   ├── executor/
│   │   ├── tool_executor.py        # Main router
│   │   ├── template_executor.py    # TEMPLATE tools ✅
│   │   ├── native_executor.py      # NATIVE tools ✅
│   │   ├── llm_client.py           # Bedrock client
│   │   │
│   │   ├── resolvers/
│   │   │   ├── base.py             # ResolverRegistry
│   │   │   └── document_resolver.py
│   │   │
│   │   └── handlers/
│   │       ├── base.py             # BaseNativeHandler
│   │       ├── registry.py         # HandlerRegistry
│   │       └── core/
│   │           └── document_search.py
│   │
│   ├── exceptions/
│   │   └── tool_exceptions.py      # Typed exceptions
│   │
│   ├── models/
│   │   ├── tool.py                 # Tool definition
│   │   ├── execution.py            # Execution log
│   │   └── execution_result.py     # Result model
│   │
│   ├── registry/
│   │   └── tool_registry.py        # MongoDB tool registry
│   │
│   └── tools/
│       └── tool_gateway.py         # MCP gateway (2 tools)
│
├── shared_layer/                   # Platform shared utilities
├── scripts/
│   └── seed_tools.py
├── requirements.txt
└── MCP_SERVER_ARCHITECTURE.md      # This document
```

---

## 11. Quick Reference

### Adding a TEMPLATE Tool (No Deploy)

```javascript
// Insert into MongoDB
db.tools.insertOne({
    "tool_id": "contract_risk_analyzer",
    "name": "Contract Risk Analyzer",
    "slug": "contract_risk_analyzer",
    "description": "Analyze contract for potential risks and red flags",
    "vertical": "legal",
    "tier": "pro",
    "category": "analysis",
    "input_schema": {
        "type": "object",
        "properties": {
            "document_id": {"type": "string", "description": "Contract document ID"}
        },
        "required": ["document_id"]
    },
    "implementation": {
        "type": "template",
        "prompt_template": "Analyze this contract for risks:\n\n{document_text}\n\nIdentify:\n1. Liability risks\n2. Termination clauses\n3. Indemnification issues",
        "model": "anthropic.claude-3-haiku-20240307-v1:0",
        "max_tokens": 2000,
        "system_prompt": "You are a legal expert specializing in contract analysis."
    },
    "enabled": true
})
```

**Tool is live immediately.**

### Adding a NATIVE Handler (Requires Deploy)

```python
# mcp_server/executor/handlers/legal/clause_finder.py
class ClauseFinderHandler(BaseNativeHandler):
    slug = "clause_finder"
    
    async def execute(self, context, input_data):
        document_text = input_data["document_text"]  # Already resolved
        clause_type = input_data["clause_type"]
        
        # Your complex logic here
        clauses = self._find_clauses(document_text, clause_type)
        
        return {"clauses": clauses, "count": len(clauses)}

# Register in DI container
handler_registry.register(ClauseFinderHandler(db=db))
```

### Running Tests

```bash
# All executor tests
python -m pytest mcp_server/executor/tests/ -v

# Specific test
python -m pytest mcp_server/executor/tests/test_template_executor.py -v
```

---

## 12. Alignment with Context Engine

### Contract Summary

| Context Engine Expects               | MCP Server Provides          |
|--------------------------------------|------------------------------|
| `get_available_tools(domain, tier)`  | ✅ Returns filtered tool list |
| `execute_tool(tool_name, arguments)` | ✅ Returns ExecutionResult    |
| `success`, `data`, `error` fields    | ✅ ExecutionResult has these  |
| `latency_ms`, `tokens_used`          | ✅ Tracked and returned       |
| Business filtering by domain/tier    | ✅ Gateway handles this       |

### Data Flow

```
Context Engine                         MCP Server
─────────────────────────────────────────────────────────────────
1. MCPToolLoader.load()           →    get_available_tools()
                                       ↓
                                       Filter by domain/tier
                                       ↓
                                  ←    {tools: [...]}

2. LLMToolSelector.select()            (LLM picks tools)

3. ToolInvoker.execute()          →    execute_tool()
                                       ↓
                                       Access control check
                                       ↓
                                       Route to executor
                                       ↓
                                       Validate input
                                       ↓
                                       Resolve inputs
                                       ↓
                                       Execute (LLM or handler)
                                       ↓
                                  ←    {success, data, latency_ms}

4. ToolMessage                         (Context Engine builds prompt)
```

---

*Last updated: February 2026*  
*Maintained by OmInsights Engineering Team*