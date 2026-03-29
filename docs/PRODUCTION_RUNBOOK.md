# MCP Server Production Runbook

> **For:** Production Support Engineers  
> **Service:** MCP Server (Port 8001)  
> **Last Updated:** March 2026

---

## Quick Reference

### Service Health Check

```bash
# Check if server is running
curl http://localhost:8001/health

# Check MongoDB connection
curl http://localhost:8001/health/db

# List available tools (verifies full stack)
curl "http://localhost:8001/sse" -d '{"method": "tools/call", "params": {"name": "get_available_tools", "arguments": {"domain": "all", "tier": "free"}}}'
```

### Key Log Fields

| Field | Description | Example |
|-------|-------------|---------|
| `execution_id` | Unique ID for this tool execution | `exec_a1b2c3d4e5f6` |
| `tool_slug` | Tool being executed | `document_search` |
| `business_id` | Tenant identifier | `kumar_law_001` |
| `query_id` | Query that triggered execution | `query_xyz123` |
| `latency_ms` | Execution time in milliseconds | `450` |
| `tokens_used` | LLM tokens consumed | `150` |
| `alert_type` | Alert category (if any) | `slow_execution_warning` |

### Alert Types

| Alert Type | Threshold | Severity | Action |
|------------|-----------|----------|--------|
| `slow_execution_warning` | >3s | Warning | Monitor, check LLM latency |
| `slow_execution_critical` | >10s | Critical | Investigate immediately |
| `llm_slow_warning` | >5s | Warning | Check OpenAI/Bedrock status |
| `llm_slow_critical` | >15s | Critical | Consider circuit breaker |

---

## Common Issues & Resolution

### 1. Tool Not Found

**Log Pattern:**
```json
{"level": "WARNING", "message": "Tool execution failed", "error": "Tool not found: xyz", "error_code": "TOOL_NOT_FOUND"}
```

**Diagnosis:**
```bash
# Check if tool exists in MongoDB
mongosh ominsights --eval 'db.tools.findOne({slug: "xyz"})'

# List all enabled tools
mongosh ominsights --eval 'db.tools.find({enabled: true}, {slug: 1, name: 1})'
```

**Resolution:**
- If tool should exist: Check `enabled` field, may be disabled
- If new tool: Run seed script or insert tool definition

---

### 2. Slow Execution (>3s)

**Log Pattern:**
```json
{"level": "WARNING", "message": "SLOW EXECUTION - Warning", "alert_type": "slow_execution_warning", "latency_ms": 4500, "tool_slug": "contract_analyzer"}
```

**Diagnosis:**
```bash
# Check recent slow executions
mongosh ominsights --eval 'db.tool_executions.find({latency_ms: {$gt: 3000}}).sort({executed_at: -1}).limit(10)'

# Check if specific tool is consistently slow
mongosh ominsights --eval 'db.tool_executions.aggregate([{$match: {tool_slug: "contract_analyzer"}}, {$group: {_id: null, avg_latency: {$avg: "$latency_ms"}, max_latency: {$max: "$latency_ms"}}}])'
```

**Resolution:**
- TEMPLATE tools: Check LLM provider status (OpenAI/Bedrock)
- NATIVE tools: Check MongoDB query performance, vector store
- If consistent: Consider optimizing prompt or adding caching

---

### 3. LLM Invocation Failed

**Log Pattern:**
```json
{"level": "ERROR", "message": "OpenAI API error", "provider": "openai", "status_code": 429, "error": "Rate limit exceeded"}
```

**Diagnosis:**
```bash
# Check recent LLM errors
grep "LLM" /var/log/mcp-server.log | grep ERROR | tail -20

# Check OpenAI status
curl https://status.openai.com/api/v2/status.json
```

**Resolution:**
- 429 (Rate Limit): Wait and retry, consider upgrading API tier
- 401 (Unauthorized): Check `OPENAI_API_KEY` environment variable
- 500 (Server Error): Check provider status page, wait for recovery
- Timeout: Increase timeout in config, check network

---

### 4. MongoDB Connection Failed

**Log Pattern:**
```json
{"level": "ERROR", "message": "MongoDB connection failed", "error": "ServerSelectionTimeoutError"}
```

**Diagnosis:**
```bash
# Test MongoDB connection
mongosh $MONGODB_URI --eval 'db.adminCommand("ping")'

# Check MongoDB Atlas status (if using Atlas)
# Visit: https://status.mongodb.com/
```

**Resolution:**
- Check `MONGODB_URI` environment variable
- Verify network connectivity to MongoDB
- Check MongoDB Atlas IP whitelist
- Verify credentials haven't expired

---

### 5. Access Denied (Tier/Domain)

**Log Pattern:**
```json
{"level": "INFO", "message": "Tool access denied - tier", "tool_slug": "precedent_finder", "required_tier": "pro", "business_tier": "free", "error_code": "UPGRADE_REQUIRED"}
```

