# MCP Server Architecture

Status: current runtime reference.
Last validated: 2026-05-19.

## Mental Model

MCP Server is the OmInsights tool runtime. Context Engine decides whether tools are useful; MCP Server exposes the tool catalog, enforces tool access, executes the selected tool, logs the execution, and returns a normalized result.

```mermaid
flowchart TD
  CE["Context Engine"] --> GW["MCP Gateway"]
  GW --> DISC["get_available_tools"]
  GW --> EXEC["execute_tool"]
  DISC --> REG["ToolCatalog<br/>mcp-server.tools"]
  EXEC --> ACL["enabled/tier/domain checks"]
  ACL --> ROUTER["ToolExecutor"]
  ROUTER --> TEMPLATE["TemplateExecutor"]
  ROUTER --> NATIVE["NativeExecutor"]
  TEMPLATE --> RES["InputResolverRegistry"]
  NATIVE --> RES
  NATIVE --> HANDLERS["NativeHandlerRegistry"]
  HANDLERS --> DOCSEARCH["document_search"]
  RES --> CORPUS["DocumentCorpusProtocol"]
  DOCSEARCH --> CORPUS
  CORPUS --> BSDB["business-service.documents<br/>business-service.document_chunks"]
  ROUTER --> LOGS["mcp-server.tool_executions"]
```

## Public Contract

MCP exposes exactly two gateway tools to CE:

| Tool | Purpose |
|---|---|
| `get_available_tools` | Return enabled, tenant-visible tools filtered by domain, tier, and category. |
| `execute_tool` | Validate access, execute a named tool, log the result, and return success/error data. |

Everything else is internal machinery. Do not add public gateway tools without updating `.kiro/steering/context-engine.md` and `.ai-playbooks/ce-mcp-playbook.md`.

## Runtime Ownership

| Concern | Owner / Module |
|---|---|
| FastMCP app creation | `mcp_server/bootstrap/app_factory.py` |
| Lifespan startup | `mcp_server/bootstrap/lifespan.py` |
| Provider startup guards | `mcp_server/bootstrap/provider_guards.py` |
| Mongo target selection | `mcp_server/bootstrap/database.py` |
| Tool catalog Redis setup | `mcp_server/bootstrap/redis.py` |
| CLI/import entrypoint | `mcp_server/app.py` |
| Tool catalog read/filter facade | `tool_catalog/facade.py` |
| Tool catalog storage and analytics counter store | `tool_catalog/repository.py` over `mcp-server.tools` |
| Tool catalog process/Redis cache coordination | `tool_catalog/cache.py` |
| Tool analytics counters | `tool_catalog/analytics.py` through `ToolAnalyticsRecorder` |
| Tool execution logs | `mcp-server.tool_executions` via `executor/tool_execution/execution_log_writer.py` |
| Current document corpus | `BusinessServiceDocumentCorpus` method adapter over Business Service Mongo collections |
| Tool execution gateway | `executor/tool_executor.py` |
| Tool execution mechanics | `executor/tool_execution/` for routing, timeout policy, idempotency, log shaping, and completion alerts |
| Template LLM tools | `TemplateExecutor` |
| Template prompt rendering | `executor/template_tools/prompt_renderer.py` |
| Native Python tools | `NativeExecutor` + `NativeHandlerRegistry` |
| Document retrieval capability | `retrieval/document_search/` |
| Retrieval embedding lifecycle | `retrieval/embeddings/` |
| Concrete embedding providers | `adapters/embedding_providers/` |
| Retrieval corpus contract | `retrieval/protocols.py` |
| Provider-backed legal authority search | `services/legal_authority/` with provider adapters under `adapters/{provider}/` |

## DI Shape

`ExecutorContainer` is a thin composition map. Provider details live in sub-containers:

| Container | Owns |
|---|---|
| `CorpusContainer` | Business Service document corpus adapter |
| `EmbeddingContainer` | Provider-neutral embedding lifecycle over configured provider adapters |
| `ResolverContainer` | Auto, single-document, and multi-document resolvers |
| `LLMContainer` | OpenAI/Bedrock/local/routing model clients |
| `HandlerContainer` | Native handler registry, document search handler, and MCP service handlers |
| `ExecutionContainer` | Template and native executors |

## Protocol Rule

Protocols live beside their domain:

| Domain | Protocol Module |
|---|---|
| Tool catalog | `tool_catalog/protocols.py` |
| Tool executor facades | `executor/protocols.py` |
| Input resolvers | `executor/resolvers/protocols.py` |
| Native handlers | `executor/handlers/protocols.py` |
| LLM clients | `executor/llm/protocols.py` |
| Retrieval corpus | `retrieval/protocols.py` |
| Retrieval embeddings | `retrieval/embeddings/protocols.py` |
| MCP service capabilities | `services/{capability}/protocols.py` |
| External/provider adapters | `adapters/{provider}/` implement narrow domain protocols |

Do not recreate `mcp_server/core/interfaces.py`.

## Tool Execution Paths

MCP executes tools. It does not decide whether evidence is needed. Context
Engine owns evidence planning after tool selection and before provider
execution; MCP exposes provider/consumer contracts through tool metadata and
returns the declared artifacts.

