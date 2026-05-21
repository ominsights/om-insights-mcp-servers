# OmInsights MCP Server

Tool execution engine for the OmInsights platform. Runs locally on port `8001`.

## Quick Start

```bash
make run
```

For full local startup, prefer the workspace-root launcher:

```bash
../start_all.sh
```

Local secrets are loaded from the workspace-root `.env.local` by `start_all.sh`. This repo's `.env.example` is reference-only for standalone or CI setup.

Runtime installs use `requirements.txt`. Keep `pyproject.toml` dependency
metadata aligned for editable/package consumers; do not reintroduce a second
lockfile unless the repo moves to a `uv sync` workflow.

Before a container release, run `make setup-codeartifact` and `make release-check`.
The image build uses the configured pip index as a Docker BuildKit secret.

## Documentation

- Architecture: [docs/MCP_SERVER_ARCHITECTURE.md](docs/MCP_SERVER_ARCHITECTURE.md)
- Developer Guide: [docs/DEVELOPER_GUIDE.md](docs/DEVELOPER_GUIDE.md)
- Production Runbook: [docs/PRODUCTION_RUNBOOK.md](docs/PRODUCTION_RUNBOOK.md)
- Engineering Standards: [../.kiro/steering/context-engine.md](../.kiro/steering/context-engine.md)
- Operating Checklist: [../.ai-playbooks/ce-mcp-playbook.md](../.ai-playbooks/ce-mcp-playbook.md)
