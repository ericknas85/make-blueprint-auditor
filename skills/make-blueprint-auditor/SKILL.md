---
name: make-blueprint-auditor
description: "Local-first static auditor for Make.com (Integromat) exported blueprint.json scenarios. Detects missing error handlers, missing post-trigger filters, webhook idempotency gaps, Iterator ops explosions, hardcoded secrets, and LGPD/PII exposure, estimates monthly ops cost, and generates Mermaid flowcharts. Use before deploying or refactoring Make.com scenarios."
---

# Make Blueprint Auditor

Audit Make.com exported `blueprint.json` files locally with **zero external Python dependencies**. No scenario data or credentials ever leave the machine.

## Quick Commands

```bash
# Audit a Make.com blueprint and print Markdown + Mermaid report
python scripts/auditor.py path/to/scenario.blueprint.json --runs-per-month 1000

# Output structured JSON
python scripts/auditor.py path/to/scenario.blueprint.json --json

# CI strict mode (exit 1 on CRITICAL or HIGH findings)
python scripts/auditor.py path/to/scenario.blueprint.json --strict
```

## MCP Tools (Read-Only, Local-Only)

- `audit_blueprint_file`: audits a local `blueprint.json` file and returns Markdown + structured findings + Health Score (A-F).
- `audit_blueprint_json`: audits raw Make.com blueprint JSON text.
- `estimate_blueprint_ops`: estimates base, typical, and worst-case ops per run and monthly Make.com plan tier.
- `generate_blueprint_mermaid`: builds a Mermaid flowchart directly from the blueprint flow, filters, and routers.

## Definition of Done

- Blueprint parsed without mutating any local files or calling external APIs.
- All CRITICAL/HIGH reliability, security, and LGPD/PII findings reported with actionable fixes.
- Ops projection and Mermaid diagram included in the audit summary.
