# MCP Server Developer Guide

> **For:** Developers adding tools or extending MCP Server  
> **Prerequisites:** Python 3.11+, MongoDB, understanding of async/await

---

## Table of Contents

1. [Core Concepts](#1-core-concepts)
2. [Adding a TEMPLATE Tool](#2-adding-a-template-tool)
3. [Adding a NATIVE Tool](#3-adding-a-native-tool)
4. [Input Resolvers](#4-input-resolvers)
5. [Testing](#5-testing)
6. [Common Patterns](#6-common-patterns)
7. [Troubleshooting](#7-troubleshooting)

---

## 1. Core Concepts

### The Gateway Pattern

MCP Server exposes exactly TWO tools to Context Engine:

```python
get_available_tools(domain, tier, business_id)  # Discovery
execute_tool(tool_name, arguments, ...)         # Execution
```

Everything else is internal. This keeps the contract simple.

### Tool Implementation Types

| Type | Executor | When to Use |
|------|----------|-------------|
| NATIVE | `NativeExecutor` | Complex Python logic, vector search |
| TEMPLATE | `TemplateExecutor` | LLM prompt wrappers |
| COMPOSITE | (future) | Chain multiple tools |
| EXTERNAL | (future) | Third-party API calls |

### The Execution Pipeline

Both executors follow the same pipeline:

```
1. Validate input (JSON Schema)
2. Resolve inputs (document_id → document_text)
3. Execute (handler or LLM)
4. Return ExecutionResult
```

---

## 2. Adding a TEMPLATE Tool

TEMPLATE tools are LLM prompt wrappers. **No code deploy needed.**

### Step 1: Design Your Tool

```
Name: Contract Risk Analyzer
Purpose: Identify risks in contracts
Input: document_id (string)
Output: List of risks with severity
Tier: pro (paid feature)
Vertical: legal
```

### Step 2: Write the Prompt Template

```
Analyze this contract for potential risks:

{document_text}

Identify and categorize risks:
1. Liability risks (high/medium/low)
2. Termination clause issues
3. Indemnification concerns
4. Payment term risks

Format as JSON with structure:
{
  "risks": [{"type": "...", "severity": "...", "description": "..."}],
  "overall_risk_level": "high|medium|low"
}
```

### Step 3: Insert into MongoDB

```javascript
db.tools.insertOne({
  "_id": "contract_risk_analyzer",
  "tool_id": "contract_risk_analyzer",
  "name": "Contract Risk Analyzer",
  "slug": "contract_risk_analyzer",
  "description": "Analyze contracts for potential legal and business risks",
  "short_description": "Find risks in contracts",
  "version": "1.0.0",
  
  // Classification
  "vertical": "legal",
  "category": "analysis",
  "tier": "pro",
  "tags": ["contract", "risk", "legal"],
  
  // UI
  "icon": "alert-triangle",
  "display_order": 50,
  "is_featured": true,
  
  // Input Schema (JSON Schema format)
  "input_schema": {
    "type": "object",
    "properties": {
      "document_id": {
        "type": "string",
        "description": "ID of the contract document to analyze"
      }
    },
    "required": ["document_id"]
  },
  
  // Implementation
  "implementation": {
    "type": "template",
    "prompt_template": "Analyze this contract for potential risks:\n\n{document_text}\n\nIdentify and categorize risks...",
    "model": "gpt-4o-mini",
    "max_tokens": 2000,
    "temperature": 0.3,
    "system_prompt": "You are a legal expert specializing in contract risk analysis. Always respond in valid JSON."
  },
  
  "enabled": true,
  "deprecated": false,
  "created_at": new Date(),
  "updated_at": new Date()
})
```

### Step 4: Test It

```bash
# Via MCP client or test script
python3 -m scripts.test_tools --tool contract_risk_analyzer --document_id "doc_123"
```

**Tool is live immediately. No deploy needed.**

---

## 3. Adding a NATIVE Tool

NATIVE tools are Python handlers for complex logic.

### Step 1: Create the Handler

```python
# mcp_server/executor/handlers/legal/clause_finder.py

from typing import Dict, Any
from mcp_server.executor.handlers.base import BaseNativeHandler
from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.handlers.clause-finder")


class ClauseFinderHandler(BaseNativeHandler):
    """
    Find specific clause types in legal documents.
    
    Uses NLP/regex patterns to identify:
    - Termination clauses
    - Indemnification clauses
    - Limitation of liability
    - Force majeure
    """
    
    slug = "clause_finder"
    
    async def execute(self, context: Dict[str, Any], input_data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Execute clause finding.
        
        Args:
            context: {business_id, user_id}
            input_data: {document_text, clause_types}
        
        Returns:
            {clauses: [...], count: int}
        """
        document_text = input_data["document_text"]  # Already resolved by DocumentResolver
        clause_types = input_data.get("clause_types", ["termination", "indemnification"])
        
        logger.info("Finding clauses", 
            business_id=context.get("business_id"),
            clause_types=clause_types)
        
        # Your complex logic here
        clauses = []
        for clause_type in clause_types:
            found = self._find_clause(document_text, clause_type)
            if found:
                clauses.append({
                    "type": clause_type,
                    "text": found["text"],
                    "start_position": found["start"],
                    "confidence": found["confidence"]
                })
        
        return {
            "clauses": clauses,
            "count": len(clauses),
            "document_length": len(document_text)
        }
    
    def _find_clause(self, text: str, clause_type: str) -> Dict[str, Any] | None:
        """Find a specific clause type in text."""
        # Implementation: regex, NLP, or ML model
        patterns = {
            "termination": r"terminat(e|ion|ing)",
            "indemnification": r"indemnif(y|ication|ied)",
            # ... more patterns
        }
        # ... implementation
        pass
```

### Step 2: Register in DI Container

```python
# mcp_server/di/executor_container.py

from mcp_server.executor.handlers.legal.clause_finder import ClauseFinderHandler

def _create_handler_registry(
    document_search_handler: DocumentSearchHandler,
    clause_finder_handler: ClauseFinderHandler,  # Add this
) -> HandlerRegistry:
    registry = HandlerRegistry()
    registry.register(document_search_handler)
    registry.register(clause_finder_handler)  # Add this
    return registry


class ExecutorContainer(containers.DeclarativeContainer):
    # ... existing code ...
    
    # Add handler provider
    clause_finder_handler = providers.Singleton(
        ClauseFinderHandler,
        db=db,
    )
    
    # Update handler registry
    handler_registry = providers.Singleton(
        _create_handler_registry,
        document_search_handler=document_search_handler,
        clause_finder_handler=clause_finder_handler,  # Add this
    )
```

### Step 3: Add Tool Definition to MongoDB

```javascript
db.tools.insertOne({
  "_id": "clause_finder",
  "tool_id": "clause_finder",
  "name": "Clause Finder",
  "slug": "clause_finder",
  "description": "Find specific clause types in legal documents",
  "vertical": "legal",
  "tier": "pro",
  "category": "analysis",
  
  "input_schema": {
    "type": "object",
    "properties": {
      "document_id": {"type": "string"},
      "clause_types": {
        "type": "array",
        "items": {"type": "string"},
        "default": ["termination", "indemnification"]
      }
    },
    "required": ["document_id"]
  },
  
  "implementation": {
    "type": "native",
    "handler": "clause_finder"  // Must match handler.slug
  },
  
  "enabled": true
})
```

### Step 4: Write Tests

```python
# tests/executor/test_clause_finder.py

import pytest
from mcp_server.executor.handlers.legal.clause_finder import ClauseFinderHandler


class TestClauseFinderHandler:
    @pytest.fixture
    def handler(self):
        return ClauseFinderHandler(db=None)  # Mock DB if needed
    
    @pytest.mark.asyncio
    async def test_find_termination_clause(self, handler):
        context = {"business_id": "test_biz"}
        input_data = {
            "document_text": "This agreement may be terminated by either party...",
            "clause_types": ["termination"]
        }
        
        result = await handler.execute(context, input_data)
        
        assert result["count"] >= 1
        assert any(c["type"] == "termination" for c in result["clauses"])
```

### Step 5: Deploy

```bash
# Run tests
python3 -m pytest tests/executor/test_clause_finder.py -v

# Deploy (your CI/CD process)
```

---

## 4. Input Resolvers

Resolvers enrich input data before execution. Both TEMPLATE and NATIVE tools use them.

### Built-in Resolvers

| Resolver | Input Field | Output Field | Purpose |
|----------|-------------|--------------|---------|
| `DocumentResolver` | `document_id` | `document_text` | Fetch document content |
| `ClientResolver` | `client_id` | `client_profile` | Fetch client info |

### How Resolvers Work

```python
# Before resolution
input_data = {"document_id": "doc_123", "query": "termination"}

# After resolution (automatic)
input_data = {
    "document_id": "doc_123",
    "document_text": "This agreement is made between...",  # Added!
    "query": "termination"
}
```

### Creating a Custom Resolver

```python
# mcp_server/executor/resolvers/matter_resolver.py

from mcp_server.executor.resolvers.base import BaseResolver


class MatterResolver(BaseResolver):
    """Resolve matter_id to matter details."""
    
    input_field = "matter_id"
    output_field = "matter_details"
    
    async def _resolve_impl(self, input_value: str, context: Dict[str, Any]) -> Dict[str, Any]:
        business_id = context.get("business_id")
        
        # Fetch from MongoDB
        matter = await self._db["matters"].find_one({
            "_id": input_value,
            "business_id": business_id  # Tenant isolation!
        })
        
        if not matter:
            raise ResolverError(
                message=f"Matter not found: {input_value}",
                resolver_type="matter",
                input_field="matter_id"
            )
        
        return {
            "matter_number": matter["number"],
            "client_name": matter["client_name"],
            "matter_type": matter["type"],
            "status": matter["status"]
        }
```

Register in DI container:

```python
matter_resolver = providers.Singleton(MatterResolver, db=db)

resolver_registry = providers.Singleton(
    _create_resolver_registry,
    document_resolver=document_resolver,
    client_resolver=client_resolver,
    matter_resolver=matter_resolver,  # Add this
)
```

---

## 5. Testing

### Test Structure

```
tests/
└── executor/
    ├── test_template_executor.py
    ├── test_native_executor.py
    ├── test_document_resolver.py
    └── test_client_resolver.py
```

### Running Tests

```bash
# All tests
python3 -m pytest tests/ -v

# Specific file
python3 -m pytest tests/executor/test_template_executor.py -v

# With coverage
python3 -m pytest tests/ --cov=mcp_server --cov-report=html
```

### Test Patterns

```python
import pytest
from unittest.mock import AsyncMock, MagicMock

class TestTemplateExecutor:
    @pytest.fixture
    def mock_llm_client(self):
        client = AsyncMock()
        client.invoke.return_value = ("LLM response", 100)
        return client
    
    @pytest.fixture
    def executor(self, mock_llm_client):
        return TemplateExecutor(
            llm_client=mock_llm_client,
            resolver_registry=ResolverRegistry()
        )
    
    @pytest.mark.asyncio
    async def test_execute_basic(self, executor):
        tool = MagicMock()
        tool.slug = "test_tool"
        tool.implementation = {
            "type": "template",
            "prompt_template": "Analyze: {query}",
            "model": "gpt-4o-mini"
        }
        tool.input_schema = {}
        
        result = await executor.execute(
            tool=tool,
            context={"business_id": "test"},
            input_data={"query": "test query"}
        )
        
        assert result.success
        assert "response" in result.data
```

---

## 6. Common Patterns

### Pattern 1: Tenant Isolation

Always filter by `business_id`:

```python
# GOOD
document = await db["documents"].find_one({
    "_id": document_id,
    "business_id": business_id  # Tenant isolation
})

# BAD - Security risk!
document = await db["documents"].find_one({"_id": document_id})
```

### Pattern 2: Typed Exceptions

Use typed exceptions for clear error handling:

```python
from mcp_server.exceptions import (
    ToolNotFoundError,
    InputValidationError,
    ResolverError
)

# GOOD
raise InputValidationError(
    message="Query is required",
    tool_slug="document_search",
    field="query",
    expected_type="string"
)

# BAD - Generic exception
raise Exception("Query is required")
```

### Pattern 3: Structured Logging

Use StructuredLogger for consistent logs:

```python
from shared_layer.logging import StructuredLogger

logger = StructuredLogger.get_logger("mcp-server.my-component")

# GOOD
logger.info("Tool executed",
    tool_slug=tool.slug,
    business_id=business_id,
    latency_ms=latency)

# BAD - Unstructured
print(f"Tool {tool.slug} executed in {latency}ms")
```

### Pattern 4: Async All The Way

Never mix sync and async:

```python
# GOOD
async def execute(self, ...):
    result = await self._db["tools"].find_one(...)
    return result

# BAD - Blocks event loop
def execute(self, ...):
    result = self._db["tools"].find_one(...)  # Sync call!
    return result
```

---

## 7. Troubleshooting

### Tool Not Found

```
Error: Tool not found: my_tool
```

**Fix:** Check MongoDB `tools` collection:
```javascript
db.tools.findOne({slug: "my_tool"})
```

### Handler Not Found

```
Error: Handler not found: my_handler
```

**Fix:** Ensure handler is registered in DI container and `handler.slug` matches tool's `implementation.handler`.

### Resolver Error

```
Error: business_id required for document access
```

**Fix:** Pass `business_id` in context:
```python
context = {"business_id": "kumar_law_001"}
```

### LLM Invocation Failed

```
Error: OpenAI API error: 401 Unauthorized
```

**Fix:** Check `OPENAI_API_KEY` environment variable or `mcp_server_config.yaml`.

---

## Quick Reference

### Tool Schema Fields

| Field | Required | Description |
|-------|----------|-------------|
| `tool_id` | Yes | Unique identifier |
| `name` | Yes | Display name |
| `slug` | Yes | URL-safe identifier |
| `description` | Yes | Full description for LLM |
| `vertical` | Yes | `all`, `legal`, `ca` |
| `tier` | Yes | `free`, `pro`, `enterprise` |
| `category` | Yes | `search`, `analysis`, `generation` |
| `input_schema` | Yes | JSON Schema for validation |
| `implementation` | Yes | Type-specific config |
| `enabled` | Yes | Is tool active |

### ExecutionResult Fields

| Field | Type | Description |
|-------|------|-------------|
| `success` | bool | Did execution succeed |
| `data` | dict | Result data (if success) |
| `error` | str | Error message (if failed) |
| `error_code` | str | Programmatic error code |
| `latency_ms` | int | Execution time |
| `tokens_used` | int | LLM tokens (TEMPLATE only) |

---

*Last updated: March 2026*
