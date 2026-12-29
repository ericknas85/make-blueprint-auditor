#!/usr/bin/env python3
"""
Make Blueprint Auditor - Zero-Dependency MCP Server (JSON-RPC 2.0 over stdio).

All 4 tools are strictly read-only, non-destructive, idempotent, and local-only
(openWorldHint=False). No blueprint data ever leaves the user's machine.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "make-blueprint-auditor" / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import auditor  # noqa: E402

SERVER_INFO = {"name": "make-blueprint-auditor", "version": "1.0.0"}

_READONLY_LOCAL_HINTS = {
    "readOnlyHint": True,
    "destructiveHint": False,
    "idempotentHint": True,
    "openWorldHint": False,
}

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "audit_blueprint_file",
        "description": "Audit a local Make.com exported blueprint.json file for reliability, security/LGPD leaks, ops cost, and Health Score (A-F).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Local path to the exported Make.com blueprint.json file."},
                "runs_per_month": {"type": "integer", "default": 1000, "description": "Expected monthly scenario executions."},
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        "annotations": dict(_READONLY_LOCAL_HINTS),
    },
    {
        "name": "audit_blueprint_json",
        "description": "Audit raw Make.com blueprint JSON text for missing error handlers, iterator loops, hardcoded secrets, PII/LGPD exposure, and ops cost.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "blueprint_json": {"type": "string", "description": "Raw JSON content of an exported Make.com blueprint."},
                "runs_per_month": {"type": "integer", "default": 1000, "description": "Expected monthly scenario executions."},
            },
            "required": ["blueprint_json"],
            "additionalProperties": False,
        },
        "annotations": dict(_READONLY_LOCAL_HINTS),
    },
    {
        "name": "estimate_blueprint_ops",
        "description": "Estimate base, typical, and worst-case Make.com operations per run, monthly ops consumption, and recommended plan tier.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "blueprint_json": {"type": "string", "description": "Raw JSON content of an exported Make.com blueprint."},
                "runs_per_month": {"type": "integer", "default": 1000, "description": "Expected monthly scenario executions."},
            },
            "required": ["blueprint_json"],
            "additionalProperties": False,
        },
        "annotations": dict(_READONLY_LOCAL_HINTS),
    },
    {
        "name": "generate_blueprint_mermaid",
        "description": "Generate a Mermaid flowchart diagram directly from a Make.com blueprint JSON including filters and router branches.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "blueprint_json": {"type": "string", "description": "Raw JSON content of an exported Make.com blueprint."},
            },
            "required": ["blueprint_json"],
            "additionalProperties": False,
        },
        "annotations": dict(_READONLY_LOCAL_HINTS),
    },
]


def handle_tool_call(name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    args = arguments or {}
    try:
        if name == "audit_blueprint_file":
            report = auditor.audit_blueprint_file(
                str(args.get("path", "")),
                runs_per_month=int(args.get("runs_per_month", 1000) or 1000),
            )
            return {
                "content": [{"type": "text", "text": auditor.render_markdown_report(report)}],
                "structuredContent": report,
                "isError": not report.get("ok", False),
            }
        if name == "audit_blueprint_json":
            parsed = auditor.parse_blueprint_json(str(args.get("blueprint_json", "")))
            report = auditor.audit_blueprint_dict(
                parsed,
                runs_per_month=int(args.get("runs_per_month", 1000) or 1000),
            )
            return {
                "content": [{"type": "text", "text": auditor.render_markdown_report(report)}],
                "structuredContent": report,
                "isError": not report.get("ok", False),
            }
        if name == "estimate_blueprint_ops":
            parsed = auditor.parse_blueprint_json(str(args.get("blueprint_json", "")))
            if not parsed.get("ok"):
                return {"content": [{"type": "text", "text": parsed.get("error", "Parse error")}], "isError": True}
            est = auditor.estimate_ops_and_cost(
                parsed,
                runs_per_month=int(args.get("runs_per_month", 1000) or 1000),
            )
            return {
                "content": [{"type": "text", "text": json.dumps(est, indent=2)}],
                "structuredContent": est,
                "isError": False,
            }
        if name == "generate_blueprint_mermaid":
            parsed = auditor.parse_blueprint_json(str(args.get("blueprint_json", "")))
            if not parsed.get("ok"):
                return {"content": [{"type": "text", "text": parsed.get("error", "Parse error")}], "isError": True}
            mermaid = auditor.generate_mermaid(parsed)
            return {
                "content": [{"type": "text", "text": mermaid}],
                "structuredContent": {"mermaid": mermaid, "scenario_name": parsed["name"]},
                "isError": False,
            }
        return {"content": [{"type": "text", "text": f"Unknown tool: {name}"}], "isError": True}
    except Exception as exc:
        return {"content": [{"type": "text", "text": f"Error in {name}: {exc}"}], "isError": True}


def handle_request(req: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    req_id = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}
    if method == "tools/call":
        return {"jsonrpc": "2.0", "id": req_id, "result": handle_tool_call(str(params.get("name", "")), params.get("arguments"))}
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> int:
    for line in sys.stdin:
        text = line.strip()
        if not text:
            continue
        try:
            req = json.loads(text)
            resp = handle_request(req)
            if resp is not None:
                sys.stdout.write(json.dumps(resp) + "\n")
                sys.stdout.flush()
        except Exception as exc:
            err = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": str(exc)}}
            sys.stdout.write(json.dumps(err) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
