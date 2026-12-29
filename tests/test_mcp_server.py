#!/usr/bin/env python3
"""TDD tests for Make Blueprint Auditor MCP Server & Packaging (Seam 5)."""

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
BIN_DIR = REPO_ROOT / "bin"
FIXTURES = REPO_ROOT / "tests" / "fixtures"
sys.path.insert(0, str(BIN_DIR))

EXPECTED_TOOLS = {
    "audit_blueprint_file",
    "audit_blueprint_json",
    "estimate_blueprint_ops",
    "generate_blueprint_mermaid",
}
HINTS = ("readOnlyHint", "destructiveHint", "idempotentHint", "openWorldHint")


class TestMcpServerAndPackaging(unittest.TestCase):
    def test_initialize_and_tools_list_have_four_explicit_boolean_hints(self):
        import mcp_server

        init = mcp_server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        self.assertEqual(init["result"]["serverInfo"]["name"], "make-blueprint-auditor")

        listed = mcp_server.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
        tools = listed["result"]["tools"]
        self.assertEqual({t["name"] for t in tools}, EXPECTED_TOOLS)

        for t in tools:
            ann = t.get("annotations")
            self.assertIsInstance(ann, dict, t["name"])
            for h in HINTS:
                self.assertIn(h, ann, f"{t['name']} missing {h}")
                self.assertIsInstance(ann[h], bool, f"{t['name']}.{h}")
            self.assertTrue(ann["readOnlyHint"], t["name"])
            self.assertFalse(ann["destructiveHint"], t["name"])
            self.assertTrue(ann["idempotentHint"], t["name"])
            self.assertFalse(ann["openWorldHint"], t["name"])

    def test_all_four_tools_execute_cleanly(self):
        import mcp_server

        risky_path = str(FIXTURES / "risky_scenario.blueprint.json")
        risky_text = Path(risky_path).read_text(encoding="utf-8")

        r1 = mcp_server.handle_tool_call("audit_blueprint_file", {"path": risky_path, "runs_per_month": 500})
        self.assertFalse(r1["isError"])
        self.assertEqual(r1["structuredContent"]["ok"], True)

        r2 = mcp_server.handle_tool_call("audit_blueprint_json", {"blueprint_json": risky_text, "runs_per_month": 500})
        self.assertFalse(r2["isError"])
        self.assertGreater(r2["structuredContent"]["finding_count"], 0)

        r3 = mcp_server.handle_tool_call("estimate_blueprint_ops", {"blueprint_json": risky_text, "runs_per_month": 2000})
        self.assertFalse(r3["isError"])
        self.assertGreater(r3["structuredContent"]["monthly_ops_typical"], 0)

        r4 = mcp_server.handle_tool_call("generate_blueprint_mermaid", {"blueprint_json": risky_text})
        self.assertFalse(r4["isError"])
        self.assertIn("flowchart LR", r4["structuredContent"]["mermaid"])

    def test_registry_manifests_exist_and_are_valid(self):
        for fname in ("glama.json", "server.json"):
            p = REPO_ROOT / fname
            self.assertTrue(p.is_file(), f"Missing {fname}")
            data = json.loads(p.read_text(encoding="utf-8"))
            self.assertIsInstance(data, dict)
        self.assertTrue((REPO_ROOT / "Dockerfile").is_file())
        self.assertTrue((REPO_ROOT / "smithery.yaml").is_file())
        self.assertTrue((REPO_ROOT / "skills" / "make-blueprint-auditor" / "SKILL.md").is_file())


if __name__ == "__main__":
    unittest.main()
