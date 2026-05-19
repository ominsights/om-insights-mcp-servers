# MCP Server Production Runbook

> **For:** Production support and platform engineers
> **Service:** MCP Server (`8001`)
> **Last updated:** 2026-05-18

MCP Server executes tools for Context Engine. It owns the tool catalog and execution logs in `mcp-server`, reads document metadata/chunks from Business Service through the document-corpus adapter boundary, and exposes one MCP Streamable HTTP endpoint at `/mcp`.

## Quick Checks

```bash
# Shallow process check
curl http://localhost:8001/ping

# MongoDB, catalog readiness, and Redis catalog-cache status
curl http://localhost:8001/health

# MCP protocol endpoint used by Context Engine
echo "http://localhost:8001/mcp"
```

Expected `/health` signals:

| Field | Meaning |
|---|---|
| `status` | `healthy` only when MongoDB ping succeeds |
| `tool_catalog` | `ready` when startup initialized the catalog singleton |
| `redis_catalog_cache` | `enabled` when Redis cache coordination is connected, otherwise `disabled` |

Redis is an optimization and multi-replica invalidation layer. If Redis is unavailable, MCP must continue with process memory plus MongoDB.

## Runtime Ownership

| Data | Database | Access Pattern |
|---|---|---|
| `tools` | `mcp-server` | MCP owns read/write analytics and catalog cache |
| `tool_executions` | `mcp-server` | MCP writes execution audit records |
| `documents` | `business-service` | Read through `BusinessServiceDocumentCorpus` only |
| `document_chunks` | `business-service` | Read through `BusinessServiceDocumentCorpus` only |

Do not add new direct Business Service collection reads inside handlers or resolvers. Add a capability-scoped adapter instead.

## Key Log Fields

| Field | Description |
|---|---|
| `execution_id` | Unique execution id, e.g. `exec_a1b2c3d4e5f6` |
| `tool_slug` | Tool being executed |
| `business_id` | Tenant id |
| `query_id` / `trace_id` | Cross-service correlation ids |
| `latency_ms` | Execution time |
| `tokens_used` | LLM tokens consumed by template tools |
| `alert_type` | Slow-path alert category |
| `idempotency_key` | Retry key for `write` / `external_write` tools |

## Alerts

| Alert | Threshold | Action |
|---|---:|---|
| `slow_execution_warning` | `>= 8000ms` | Check provider latency, DB latency, and tool complexity |
| `slow_execution_critical` | `>= 25000ms` | Investigate immediately; user-facing timeout risk |
| `TOOL_EXECUTION_TIMEOUT` | `execution.timeouts_seconds.{fast,standard,slow}` | Check tool `timeout_class`, provider health, and handler path |
| `llm_slow_warning` | `>= 5000ms` | Check OpenAI/Bedrock latency |
| `llm_slow_critical` | `>= 15000ms` | Escalate provider or timeout-budget risk |

## Common Incidents

### Tool Not Found

```bash
mongosh mcp-server --eval 'db.tools.findOne({slug: "document_search"})'
mongosh mcp-server --eval 'db.tools.find({enabled: true}, {slug: 1, implementation: 1})'
```

Resolution:
- Verify the seed catalog contains the tool under `scripts/tool_catalog/tools/`.
- Run the seed script against `MCP_MONGODB_DATABASE=mcp-server`.
- Invalidate catalog cache through `/internal/cache/invalidate-tools?business_id=<id>`.

### Catalog Cache Stale

Symptoms:
- New/updated tool record is present in MongoDB but CE discovery still sees the old shape.

Resolution:
- Check `/health` for `redis_catalog_cache`.
- Call `/internal/cache/invalidate-tools?business_id=<id>`.
- If Redis is disabled, every replica has its own process cache; restart stale replicas or wire Redis before horizontal scale.

### Tool Execution Timeout

```bash
mongosh mcp-server --eval 'db.tool_executions.find({error_message: /timed out/}).sort({executed_at: -1}).limit(10)'
```

