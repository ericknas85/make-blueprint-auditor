# Make Blueprint Auditor

[![License: MIT](https://img.shields.io/badge/License-MIT-22d3ee.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-34d399.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencies-Zero-34d399.svg)](#quick-start)
[![Tests](https://img.shields.io/badge/Tests-9%20passing-34d399.svg)](tests/)
[![CI Matrix](https://img.shields.io/badge/CI-Ubuntu_%7C_Windows_%7C_macOS-34d399.svg)](.github/workflows/validate.yml)
[![Glama MCP Score](https://glama.ai/mcp/servers/ericknas85/make-blueprint-auditor/badges/score.svg)](https://glama.ai/mcp/servers/ericknas85/make-blueprint-auditor)

**[Ler em Portugues (PT-BR)](README.pt-BR.md)**

Local-first **static auditor, ops cost estimator, security & LGPD/PII leak detector, Mermaid flowchart generator, and MCP Server** for **Make.com (Integromat)** exported `blueprint.json` scenarios. Built in Python 3.8+ with **zero external dependencies**.

## Why This Exists

Production Make.com scenarios silently burn thousands of operations or break overnight due to missing error handlers, unfiltered triggers, unaggregated Iterators, duplicate webhook retries, or hardcoded API tokens.

`make-blueprint-auditor` inspects exported `blueprint.json` files **100% locally** before they hit production:

- **Reliability & Anti-Loop:** flags external API/LLM calls (`HTTP`, `Shopify`, `OpenAI`, `Gemini`, `WhatsApp`, `HubSpot`, etc.) without `onerror` handlers, missing post-trigger filters, webhooks without Data Store idempotency checks, and `Iterator` modules without a downstream `Aggregator`.
- **Security & LGPD/PII:** flags hardcoded secrets (`sk-...`, `shpat_...`, `ghp_...`, `xoxb-...`, `Bearer ...`), tokens in URL query strings, and hardcoded PII literals (CPF, CNPJ, email).
- **Ops & Cost Projection:** estimates base, typical, and worst-case operations per run, monthly ops consumption, suggested Make.com plan tier, and a **Health Score (0-100 / Grade A-F)**.
- **Automatic Mermaid Diagram:** converts your Make.com scenario (including filters and router branches) into a copy-paste Mermaid flowchart.

## Quick Start (CLI)

```bash
git clone https://github.com/ericknas85/make-blueprint-auditor.git
cd make-blueprint-auditor

# Audit a Make.com blueprint (Markdown + Mermaid output)
python skills/make-blueprint-auditor/scripts/auditor.py tests/fixtures/risky_scenario.blueprint.json --runs-per-month 1000

# Structured JSON output
python skills/make-blueprint-auditor/scripts/auditor.py path/to/your.blueprint.json --json

# Strict CI mode (exit code 1 on CRITICAL or HIGH findings)
python skills/make-blueprint-auditor/scripts/auditor.py path/to/your.blueprint.json --strict
```

## MCP Server (Claude, Antigravity, Cursor, Codex)

All 4 MCP tools are strictly read-only, non-destructive, idempotent, and local-only (`openWorldHint: false`):
- `audit_blueprint_file`
- `audit_blueprint_json`
- `estimate_blueprint_ops`
- `generate_blueprint_mermaid`

```json
{
  "mcpServers": {
    "make_blueprint_auditor": {
      "command": "python",
      "args": ["bin/mcp_server.py"]
    }
  }
}
```

## Install as an Agent Skill

```bash
npx skills add ericknas85/make-blueprint-auditor
```

## Test Suite

```bash
python -m unittest discover -s tests -v
```

## License

MIT License. See [LICENSE](LICENSE).