**Diagnosis:**
```bash
# Check tool tier requirement
mongosh ominsights --eval 'db.tools.findOne({slug: "precedent_finder"}, {tier: 1, vertical: 1})'

# Check business tier
mongosh ominsights --eval 'db.users.findOne({business_id: "kumar_law_001"}, {tier: 1})'
```

**Resolution:**
- Expected behavior: User needs to upgrade subscription
- If incorrect: Update user's tier in database or tool's tier requirement

---

## Log Queries

### Find All Executions for a Business

```bash
# CloudWatch Logs Insights
fields @timestamp, tool_slug, success, latency_ms, tokens_used
| filter business_id = "kumar_law_001"
| sort @timestamp desc
| limit 100
```

### Find Failed Executions

```bash
# CloudWatch Logs Insights
fields @timestamp, tool_slug, business_id, error, error_code
| filter level = "ERROR" or level = "WARNING"
| filter message like /execution failed/
| sort @timestamp desc
| limit 50
```

### Find Slow Executions

```bash
# CloudWatch Logs Insights
fields @timestamp, tool_slug, business_id, latency_ms, alert_type
| filter alert_type like /slow/
| sort latency_ms desc
| limit 50
```

### Correlate Logs by Execution ID

```bash
# CloudWatch Logs Insights
fields @timestamp, level, message, component
| filter execution_id = "exec_a1b2c3d4e5f6"
| sort @timestamp asc
```

---

## MongoDB Queries

### Tool Execution Analytics

```javascript
// Average latency by tool (last 24 hours)
db.tool_executions.aggregate([
  {$match: {executed_at: {$gte: new Date(Date.now() - 24*60*60*1000)}}},
  {$group: {
    _id: "$tool_slug",
    avg_latency: {$avg: "$latency_ms"},
    total_executions: {$sum: 1},
    success_count: {$sum: {$cond: ["$success", 1, 0]}},
    total_tokens: {$sum: "$tokens_used"}
  }},
  {$project: {
    tool: "$_id",
    avg_latency: {$round: ["$avg_latency", 0]},
    total_executions: 1,
    success_rate: {$round: [{$divide: ["$success_count", "$total_executions"]}, 2]},
    total_tokens: 1
  }},
  {$sort: {total_executions: -1}}
])
```

### Error Rate by Tool

```javascript
// Error rate by tool (last 7 days)
db.tool_executions.aggregate([
  {$match: {executed_at: {$gte: new Date(Date.now() - 7*24*60*60*1000)}}},
  {$group: {
    _id: "$tool_slug",
    total: {$sum: 1},
    failures: {$sum: {$cond: ["$success", 0, 1]}}
  }},
  {$project: {
    tool: "$_id",
    total: 1,
    failures: 1,
    error_rate: {$round: [{$multiply: [{$divide: ["$failures", "$total"]}, 100]}, 1]}
  }},
  {$match: {error_rate: {$gt: 0}}},
  {$sort: {error_rate: -1}}
])
```

### Top Errors

```javascript
// Most common errors (last 24 hours)
db.tool_executions.aggregate([
  {$match: {
    executed_at: {$gte: new Date(Date.now() - 24*60*60*1000)},
    success: false
  }},
  {$group: {
    _id: "$error_message",
    count: {$sum: 1},
    tools: {$addToSet: "$tool_slug"}
  }},
  {$sort: {count: -1}},
  {$limit: 10}
])
```

---

## Performance Thresholds

| Metric | Warning | Critical | Action |
|--------|---------|----------|--------|
| Tool Execution | >3s | >10s | Check LLM/DB |
| LLM Invocation | >5s | >15s | Check provider |
| MongoDB Query | >500ms | >2s | Add indexes |
| Error Rate | >5% | >10% | Investigate |

---

## Escalation Path

1. **L1 (On-Call):** Check logs, restart service if needed
2. **L2 (Platform Team):** Database issues, configuration changes
3. **L3 (Engineering):** Code bugs, architecture issues

---

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `MONGODB_URI` | Yes | MongoDB connection string |
| `MONGODB_DATABASE` | No | Database name (default: ominsights) |
| `OPENAI_API_KEY` | Yes* | OpenAI API key (*if using OpenAI) |
| `AWS_REGION` | Yes* | AWS region (*if using Bedrock) |
| `MCP_PORT` | No | Server port (default: 8001) |
| `LOG_LEVEL` | No | Logging level (default: INFO) |

---

## Useful Commands

```bash
# Restart service
sudo systemctl restart mcp-server

# View live logs
journalctl -u mcp-server -f

# Check service status
sudo systemctl status mcp-server

# View recent errors
journalctl -u mcp-server --since "1 hour ago" | grep ERROR
```

---

*Maintained by OmInsights Platform Team*
