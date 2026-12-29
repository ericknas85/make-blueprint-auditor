# Make Blueprint Auditor

[![License: MIT](https://img.shields.io/badge/License-MIT-22d3ee.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-34d399.svg)](https://www.python.org/)
[![Zero Dependencies](https://img.shields.io/badge/Dependencias-Zero-34d399.svg)](#inicio-rapido)
[![Tests](https://img.shields.io/badge/Testes-9%20passando-34d399.svg)](tests/)
[![CI Matrix](https://img.shields.io/badge/CI-Ubuntu_%7C_Windows_%7C_macOS-34d399.svg)](.github/workflows/validate.yml)
[![Glama MCP Score](https://glama.ai/mcp/servers/ericknas85/make-blueprint-auditor/badges/score.svg)](https://glama.ai/mcp/servers/ericknas85/make-blueprint-auditor)

**[Read in English](README.md)**

**Auditor estatico local, estimador de custo de operacoes, detector de vazamentos de segredos/LGPD, gerador de diagramas Mermaid e Servidor MCP** para cenarios `blueprint.json` exportados do **Make.com (Integromat)**. Construido em Python 3.8+ com **zero dependencias externas**.

## Por Que Este Projeto Existe

Cenarios em producao no Make.com frequentemente queimam milhares de operacoes ou param de madrugada por falta de *error handlers*, triggers sem filtro, *Iterators* sem *Aggregator*, webhooks duplicados sem idempotencia ou tokens hardcoded no JSON.

O `make-blueprint-auditor` inspeciona arquivos `blueprint.json` **100% localmente** antes de ir para producao:

- **Confiabilidade e Anti-Loop:** sinaliza chamadas externas (`HTTP`, `Shopify`, `OpenAI`, `Gemini`, `WhatsApp`, `HubSpot`, etc.) sem *error handler* (`onerror`), ausencia de filtro pos-trigger, webhooks sem checagem de idempotencia em Data Store e `Iterator` sem `Aggregator`.
- **Seguranca e LGPD/PII:** detecta chaves hardcoded (`sk-...`, `shpat_...`, `ghp_...`, `xoxb-...`, `Bearer ...`), tokens em query string de URL e dados pessoais hardcoded (CPF, CNPJ, e-mail).
- **Projecao de Operacoes e Custo:** calcula operacoes por execucao (base, tipico e pior caso), consumo mensal, plano recomendado no Make.com e **Health Score (0-100 / Nota A-F)**.
- **Diagrama Mermaid Automatico:** transforma o cenario do Make.com (com filtros e routers) em um fluxograma Mermaid pronto para documentacao.

## Inicio Rapido (CLI)

```bash
git clone https://github.com/ericknas85/make-blueprint-auditor.git
cd make-blueprint-auditor

# Auditar um blueprint do Make.com (saida Markdown + Mermaid)
python skills/make-blueprint-auditor/scripts/auditor.py tests/fixtures/risky_scenario.blueprint.json --runs-per-month 1000

# Saida em JSON estruturado
python skills/make-blueprint-auditor/scripts/auditor.py caminho/do/seu.blueprint.json --json

# Modo estrito para CI (exit 1 se houver CRITICAL ou HIGH)
python skills/make-blueprint-auditor/scripts/auditor.py caminho/do/seu.blueprint.json --strict
```

## Servidor MCP (Claude, Antigravity, Cursor, Codex)

Todas as 4 tools MCP sao somente leitura, nao destrutivas, idempotentes e 100% locais (`openWorldHint: false`):
- `audit_blueprint_file`
- `audit_blueprint_json`
- `estimate_blueprint_ops`
- `generate_blueprint_mermaid`

## Instalar como Agent Skill

```bash
npx skills add ericknas85/make-blueprint-auditor
```

## Suite de Testes

```bash
python -m unittest discover -s tests -v
```

## Licenca

Licenca MIT. Veja [LICENSE](LICENSE).