Resolution:
- Confirm tool metadata has the right `timeout_class`: `fast`, `standard`, or `slow`.
- Native handlers should keep DB queries indexed and bounded.
- Template tools should use the smallest adequate model and prompt.
- Do not raise global timeouts to hide a slow tool. Fix the tool path first.

### Duplicate Write Blocked

MCP blocks a second successful execution when all are true:
- `side_effect` is `write` or `external_write`
- the same `business_id`, `tool_slug`, and `idempotency_key` already succeeded

This protects retries from creating duplicate external side effects. Read-only tools are not blocked.

### Document Search Returns No Results

Check:
- The user request included valid `business_id`.
- Business Service has documents/chunks for that business.
- Evidence-planned document scope values are actual `document_id`, `document_ids`, or `project_id` values. Filename matching is only a mechanical resolver path for tools that explicitly request it, not CE evidence-graph scope.
- Text/vector indexes exist for `business-service.document_chunks`.

Useful probes:

```bash
mongosh business-service --eval 'db.documents.find({business_id: "biz_123"}, {document_id: 1, filename: 1}).limit(5)'
mongosh business-service --eval 'db.document_chunks.find({business_id: "biz_123"}, {document_id: 1, text: 1}).limit(3)'
```

### LLM Provider Failure

Resolution:
- OpenAI: verify `OPENAI_API_KEY` and provider status.
- Bedrock: verify AWS credentials, region, and model access.
- `provider=local` is allowed only outside strict environments unless the explicit test override is set.

## MongoDB Queries

```javascript
// Average latency by tool over 24h
db.tool_executions.aggregate([
  {$match: {executed_at: {$gte: new Date(Date.now() - 24*60*60*1000)}}},
  {$group: {
    _id: "$tool_slug",
    avg_latency: {$avg: "$latency_ms"},
    max_latency: {$max: "$latency_ms"},
    total: {$sum: 1},
    failures: {$sum: {$cond: ["$success", 0, 1]}}
  }},
  {$project: {
    tool: "$_id",
    avg_latency: {$round: ["$avg_latency", 0]},
    max_latency: 1,
    total: 1,
    error_rate_pct: {$round: [{$multiply: [{$divide: ["$failures", "$total"]}, 100]}, 1]}
  }},
  {$sort: {total: -1}}
])
```

```javascript
// Most common failures over 24h
db.tool_executions.aggregate([
  {$match: {
    executed_at: {$gte: new Date(Date.now() - 24*60*60*1000)},
    success: false
  }},
  {$group: {_id: "$error_message", count: {$sum: 1}, tools: {$addToSet: "$tool_slug"}}},
  {$sort: {count: -1}},
  {$limit: 10}
])
```

## Environment Variables

| Variable | Required | Purpose |
|---|---|---|
| `MONGODB_URI` | Yes | MongoDB connection string |
| `MCP_MONGODB_DATABASE` | Prod yes | MCP-owned database, normally `mcp-server` |
| `BUSINESS_DATABASE` | Prod yes | Business Service database for document corpus reads |
| `MONGODB_DATABASE` | Local fallback only | Generic fallback; do not rely on it in production |
| `OPENAI_API_KEY` | If OpenAI | Template-tool LLM provider |
| `AWS_REGION` | If Bedrock | Bedrock provider region |
| `MCP_PORT` | No | Server port, default `8001` |
| `ENVIRONMENT` | Prod yes | Used for strict startup checks |

## Deployment Rules

- Run `python3 -m compileall mcp_server tests` and `pytest -q` before deploy.
- Run seed validation before changing tool catalog records.
- Keep `mcp_server/app.py` as an entrypoint. Bootstrap logic belongs under `mcp_server/bootstrap/`.
- New external APIs belong behind an adapter/provider package, then a tool implementation. Do not call third-party APIs directly from the tool gateway.
- New native handlers must be capability-scoped and metadata-driven. Do not encode vertical-specific product state in MCP.
