# Contributing to om-insights-mcp-servers

MCP Server is the OmInsights tool execution engine. It owns tool definitions, tool execution logs, native/template tool execution, document search, and runtime access to the MCP tool catalog.

## Prerequisites

Baseline OmInsights tools: Python 3.11, Node.js 20+ for current UI/CDK tooling, AWS CLI, and Docker. Install only the tools needed by this repo.

- Python 3.11
- AWS CLI authenticated to account `119623945317`
- Docker, for deployment image checks only
- MongoDB access for local tool catalog and document-search work

## Configure Pip

```bash
make setup-codeartifact
```

Equivalent raw command:

```bash
aws codeartifact login --tool pip --domain ominsights --domain-owner 119623945317 --repository ominsights-python --region ap-south-1
```

## Install

```bash
make install
```

## Configure Environment

```bash
cp .env.example .env
```

Fill local values only. Never commit real secrets.

## Run Locally

```bash
make run
```

Runs the MCP HTTP endpoint at `http://localhost:8001/mcp`.

## Test

```bash
make test
```

## Verify

```bash
make verify
```

## Seed Local Tools

```bash
make seed-tools
```

## Shared Layer

Normal installs use `ominsights-shared==0.6.2` from CodeArtifact. Do not clone another service repo to run MCP.

When editing shared locally:

```bash
make install-local-shared
```

Shared repo: https://github.com/ominsights/ominsights-shared

Platform onboarding: https://github.com/ominsights/ominsights-docs/blob/main/ONBOARDING.md