Evidence metadata used by CE:

| Field | Meaning |
|---|---|
| `provides` / `output_artifacts` | Provider artifact types, source identity, scope requirements, citation support, and promptability. |
| `requires` | Hard artifact dependencies. A required consumer should not run unless CE/MCP can produce sufficient evidence. |
| `input_contract.accepted_context` | Optional/required context hints such as `use_when`, `avoid_when`, `preferred_sources`, `max_items`, `max_tokens`, `min_items`, `requires_citations`, and `on_insufficient`. |
| `side_effect` | Provider eligibility for safe read-only evidence planning and materialization. |

Current Phase 1 provider: `document_search` provides `evidence_chunks` from
uploaded documents scoped by `document_id`, `document_ids`, or `project_id`.
Passive filenames are labels only. They must not become retrieval scope unless
Business Service resolves them to concrete document filters before CE calls MCP.

Template tool:

1. Resolve inputs.
2. Validate enriched input against `input_schema`.
3. Render prompt template through `TemplatePromptRenderer` without recursively expanding user-provided braces.
4. Invoke configured LLM provider.
5. If `implementation.enforce_output_schema` is true, parse JSON and validate `output_schema`.
6. Return `ExecutionResult`.

Native tool:

1. Validate input against `input_schema`.
2. Resolve inputs.
3. Load handler from `NativeHandlerRegistry`.
4. Execute handler.
5. Return `ExecutionResult`.

`external` and `composite` are model-supported but not wired executors today. Do not seed active tools of those types until provider adapters, execution policy, tests, and docs exist.

## Current Document Corpus Boundary

MCP currently reads Business Service document metadata and chunks for retrieval speed, but that access must stay behind method-level `DocumentCorpusProtocol` calls. Handlers, resolvers, and retrieval strategies ask for capabilities; only `BusinessServiceDocumentCorpus` knows Business Service collection names, query shapes, schema aliases, and vector/text/lexical search pipelines.

Retrieval runtime configuration is adapter-owned and typed:

```text
mcp_server_config.yaml -> retrieval.vector_index_name / retrieval.embedding -> typed settings -> EmbeddingContainer + CorpusContainer
mcp_server_config.yaml -> server + llm -> typed settings -> LLMContainer
```

Retrieval handlers and LLM provider clients should not read environment variables directly. Provider/model/dimension/timeout/retry/circuit overrides belong in `mcp_server/config/loader.py`; `retrieval/embeddings/`, `adapters/embedding_providers/`, and `executor/llm/` consume typed settings through DI. In `stage`, `staging`, `prod`, and `production`, `bootstrap/provider_guards.py` fails startup if OpenAI-capable LLM routing or OpenAI retrieval embeddings lack `OPENAI_API_KEY`.

Today:

```text
DocumentCorpusProtocol -> BusinessServiceDocumentCorpus -> MongoDB collections
```

Future:

```text
DocumentCorpusProtocol -> Search service / vector store / provider API
```

Handlers and resolvers should not directly reach into Business Service collections or raw corpus collection properties.

Owned MCP stores stay in their owning domains for now:

| Store | Current owner | Extract only when |
|---|---|---|
| `mcp-server.tools` | `tool_catalog/repository.py` behind `ToolCatalogRepositoryProtocol` / `ToolAnalyticsStoreProtocol` | A second storage backend appears or the catalog becomes a separate service. Do not expose raw collection handles from the facade/protocol. |
| `mcp-server.tool_executions` | `executor/tool_execution/` | Execution-log retention/indexing rules duplicate across domains, or evidence graph adds 2+ MCP-owned execution/evidence collections. |

## Horizontal Scaling Rules

- Tool catalog memory cache is process-local.
- Redis generation invalidation is wired when `catalog.enable_redis_cache=true` and Redis is reachable.
- Redis failure must not fail startup; MCP falls back to memory and MongoDB.
- Custom-tool publish/update/delete must call `/internal/cache/invalidate-tools`.
- `timeout_class` maps to `execution.timeouts_seconds`.
- `idempotency_key` protects successful duplicate `write` and `external_write` tool retries.

## What To Add Where

| Change | Location |
|---|---|
| New template tool | `scripts/tool_catalog/tools/*.json` |
| New native retrieval algorithm | `retrieval/{capability}/` |
| New retrieval runtime helper | `retrieval/` |
| New template-tool helper | `executor/template_tools/` |
| New input reference resolver | `executor/resolvers/` plus `ResolverContainer` |
| New external evidence provider | provider adapter under `adapters/{provider}/`, provider tool metadata in `scripts/tool_catalog/tools/*.json`, and CE evidence-planning support; keep source choice in CE, not resolvers |
| New tool implementation type | `models/tool.py`, executor implementation, DI wiring, seed validation, tests |
| New tool-catalog read/cache/analytics behavior | `tool_catalog/` plus bootstrap/tool-catalog tests |

## Verification

Before signoff:

```bash
make test-unit
make test-coverage
make verify
```

Run the explicit resolver suite before changing document input hydration behavior:

```bash
python -m pytest tests/unit/executor/resolvers -q
```
