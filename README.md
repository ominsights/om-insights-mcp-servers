# OmInsights MCP Server

> **Version:** 2.0.0  
> **Tech Stack:** Python 3.11, FastMCP, MongoDB, AWS Bedrock  
> **Port:** 8001  
> **Status:** Production Ready

---

## What This Is

**MCP Server is the toolbox of OmInsights - and tools ARE our product.**

Every query a user makes eventually calls a tool. The tools are what deliver value:

- Search documents
- Find precedents
- Analyze contracts
- Generate drafts
- Look up tax provisions

**One sentence:** "MCP Server is WHERE tools live, HOW they execute, and the foundation of our business."

---

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Seed tools (first time only)
python -m scripts.seed_tools

# Run server
python -m mcp_server.main --transport sse --port 8001
```

**MCP Endpoint:** `http://localhost:8001/sse`

---

## Key Concept: Tools as Data

Tools are stored in MongoDB, not hardcoded. This allows:

- Adding TEMPLATE tools without code deploy
- Full analytics on every tool
- A/B testing tools
- Versioning and deprecation

**TEMPLATE is our scaling superpower:** Most new tools can be TEMPLATE type - just insert a MongoDB document.

---

## Tool Tiers

| Tier           | Who Gets It  | Examples                                        |
|----------------|--------------|-------------------------------------------------|
| **Free**       | All users    | document_search, document_summary               |
| **Pro**        | Paid users   | precedent_finder, contract_analyzer, gst_lookup |
| **Enterprise** | Custom deals | Custom tools, API access                        |

---

## Verticals

| Vertical  | Domain  | Tools                                                |
|-----------|---------|------------------------------------------------------|
| **Core**  | `all`   | Document Search, Summary, Q&A                        |
| **Legal** | `legal` | Precedent Finder, Contract Analyzer, Draft Generator |
| **CA**    | `ca`    | GST Lookup, Income Tax Lookup, Financial Analyzer    |

---

## Four Implementation Types

| Type          | When to Use                   | Deploy Needed? |
|---------------|-------------------------------|----------------|
| **NATIVE**    | Complex logic (vector search) | Yes            |
| **TEMPLATE**  | LLM prompt-based              | No             |
| **COMPOSITE** | Chain of tools                | No             |
| **EXTERNAL**  | External API calls            | No             |

---

## Adding a New TEMPLATE Tool (No Deploy!)

Just insert into MongoDB:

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
    "prompt_template": "Summarize the following contract...\n\n{document_text}",
    "model": "anthropic.claude-3-haiku-20240307-v1:0",
    "max_tokens": 1000
  },
  "enabled": true
})
```

**Tool is live immediately. No code deploy.**

---

## Environment Variables

```bash
# MongoDB
MONGODB_URI=mongodb+srv://...
MONGODB_DATABASE=ominsights

# AWS Bedrock
AWS_REGION=us-east-1

# Server
MCP_PORT=8001
LOG_LEVEL=INFO
```

---

## API Endpoints

| Endpoint                       | Description          |
|--------------------------------|----------------------|
| `GET /health`                  | Health check         |
| `GET /tools`                   | List all tools       |
| `GET /tools/{domain}?tier=pro` | List tools by domain |

---

## Related Services

| Service              | Relationship                        |
|----------------------|-------------------------------------|
| **Context Engine**   | Calls MCP Server for tool execution |
| **Business Service** | Reads tool definitions for UI       |
| **Admin Portal**     | Displays tool catalog               |

---

## Documentation

See [MCP_SERVER_ARCHITECTURE.md](docs/MCP_SERVER_ARCHITECTURE.md) for complete architecture documentation.

---

## Project Structure

```
om-insights-mcp-servers/
├── mcp_server/
│   ├── main.py                 # Entry point
│   ├── models/                 # Data models
│   ├── registry/               # Tool registry
│   ├── executor/               # Tool executors
│   └── tools/                  # MCP wrappers
├── scripts/
│   └── seed_tools.py           # Seed MVP tools
├── requirements.txt
└── MCP_SERVER_ARCHITECTURE.md
```

---

*OmInsights MCP Server - Professional Intelligence Tools*