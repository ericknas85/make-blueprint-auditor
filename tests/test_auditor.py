#!/usr/bin/env python3
"""TDD tests for Make Blueprint Auditor Core Engine (Seams 1, 2, 3, and 4)."""

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "skills" / "make-blueprint-auditor" / "scripts"
FIXTURES = REPO_ROOT / "tests" / "fixtures"
sys.path.insert(0, str(SCRIPTS_DIR))


class TestMakeBlueprintAuditor(unittest.TestCase):
    # Seam 1: parse_blueprint
    def test_parse_blueprint_counts_modules_routes_and_fails_open(self):
        import auditor

        parsed = auditor.parse_blueprint(FIXTURES / "risky_scenario.blueprint.json")
        self.assertEqual(parsed["name"], "Shopify Order Sync (Risky Demo)")
        self.assertEqual(parsed["module_count"], 4)
        self.assertEqual(parsed["trigger_module"], "gateway:CustomWebHook")

        bad = auditor.parse_blueprint_json("{not valid json")
        self.assertFalse(bad["ok"])
        self.assertIn("error", bad)

    # Seam 2: audit_reliability
    def test_audit_reliability_flags_missing_error_handlers_filters_and_iterator(self):
        import auditor

        risky = auditor.audit_blueprint_file(FIXTURES / "risky_scenario.blueprint.json")
        rule_ids = {f["rule_id"] for f in risky["findings"]}

        self.assertIn("REL_NO_ERROR_HANDLER", rule_ids)
        self.assertIn("REL_NO_POST_TRIGGER_FILTER", rule_ids)
        self.assertIn("REL_ITERATOR_WITHOUT_AGGREGATOR", rule_ids)
        self.assertIn("REL_WEBHOOK_NO_IDEMPOTENCY", rule_ids)

        healthy = auditor.audit_blueprint_file(FIXTURES / "healthy_scenario.blueprint.json")
        healthy_rules = {f["rule_id"] for f in healthy["findings"]}
        self.assertNotIn("REL_NO_ERROR_HANDLER", healthy_rules)
        self.assertNotIn("REL_NO_POST_TRIGGER_FILTER", healthy_rules)
        self.assertNotIn("REL_WEBHOOK_NO_IDEMPOTENCY", healthy_rules)

    # Seam 3: audit_security_and_pii
    def test_audit_security_and_pii_detects_hardcoded_secrets_and_brazilian_pii(self):
        import auditor

        risky = auditor.audit_blueprint_file(FIXTURES / "risky_scenario.blueprint.json")
        rule_ids = {f["rule_id"] for f in risky["findings"]}

        self.assertIn("SEC_HARDCODED_SECRET", rule_ids)
        self.assertIn("SEC_QUERY_STRING_SECRET", rule_ids)
        self.assertIn("PII_HARDCODED_EXPOSURE", rule_ids)

        healthy = auditor.audit_blueprint_file(FIXTURES / "healthy_scenario.blueprint.json")
        healthy_rules = {f["rule_id"] for f in healthy["findings"]}
        self.assertNotIn("SEC_HARDCODED_SECRET", healthy_rules)
        self.assertNotIn("PII_HARDCODED_EXPOSURE", healthy_rules)

    # Seam 4: estimate_ops_and_cost + Health Score + Mermaid + Markdown
    def test_ops_estimator_score_grade_and_exports(self):
        import auditor

        risky = auditor.audit_blueprint_file(FIXTURES / "risky_scenario.blueprint.json", runs_per_month=1000)
        healthy = auditor.audit_blueprint_file(FIXTURES / "healthy_scenario.blueprint.json", runs_per_month=1000)

        self.assertGreater(healthy["score"], risky["score"])
        self.assertIn(healthy["grade"], ("A", "B"))
        self.assertIn(risky["grade"], ("C", "D", "F"))
        self.assertGreater(risky["ops_estimate"]["worst_case_ops_per_run"], risky["ops_estimate"]["base_ops_per_run"])
        self.assertGreater(risky["ops_estimate"]["monthly_ops_typical"], 0)

        md = auditor.render_markdown_report(risky)
        self.assertIn("# Make.com Blueprint Audit Report", md)
        self.assertIn("```mermaid", md)
        self.assertIn("Health Score", md)

    def test_score_caps_repeated_rule_penalties_and_router_ops_estimate(self):
        import auditor

        # 10 unprotected HTTP calls + 1 router with 2 branches of 4 modules each
        router_bp = {
            "name": "Router Scenario",
            "flow": [
                {"id": 1, "module": "gateway:CustomWebHook", "mapper": {}},
                {
                    "id": 2,
                    "module": "builtin:BasicRouter",
                    "routes": [
                        {"flow": [{"id": i, "module": "http:MakeRequest", "mapper": {}} for i in range(10, 15)]},
                        {"flow": [{"id": i, "module": "http:MakeRequest", "mapper": {}} for i in range(20, 25)]},
                    ],
                },
            ],
        }
        report = auditor.audit_blueprint_dict(auditor.parse_blueprint_json(json.dumps(router_bp)), runs_per_month=100)
        # Penalty for repeated REL_NO_ERROR_HANDLER is capped, so score stays > 0
        self.assertGreater(report["score"], 0)
        # Typical ops per run should reflect 1 branch (~7 ops), not all 12 modules combined
        self.assertLess(report["ops_estimate"]["typical_ops_per_run"], report["module_count"])

    def test_excessive_sleep_flags_timeout_risk(self):
        import auditor

        sleep_bp = {
            "name": "Polling Sleep Scenario",
            "flow": [
                {"id": 1, "module": "gateway:CustomWebHook", "mapper": {}},
                {"id": 2, "module": "util:FunctionSleep", "mapper": {"duration": 120}},
                {"id": 3, "module": "util:FunctionSleep", "mapper": {"duration": 120}},
            ],
        }
        report = auditor.audit_blueprint_dict(auditor.parse_blueprint_json(json.dumps(sleep_bp)))
        rule_ids = {f["rule_id"] for f in report["findings"]}
        self.assertIn("REL_EXCESSIVE_SLEEP", rule_ids)


if __name__ == "__main__":
    unittest.main()
