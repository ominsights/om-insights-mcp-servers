# OmInsights MCP Server

> **Version:** 2.1.0  
> **Port:** 8001  
> **Status:** Production Ready (8.5/10)

For first-run setup, CodeArtifact access, local commands, and shared-layer override instructions, see `CONTRIBUTING.md`.

---

## What Is This?

MCP Server is the **tool execution engine** for OmInsights WorkBench. Every user query eventually calls a tool here:

- Search documents → `document_search` (NATIVE)
- Analyze contracts → `contract_analyzer` (TEMPLATE)
- Find precedents → `precedent_finder` (TEMPLATE)
- Generate drafts → `draft_generator` (TEMPLATE)

**One sentence:** MCP Server is WHERE tools live and HOW they execute.

---

## Quick Start

```bash
# 1. Install
pip install -r requirements.txt

# 2. Configure
cp .env.example .env
# Edit .env with local/test values, then export it for this shell.
set -a
source .env
set +a

# 3. Seed tools
python3 -m scripts.seed_tools

# 4. Run Streamable HTTP
python3 -m mcp_server.app --transport streamable-http --port 8001
```

Modern MCP endpoint: `http://localhost:8001/mcp`

---

## The Big Idea: Tools as Data

Tools are stored in MongoDB, not hardcoded. This means:

| Benefit | How |
|---------|-----|
| Add tools without deploy | Insert MongoDB document → tool is live |
| Full analytics | Every execution logged |
| A/B testing | Enable/disable tools per business |
| Versioning | Deprecate old tools gracefully |

**TEMPLATE tools are our scaling superpower** - most new tools are just LLM prompts stored in MongoDB.

---

## How It Works

```
User Query → Context Engine → MCP Server → Tool Result
                   │                │
                   │                ├── get_available_tools()
                   │                │   (returns tools for this business)
                   │                │
                   │                └── execute_tool()
                   │                    (runs the selected tool)
                   │
                   └── LLM decides which tool to use
```

Context Engine is the "brain" (decides WHAT to do).  
MCP Server is the "hands" (does the work).

---

## Four Tool Types

| Type | When to Use | Deploy? | Example |
|------|-------------|---------|---------|
| **NATIVE** | Complex Python logic | Yes | Vector search, multi-step |
| **TEMPLATE** | LLM prompt wrapper | No | Contract analysis, summaries |
| **COMPOSITE** | Chain of tools | No | Search → Summarize |
| **EXTERNAL** | Third-party API | No | Indian Kanoon API |

Currently implemented: NATIVE ✅, TEMPLATE ✅

---

## Adding a New Tool

### TEMPLATE Tool (No Deploy!)

Insert into MongoDB:

```javascript
db.tools.insertOne({
  "_id": "contract_summary",
  "name": "Contract Summary",
  "slug": "contract_summary",
  "description": "Summarize key terms from a contract",
  "vertical": "legal",
  "tier": "pro",
  "category": "analysis",
  "input_schema": {
    "type": "object",
    "properties": {
      "document_id": {"type": "string"}
    },
    "required": ["document_id"]
  },
  "implementation": {
    "type": "template",
    "prompt_template": "Summarize this contract:\n\n{document_text}",
    "model": "gpt-4o-mini",
    "max_tokens": 1000
  },
  "enabled": true
})
```

**Tool is live immediately.**

### NATIVE Tool (Requires Deploy)

1. Create handler in `executor/handlers/`
2. Register in DI container
3. Add tool definition to MongoDB with `type: "native"`

---

## Project Structure

```
mcp_server/
├── app.py                    # Entry point (FastMCP + async motor)
├── config/
│   └── mcp_server_config.yaml
│
├── core/
│   └── interfaces.py         # Protocol definitions (contracts)
│
├── di/
│   └── executor_container.py # Dependency injection
│
├── executor/
│   ├── tool_executor.py      # Routes to correct executor
│   ├── template_executor.py  # TEMPLATE tools (LLM prompts)
│   ├── native_executor.py    # NATIVE tools (Python handlers)
│   ├── llm_client.py         # OpenAI/Bedrock client
│   ├── resolvers/            # Input enrichment (doc_id → content)
│   └── handlers/             # Native tool implementations
│
├── models/
│   ├── tool.py               # Tool definition model
│   ├── execution.py          # Execution log model
│   └── execution_result.py   # Result model
│
├── registry/
│   └── tool_registry.py      # MongoDB tool registry + cache
│
├── tools/
│   └── tool_gateway.py       # MCP gateway (2 meta-tools)
│
└── exceptions/
    └── tool_exceptions.py    # Typed exceptions
```

---

## Configuration

Edit `config/mcp_server_config.yaml`:

```yaml
llm:
  provider: "openai"          # or "bedrock" for production
  openai_api_key: "sk-..."
  openai_model: "gpt-4o-mini"

resolver:
  max_chunks: 10
  max_content_length: 50000

server:
  port: 8001
```

Environment variables override YAML:
- `OPENAI_API_KEY` → `llm.openai_api_key`
- `AWS_REGION` → `llm.bedrock_region`
- `MCP_PORT` → `server.port`
- `MCP_TRANSPORT` → `server.transport` (`http`, `streamable-http`)

---

## Running Tests

```bash
python3 -m pytest tests/ -v
```

All 23 tests should pass.

---

## Documentation

- **[Architecture Guide](docs/MCP_SERVER_ARCHITECTURE.md)** - Deep dive into design decisions
- **[Developer Guide](docs/DEVELOPER_GUIDE.md)** - How to add tools and extend

---

## Related Services

| Service | Relationship |
|---------|--------------|
| Context Engine (8000) | Calls MCP Server for tool execution |
| Business Service (8005) | Reads tool catalog for UI display |
| Admin Portal (4200) | Displays tools to users |

---

*OmInsights MCP Server - Professional Intelligence Tools*
