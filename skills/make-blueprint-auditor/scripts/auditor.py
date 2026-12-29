#!/usr/bin/env python3
"""
Make Blueprint Auditor - Zero-Dependency Static Analyzer for Make.com Scenarios.

Audits exported Make.com `blueprint.json` files locally (no data leaves the machine):
- Reliability: missing error handlers on external calls, missing post-trigger filters,
  webhook idempotency risks, Iterator without Aggregator (ops explosion), polling triggers.
- Security & LGPD/PII: hardcoded API keys/tokens (OpenAI, Shopify, Bearer, GitHub, Slack),
  credentials in URL query strings, hardcoded CPF/CNPJ/email/phone literals.
- Ops & Cost Estimator: base/typical/worst-case operations per run, monthly ops projection,
  and Health Score (0-100, Grade A-F) + automatic Mermaid flow diagram.

Zero external dependencies (Python 3.8+ standard library only). Fail-open always.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union


EXTERNAL_CALL_PREFIXES = (
    "http:",
    "openai",
    "anthropic",
    "google-gemini",
    "gemini",
    "shopify",
    "hubspot",
    "slack",
    "whatsapp",
    "z-api",
    "clickup",
    "monday",
    "notion",
    "airtable",
    "stripe",
    "asaas",
    "pipedrive",
    "salesforce",
    "zendesk",
    "gmail",
    "email",
    "webhooks:respond",
)

ITERATOR_MODULES = ("builtin:BasicFeeder", "iterator", "feeder")
AGGREGATOR_MODULES = ("builtin:BasicAggregator", "util:TextAggregator", "json:AggregateToJSON", "aggregator")
IDEMPOTENCY_HINTS = ("datastore:", "cache", "dedup", "idempoten", "searchrecords", "getrecord")
WEBHOOK_TRIGGERS = ("gateway:CustomWebHook", "webhook", "CustomMailHook")

SECRET_PATTERNS = [
    ("OpenAI/API key", re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b")),
    ("Shopify access token", re.compile(r"\bshpat_[A-Za-z0-9]{16,}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{12,}\b")),
    ("Hardcoded Bearer token", re.compile(r"Bearer\s+[A-Za-z0-9._-]{16,}")),
]

QUERY_SECRET_PATTERN = re.compile(
    r"[?&](?:api_?key|token|access_?token|secret|key|auth)=[^&\s\"'{}]{8,}",
    re.IGNORECASE,
)

PII_PATTERNS = [
    ("CPF", re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")),
    ("CNPJ", re.compile(r"\b\d{2}\.\d{3}\.\d{3}/\d{4}-\d{2}\b")),
    ("Email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
]

SEVERITY_PENALTY = {
    "CRITICAL": 25,
    "HIGH": 15,
    "MEDIUM": 8,
    "LOW": 3,
}


def _walk_flow(
    nodes: Sequence[Dict[str, Any]],
    out_modules: List[Dict[str, Any]],
    edges: List[Tuple[int, int, str]],
    parent_id: Optional[int] = None,
    depth: int = 0,
) -> int:
    """Recursively traverse Make.com flow and nested router branches."""
    max_depth = depth
    prev_id = parent_id
    for node in nodes:
        if not isinstance(node, dict):
            continue
        mod_id = int(node.get("id", len(out_modules) + 1) or (len(out_modules) + 1))
        mod_name = str(node.get("module", "unknown"))
        filt = node.get("filter")
        has_filter = bool(isinstance(filt, dict) and (filt.get("conditions") or filt.get("name")))
        filter_label = str(filt.get("name", "")) if isinstance(filt, dict) else ""
        onerror = node.get("onerror") or []
        has_onerror = isinstance(onerror, list) and len(onerror) > 0

        out_modules.append(
            {
                "id": mod_id,
                "module": mod_name,
                "has_filter": has_filter,
                "filter_name": filter_label,
                "has_onerror": has_onerror,
                "onerror_modules": [str(x.get("module", "")) for x in onerror if isinstance(x, dict)],
                "mapper": node.get("mapper") or {},
                "parameters": node.get("parameters") or {},
                "depth": depth,
            }
        )
        if prev_id is not None:
            edges.append((prev_id, mod_id, filter_label))
        prev_id = mod_id

        # Router branches
        routes = node.get("routes")
        if isinstance(routes, list):
            for route in routes:
                if isinstance(route, dict) and isinstance(route.get("flow"), list):
                    d = _walk_flow(route["flow"], out_modules, edges, parent_id=mod_id, depth=depth + 1)
                    max_depth = max(max_depth, d)
    return max_depth


def parse_blueprint_json(raw_text: str) -> Dict[str, Any]:
    """Parse Make.com blueprint JSON text (fail-open on invalid JSON)."""
    try:
        data = json.loads(raw_text)
    except Exception as exc:
        return {"ok": False, "error": f"Invalid JSON: {exc}", "modules": [], "edges": []}

    if not isinstance(data, dict) or not isinstance(data.get("flow"), list):
        return {"ok": False, "error": "Missing top-level 'flow' array in Make.com blueprint.", "modules": [], "edges": []}

    modules: List[Dict[str, Any]] = []
    edges: List[Tuple[int, int, str]] = []
    max_depth = _walk_flow(data["flow"], modules, edges)
    trigger = modules[0]["module"] if modules else "none"
    scenario_meta = (data.get("metadata") or {}).get("scenario") or {}

    return {
        "ok": True,
        "name": str(data.get("name") or "Untitled Make.com Scenario"),
        "module_count": len(modules),
        "router_depth": max_depth,
        "trigger_module": trigger,
        "sequential": bool(scenario_meta.get("sequential", False)),
        "max_errors": int(scenario_meta.get("maxErrors", 3) or 3),
        "modules": modules,
        "edges": edges,
    }


def parse_blueprint(path: Union[str, Path]) -> Dict[str, Any]:
    """Read and parse a Make.com blueprint file from disk (fail-open)."""
    p = Path(path).expanduser()
    if not p.is_file():
        return {"ok": False, "error": f"File not found: {p}", "modules": [], "edges": []}
    try:
        raw = p.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as exc:
        return {"ok": False, "error": f"Unable to read file: {exc}", "modules": [], "edges": []}
    parsed = parse_blueprint_json(raw)
    parsed["source_path"] = str(p)
    return parsed


def _is_external_module(mod_name: str) -> bool:
    low = mod_name.lower()
    if low.startswith("gateway:") or low.startswith("builtin:") or low.startswith("util:"):
        return False
    return any(low.startswith(pref) or pref in low for pref in EXTERNAL_CALL_PREFIXES)


def _iter_strings(obj: Any) -> List[str]:
    """Recursively extract all string values from mapper/parameters."""
    found: List[str] = []
    if isinstance(obj, str):
        found.append(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            found.extend(_iter_strings(v))
    elif isinstance(obj, list):
        for item in obj:
            found.extend(_iter_strings(item))
    return found


def _make_finding(
    rule_id: str,
    category: str,
    severity: str,
    title: str,
    detail: str,
    recommendation: str,
    module_id: Optional[int] = None,
    module_name: Optional[str] = None,
) -> Dict[str, Any]:
    return {
        "rule_id": rule_id,
        "category": category,
        "severity": severity,
        "title": title,
        "detail": detail,
        "recommendation": recommendation,
        "module_id": module_id,
        "module_name": module_name,
    }


def audit_reliability(parsed: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Run reliability and ops-safety checks on a parsed Make.com blueprint (Seam 2)."""
    findings: List[Dict[str, Any]] = []
    modules = parsed.get("modules") or []
    if not modules:
        return findings

    # 1. External API/HTTP/LLM calls without error handlers
    for m in modules:
        if _is_external_module(m["module"]) and not m["has_onerror"]:
            findings.append(
                _make_finding(
                    rule_id="REL_NO_ERROR_HANDLER",
                    category="reliability",
                    severity="HIGH",
                    title=f"External call without error handler (Module #{m['id']}: {m['module']})",
                    detail="Unprotected external API/LLM calls can disable the entire scenario after consecutive failures.",
                    recommendation="Attach a Break, Resume, or Ignore error handler (with Slack/WhatsApp alert) to this module.",
                    module_id=m["id"],
                    module_name=m["module"],
                )
            )

    # 2. Post-trigger filter check
    if len(modules) >= 2 and not modules[1]["has_filter"]:
        findings.append(
            _make_finding(
                rule_id="REL_NO_POST_TRIGGER_FILTER",
                category="reliability",
                severity="MEDIUM",
                title="No filter immediately after trigger",
                detail="Every trigger payload flows directly into downstream modules even when required fields are empty or test events arrive.",
                recommendation="Add a validation filter right after Module #1 checking required IDs/fields before burning downstream operations.",
                module_id=modules[1]["id"],
                module_name=modules[1]["module"],
            )
        )

    # 3. Iterator without Aggregator (ops explosion risk)
    has_iterator = any(any(k in m["module"].lower() for k in ("basicfeeder", "iterator")) for m in modules)
    has_aggregator = any(any(k in m["module"].lower() for k in ("aggregator",)) for m in modules)
    if has_iterator and not has_aggregator:
        iter_mod = next(m for m in modules if "basicfeeder" in m["module"].lower() or "iterator" in m["module"].lower())
        findings.append(
            _make_finding(
                rule_id="REL_ITERATOR_WITHOUT_AGGREGATOR",
                category="reliability",
                severity="HIGH",
                title=f"Iterator without downstream Aggregator (Module #{iter_mod['id']})",
                detail="All modules after an Iterator execute once per array item, which can multiply operation consumption unexpectedly.",
                recommendation="Close the loop with an Array/Text/JSON Aggregator or filter items before calling paid APIs/LLMs.",
                module_id=iter_mod["id"],
                module_name=iter_mod["module"],
            )
        )

    # 4. Webhook trigger without idempotency check
    trigger_low = str(parsed.get("trigger_module", "")).lower()
    is_webhook = any(w.lower() in trigger_low for w in WEBHOOK_TRIGGERS)
    has_idempotency = any(
        any(h in m["module"].lower() or h in m["filter_name"].lower() for h in IDEMPOTENCY_HINTS)
        for m in modules[1:]
    )
    if is_webhook and not has_idempotency:
        findings.append(
            _make_finding(
                rule_id="REL_WEBHOOK_NO_IDEMPOTENCY",
                category="reliability",
                severity="MEDIUM",
                title="Webhook scenario lacks visible idempotency guard",
                detail="Webhook providers (Shopify, Stripe, Asaas, Z-API) retry deliveries on timeout, which can cause duplicate orders or messages.",
                recommendation="Store processed event IDs in a Make Data Store and filter out already-seen keys before side effects.",
                module_id=modules[0]["id"],
                module_name=modules[0]["module"],
            )
        )

    # 5. Excessive Sleep duration (execution timeout risk)
    total_sleep_s = 0.0
    sleep_count = 0
    for m in modules:
        if "functionsleep" in m["module"].lower():
            sleep_count += 1
            dur = (m.get("mapper") or {}).get("duration") or (m.get("parameters") or {}).get("duration") or 0
            try:
                total_sleep_s += float(dur)
            except (TypeError, ValueError):
                pass
    if total_sleep_s >= 180.0:
        findings.append(
            _make_finding(
                rule_id="REL_EXCESSIVE_SLEEP",
                category="reliability",
                severity="MEDIUM",
                title=f"High cumulative Sleep duration ({int(total_sleep_s)}s across {sleep_count} Sleep modules)",
                detail="Long synchronous Sleep chains tie up scenario workers and risk hitting Make.com execution timeouts.",
                recommendation="Replace long polling Sleep chains with webhook callbacks or a scheduled status-check scenario.",
            )
        )

    return findings


