# MCP Server Developer Guide

Status: current development guide.
Last validated: 2026-05-19.

## Start Here

MCP Server has one stable public contract:

1. Discover tools through `get_available_tools`.
2. Execute tools through `execute_tool`.

Do not bypass the gateway. Do not duplicate access checks outside the gateway. Do not add vertical-specific Python handlers for prompt-shaped work; use template tools.

Embedding clients and prompt rendering are shared runtime helpers, not executor-root concerns. Keep retrieval provider helpers under `mcp_server/retrieval/` and template prompt helpers under `mcp_server/executor/template_tools/`.

## Add A Template Tool

Template tools are the default path for new vertical capabilities.

1. Add or update a JSON catalog record in `scripts/tool_catalog/tools/`.
2. Include clear `description`, `usage_examples`, `selection_hint`, `input_schema`, `requires`, `provides`, `side_effect`, `timeout_class`, and `selection_visibility`.
3. Put the prompt under `implementation.prompt_template`.
4. If the output feeds product state or structured extraction, set `implementation.enforce_output_schema=true` and provide `output_schema`.
5. For evidence-aware tools, declare artifact contracts:
   - Providers set `provides` and `output_artifacts` with `source_id`, `requires_scope`, `supports_citations`, `source_path`, `schema_version`, and prompt/cache flags.
   - Required consumers set `requires=["evidence_chunks"]` and `input_contract.accepted_context.evidence_chunks.mode="required"`.
   - Optional consumers set `mode="optional_when_scoped"` and include `use_when`, `avoid_when`, `preferred_sources`, `max_items`, `max_tokens`, `min_items`, `requires_citations`, and `on_insufficient`.
   - Do not add document filename fields just to make retrieval work; filenames are labels. Business Service must resolve UX scope to `document_id`, `document_ids`, or `project_id`.
   - Do not put evidence-routing intelligence in MCP resolvers. CE plans required/optional evidence; MCP executes provider tools and validates mechanical schemas.
6. Run:

```bash
python3 -m scripts.seed_tools
pytest -q
```

## Add A Native Tool

Native tools are for algorithmic work that cannot live as tool metadata or a prompt.

Use native handlers for retrieval, ranking, deterministic transformations, and low-level data operations. Do not use native handlers for vertical-specific text analysis that can be a template tool.

Steps:

1. Add retrieval capability packages under `mcp_server/retrieval/{capability}/`. Add non-retrieval native handlers under a clearly named domain package and register them in `HandlerContainer`.
2. Subclass `NativeToolHandlerBase` or implement `NativeToolHandlerProtocol`.
3. Register the handler in `HandlerContainer`.
4. Add or update a seeded tool JSON record with `implementation.type=native` and `implementation.handler`.
5. Add tests for scope, no-result behavior, errors, and result shape.

## Add An Input Resolver

Resolvers turn explicit references into executable input. They do not infer document scope from free-text queries.

Examples:

| Resolver | Input | Output |
|---|---|---|
| `DocumentResolver` | `document_id` | `document_text` |
| `MultiDocumentResolver` | `document_ids` | `document_texts` |

Rules:

- Resolvers must enforce tenant scope.
- Resolvers must be vertical-agnostic and deterministic.
- Do not add query-to-`document_id` guessing to MCP resolvers. CE evidence planning owns evidence decisions; BS provides trusted executable scope.
- Product-state context should come from Business Service as explicit request/context fields, not by adding broad MCP reads.
- Register resolvers in `ResolverContainer`.

## Add A Data Or Provider Adapter

Adapters are the boundary for external data and third-party APIs.

Current example:

```text
retrieval/DocumentCorpusProtocol
  -> adapters/business_service/BusinessServiceDocumentCorpus
```

Future examples:

```text
adapters/legal_precedent/
adapters/court_provider/
adapters/tax_provider/
adapters/search_service/
```

Adapter rules:

- Own transport, auth, retries, rate limits, timeouts, and response normalization.
- Expose a narrow capability protocol.
- Do not let handlers or executors own provider SDK details.
- Use `side_effect=external_read` or `external_write` accurately in tool metadata.

## Config And Execution Policy

Config lives in `mcp_server/config/mcp_server_config.yaml`.

Important sections:

| Section | Purpose |
|---|---|
| `server` | App identity, environment, transport, and strict local-provider guard |
| `llm` | Template-tool model provider routing |
| `resolver` | Document resolver chunk/content limits |
| `retrieval.vector_index_name` | Business Service document-chunk vector index name |
| `retrieval.embedding` | Query embedding provider/model/dimensions, timeout/retry/circuit policy, optional startup probe, and optional required corpus contract |
| `mongo` | MCP-owned database/collection names |
| `redis` | Catalog cache coordination |
| `catalog` | Tool catalog cache behavior |
| `execution.timeouts_seconds` | Runtime limits by tool `timeout_class` |

Environment overrides belong in `mcp_server/config/loader.py`, not in handlers or executors.
In `stage`, `staging`, `prod`, and `production`, startup fails fast if OpenAI-capable LLM routing or OpenAI retrieval embeddings are configured without `OPENAI_API_KEY`.

## Script Ownership

Scripts are not MCP request runtime. Keep only scripts with a clear owner:

| Script | Owner | Purpose |
|---|---|---|
| `scripts/seed_tools.py` | Release/admin control plane | Seeds `mcp-server.tools` from the JSON catalog. Required whenever seeded tool metadata changes. |
| `scripts/tool_catalog/tools/*.json` | Tool catalog source of truth | Data-defined system tool records consumed by `seed_tools.py`. |
| `scripts/create_vector_index.py` | Ops/setup | Creates or prints the Atlas Vector Search index definition for the current Business Service document-chunk data plane. |
| `scripts/build_image.sh` | Local developer helper | Manual Docker image build wrapper; not used by prod runtime. |

Delete stale scripts instead of leaving compatibility helpers for removed architectures.

## Testing Checklist

Run full verification before review:

```bash
make test-unit
make test-coverage
make verify
```

Focused suites:

| Area | Command |
|---|---|
| Architecture boundaries | `python -m pytest tests/unit/architecture -q` |
| Input resolvers | `python -m pytest tests/unit/executor/resolvers -q` |
| Document search | `python -m pytest tests/unit/retrieval/document_search -q` |
| Template execution | `python -m pytest tests/unit/executor/template -q` |
| Catalog cache/analytics | `python -m pytest tests/unit/tool_catalog -q` |
| Internal routes | `python -m pytest tests/unit/api/internal -q` |

## Common Mistakes

- Adding tool routing logic to CE instead of tool metadata.
- Adding a native handler for a vertical prompt.
- Reading Business Service collections directly, or reaching through `_corpus.documents` / `_corpus.document_chunks`, instead of using `DocumentCorpusProtocol` methods.
- Seeding a tool without running the seed script and invalidating/restarting MCP.
- Assuming `output_schema` enforces JSON without `implementation.enforce_output_schema=true`.
- Treating `idempotency_key` as optional for future write/external-write tools.
- Recreating `mcp_server/core/interfaces.py` or flat DI/provider walls.
- Letting deployed OpenAI-capable provider paths start without `OPENAI_API_KEY`.
