import contextlib
import importlib.util
import io
import json
import os
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "run-daily-validation.py"

spec = importlib.util.spec_from_file_location("run_daily_validation", SCRIPT_PATH)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)


def summary(
    product="acme",
    exit_code=0,
    error_count=0,
    warning_count=0,
    errors=None,
    warnings=None,
):
    return {
        "product": product,
        "exit_code": exit_code,
        "rule_count": 12,
        "error_count": error_count,
        "warning_count": warning_count,
        "suppressed_warning_count": 0,
        "errors": errors or [],
        "warnings": warnings or [],
    }


class DailyValidationPayloadTests(unittest.TestCase):
    def test_payload_has_fallback_and_distinct_product_sections(self):
        payload = runner.build_payload(
            [
                summary(
                    product="acme",
                    exit_code=1,
                    error_count=2,
                    errors=[
                        {
                            "rule_id": 11,
                            "rule_name": "Result terminal form",
                            "count": 2,
                            "items": ["Auth Failed must end with Rejected"],
                        }
                    ],
                ),
                summary(product="blank"),
            ]
        )

        self.assertIn("text", payload)
        self.assertIn("blocks", payload)
        self.assertLessEqual(len(payload["blocks"]), runner.MAX_BLOCKS)
        encoded = json.dumps(payload)
        self.assertIn("Acme", encoded)
        self.assertIn("Blank", encoded)
        self.assertIn("Needs Attention", encoded)
        self.assertIn("Clean", encoded)
        self.assertIn("Rule 11: Result terminal form", encoded)
        self.assertNotIn("stdout", encoded)

    def test_exit_two_summary_renders_as_config_issue(self):
        config_summary = summary(
            exit_code=2,
            error_count=1,
            errors=[
                {
                    "rule_id": "config",
                    "rule_name": "Configuration",
                    "count": 1,
                    "items": ["File not found: docs/acme/event-catalog.md"],
                }
            ],
        )
        payload = runner.build_payload([config_summary])
        encoded = json.dumps(payload)

        self.assertIn("Config Issue", encoded)
        self.assertIn("Configuration", encoded)
        self.assertIn("File not found", encoded)

    def test_findings_are_capped_and_examples_are_truncated(self):
        groups = []
        for rule_id in range(1, 5):
            groups.append(
                {
                    "rule_id": rule_id,
                    "rule_name": f"Rule {rule_id}",
                    "count": 10 - rule_id,
                    "items": [
                        "x" * (runner.MAX_EXAMPLE_CHARS + 20),
                        "second example",
                        "third example",
                    ],
                }
            )
        text = runner.findings_text(
            summary(exit_code=1, error_count=30, errors=groups)
        )

        self.assertIn("Top errors", text)
        shown = range(1, runner.MAX_RULE_GROUPS + 1)
        hidden = range(runner.MAX_RULE_GROUPS + 1, 5)
        for rule_id in shown:
            self.assertIn(f"Rule {rule_id}: Rule {rule_id}", text)
        for rule_id in hidden:
            self.assertNotIn(f"Rule {rule_id}: Rule {rule_id}", text)
        self.assertIn("...", text)
        self.assertEqual(text.count("third example"), 0)

    def test_warnings_render_when_errors_also_exist(self):
        text = runner.findings_text(
            summary(
                exit_code=1,
                error_count=1,
                warning_count=1,
                errors=[
                    {
                        "rule_id": 1,
                        "rule_name": "Error rule",
                        "count": 1,
                        "items": ["error example"],
                    }
                ],
                warnings=[
                    {
                        "rule_id": 2,
                        "rule_name": "Warning rule",
                        "count": 1,
                        "items": ["warning example"],
                    }
                ],
            )
        )

        self.assertIn("Top errors", text)
        self.assertIn("error example", text)
        self.assertIn("Top warnings", text)
        self.assertIn("warning example", text)

    def test_parse_summary_rejects_malformed_json_and_missing_keys(self):
        with self.assertRaisesRegex(RuntimeError, "not valid JSON"):
            runner.parse_summary("acme", "Validating product: acme")

        missing = json.dumps({"product": "acme"})
        with self.assertRaisesRegex(RuntimeError, "missing required keys"):
            runner.parse_summary("acme", missing)

    def test_run_validator_fallback_synthesizes_product_summary(self):
        original = runner.run_validator

        def fail(_product):
            raise RuntimeError("bad json")

        runner.run_validator = fail
        try:
            with redirect_stderr(io.StringIO()):
                summary = runner.run_validator_with_fallback("acme")
        finally:
            runner.run_validator = original

        self.assertEqual(summary["product"], "acme")
        self.assertEqual(summary["exit_code"], 2)
        self.assertEqual(summary["errors"][0]["rule_id"], "automation")
        self.assertIn("bad json", summary["errors"][0]["items"][0])


class DailyValidationMainTests(unittest.TestCase):
    def run_main(self, argv, summaries, webhook=None):
        stdout = io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.dict(os.environ, {}))
            os.environ.pop("SLACK_WEBHOOK_URL", None)
            if webhook:
                os.environ["SLACK_WEBHOOK_URL"] = webhook
            stack.enter_context(
                mock.patch.object(runner, "discover_products", return_value=[s["product"] for s in summaries])
            )
            stack.enter_context(mock.patch.object(runner, "run_validator_with_fallback", side_effect=summaries))
            stack.enter_context(mock.patch.object(runner, "write_github_step_summary"))
            post = stack.enter_context(mock.patch.object(runner, "post_to_slack"))
            stack.enter_context(contextlib.redirect_stdout(stdout))
            code = runner.main(argv)
        return code, stdout.getvalue(), post

    def failing(self):
        return summary(
            exit_code=1,
            error_count=1,
            errors=[{"rule_id": 1, "rule_name": "Object coverage", "count": 1, "items": ["broken"]}],
        )

    def test_no_products_is_a_clean_exit_without_slack(self):
        code, out, post = self.run_main([], [], webhook="https://hooks.example.test/x")
        self.assertEqual(code, 0)
        self.assertIn("No products found", out)
        post.assert_not_called()

    def test_without_webhook_findings_are_printed_instead_of_posted(self):
        code, out, post = self.run_main([], [self.failing()])
        self.assertEqual(code, 0)
        self.assertIn("## Analytics Docs Check", out)
        self.assertIn("Rule 1: Object coverage", out)
        post.assert_not_called()

    def test_with_webhook_digest_is_posted(self):
        code, _out, post = self.run_main([], [summary()], webhook="https://hooks.example.test/x")
        self.assertEqual(code, 0)
        post.assert_called_once()
        self.assertEqual(post.call_args.args[0], "https://hooks.example.test/x")

    def test_dry_run_prints_payload_and_never_posts(self):
        code, out, post = self.run_main(["--dry-run"], [summary()], webhook="https://hooks.example.test/x")
        self.assertEqual(code, 0)
        self.assertIn("blocks", json.loads(out))
        post.assert_not_called()

    def test_fail_on_errors_sets_exit_code(self):
        code, _out, _post = self.run_main(["--fail-on-errors"], [summary(), self.failing()])
        self.assertEqual(code, 1)
        code, _out, _post = self.run_main(["--fail-on-errors"], [summary()])
        self.assertEqual(code, 0)
        code, _out, _post = self.run_main(["--fail-on-errors"], [summary(exit_code=2, error_count=1)])
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