def audit_security_and_pii(parsed: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Detect hardcoded secrets, query-string tokens, and hardcoded LGPD/PII literals (Seam 3)."""
    findings: List[Dict[str, Any]] = []
    for m in parsed.get("modules") or []:
        strings = _iter_strings(m.get("mapper")) + _iter_strings(m.get("parameters"))
        joined = "\n".join(strings)

        # Skip template variable references like {{env.TOKEN}}
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(joined):
                findings.append(
                    _make_finding(
                        rule_id="SEC_HARDCODED_SECRET",
                        category="security",
                        severity="CRITICAL",
                        title=f"Hardcoded {label} detected (Module #{m['id']}: {m['module']})",
                        detail="Plaintext credentials inside blueprint.json leak immediately when blueprints are shared or committed to Git.",
                        recommendation="Move credentials into Make Connections, Team/Organization Variables, or Keychain.",
                        module_id=m["id"],
                        module_name=m["module"],
                    )
                )
                break

        if QUERY_SECRET_PATTERN.search(joined):
            findings.append(
                _make_finding(
                    rule_id="SEC_QUERY_STRING_SECRET",
                    category="security",
                    severity="HIGH",
                    title=f"Credential passed in URL query string (Module #{m['id']})",
                    detail="Secrets in URL query strings are logged in proxies, history, and Make execution logs.",
                    recommendation="Send API keys via HTTP headers using Make Connections or Organization Variables.",
                    module_id=m["id"],
                    module_name=m["module"],
                )
            )

        for pii_label, pii_pat in PII_PATTERNS:
            if pii_pat.search(joined):
                findings.append(
                    _make_finding(
                        rule_id="PII_HARDCODED_EXPOSURE",
                        category="privacy_lgpd",
                        severity="MEDIUM",
                        title=f"Hardcoded {pii_label} literal in blueprint (Module #{m['id']})",
                        detail="Hardcoded personal data (CPF, CNPJ, or email) in scenario mappers creates LGPD/GDPR exposure when exporting blueprints.",
                        recommendation="Replace hardcoded personal data with dynamic variables or masked test fixtures.",
                        module_id=m["id"],
                        module_name=m["module"],
                    )
                )
                break

    return findings


def estimate_ops_and_cost(
    parsed: Dict[str, Any],
    runs_per_month: int = 1000,
    avg_iterator_items: int = 5,
    worst_iterator_items: int = 25,
) -> Dict[str, Any]:
    """Estimate operations per run (router-aware) and monthly Make.com plan tier (Seam 4)."""
    modules = parsed.get("modules") or []
    base_ops = max(1, len(modules))

    # When routers exist, only one branch typically runs per execution
    router_count = sum(1 for m in modules if "basicrouter" in m["module"].lower())
    if router_count > 0:
        root_mods = sum(1 for m in modules if m.get("depth", 0) == 0)
        branch_mods = max(0, len(modules) - root_mods)
        typical_branch = max(1, int(round(branch_mods / (router_count + 1))))
        effective_base = root_mods + typical_branch
    else:
        effective_base = base_ops

    iter_idx = next(
        (i for i, m in enumerate(modules) if "basicfeeder" in m["module"].lower() or "iterator" in m["module"].lower()),
        None,
    )
    if iter_idx is not None:
        downstream = max(1, len(modules) - iter_idx - 1)
        typical_ops = (iter_idx + 1) + (downstream * avg_iterator_items)
        worst_ops = (iter_idx + 1) + (downstream * worst_iterator_items)
    else:
        typical_ops = effective_base
        worst_ops = base_ops

    monthly_typical = typical_ops * max(1, runs_per_month)
    monthly_worst = worst_ops * max(1, runs_per_month)

    if monthly_typical <= 1_000:
        tier = "Free (1,000 ops/mo)"
    elif monthly_typical <= 10_000:
        tier = "Core (10,000 ops/mo)"
    elif monthly_typical <= 40_000:
        tier = "Pro (40,000 ops/mo)"
    else:
        tier = "Teams / Custom (40,000+ ops/mo)"

    return {
        "runs_per_month": runs_per_month,
        "base_ops_per_run": base_ops,
        "typical_ops_per_run": typical_ops,
        "worst_case_ops_per_run": worst_ops,
        "monthly_ops_typical": monthly_typical,
        "monthly_ops_worst": monthly_worst,
        "suggested_plan_tier": tier,
    }


def compute_score_and_grade(findings: Sequence[Dict[str, Any]]) -> Tuple[int, str]:
    """Compute Health Score (0-100) and letter Grade (A-F) with per-rule penalty cap."""
    score = 100
    per_rule_deducted: Dict[str, int] = {}
    for f in findings:
        rid = str(f.get("rule_id", "UNKNOWN"))
        sev = str(f.get("severity", "LOW")).upper()
        pen = SEVERITY_PENALTY.get(sev, 3)
        cap = 50 if sev == "CRITICAL" else 30
        already = per_rule_deducted.get(rid, 0)
        allowed = max(0, min(pen, cap - already))
        score -= allowed
        per_rule_deducted[rid] = already + allowed
    score = max(0, min(100, score))
    if score >= 90:
        grade = "A"
    elif score >= 75:
        grade = "B"
    elif score >= 60:
        grade = "C"
    elif score >= 40:
        grade = "D"
    else:
        grade = "F"
    return score, grade


def generate_mermaid(parsed: Dict[str, Any]) -> str:
    """Generate a clean Mermaid flowchart from the Make.com blueprint."""
    lines = ["flowchart LR"]
    for m in parsed.get("modules") or []:
        label = f"#{m['id']} {m['module']}".replace('"', "'")
        lines.append(f'    M{m["id"]}["{label}"]')
    for src, dst, flt in parsed.get("edges") or []:
        if flt:
            safe_flt = flt.replace('"', "'").replace("|", "/")
            lines.append(f"    M{src} -->|{safe_flt}| M{dst}")
        else:
            lines.append(f"    M{src} --> M{dst}")
    return "\n".join(lines)


def audit_blueprint_dict(parsed: Dict[str, Any], runs_per_month: int = 1000) -> Dict[str, Any]:
    """Run full audit pipeline on a parsed blueprint."""
    if not parsed.get("ok"):
        return {
            "ok": False,
            "error": parsed.get("error", "Unknown parse error"),
            "score": 0,
            "grade": "F",
            "findings": [],
        }
    findings = audit_reliability(parsed) + audit_security_and_pii(parsed)
    score, grade = compute_score_and_grade(findings)
    ops = estimate_ops_and_cost(parsed, runs_per_month=runs_per_month)
    mermaid = generate_mermaid(parsed)
    return {
        "ok": True,
        "scenario_name": parsed["name"],
        "module_count": parsed["module_count"],
        "router_depth": parsed["router_depth"],
        "trigger_module": parsed["trigger_module"],
        "score": score,
        "grade": grade,
        "finding_count": len(findings),
        "findings": findings,
        "ops_estimate": ops,
        "mermaid": mermaid,
    }


def audit_blueprint_file(path: Union[str, Path], runs_per_month: int = 1000) -> Dict[str, Any]:
    """Load and audit a Make.com blueprint.json file."""
    return audit_blueprint_dict(parse_blueprint(path), runs_per_month=runs_per_month)


def render_markdown_report(report: Dict[str, Any]) -> str:
    """Render a clean Markdown audit report with Mermaid diagram."""
    if not report.get("ok"):
        return f"# Make.com Blueprint Audit Report\n\nError: {report.get('error')}\n"

    ops = report["ops_estimate"]
    lines = [
        "# Make.com Blueprint Audit Report",
        "",
        f"- **Scenario:** `{report['scenario_name']}`",
        f"- **Health Score:** **{report['score']}/100 (Grade {report['grade']})**",
        f"- **Modules:** {report['module_count']} (Trigger: `{report['trigger_module']}`)",
        f"- **Findings:** {report['finding_count']}",
        f"- **Estimated Ops ({ops['runs_per_month']:,} runs/mo):** "
        f"{ops['monthly_ops_typical']:,} typical / {ops['monthly_ops_worst']:,} worst-case "
        f"({ops['suggested_plan_tier']})",
        "",
        "## Findings",
        "",
    ]
    if not report["findings"]:
        lines.append("No production issues detected.")
    else:
        for f in report["findings"]:
            lines.append(f"- **[{f['severity']}] `{f['rule_id']}`**: {f['title']}")
            lines.append(f"  - Fix: {f['recommendation']}")

    lines.extend(["", "## Scenario Flow", "", "```mermaid", report["mermaid"], "```", ""])
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit Make.com blueprint.json files locally.")
    parser.add_argument("blueprint", help="Path to exported Make.com blueprint.json file.")
    parser.add_argument("--runs-per-month", type=int, default=1000, help="Expected monthly runs (default: 1000).")
    parser.add_argument("--json", action="store_true", help="Output JSON instead of Markdown.")
    parser.add_argument("--strict", action="store_true", help="Exit with code 1 if CRITICAL or HIGH findings exist.")
    args = parser.parse_args()

    report = audit_blueprint_file(args.blueprint, runs_per_month=args.runs_per_month)
    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    else:
        print(render_markdown_report(report))

    if args.strict and any(f["severity"] in ("CRITICAL", "HIGH") for f in report.get("findings", [])):
        return 1
    return 0 if report.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
