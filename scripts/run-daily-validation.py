#!/usr/bin/env python3
"""Run the docs validator for every product, report the result, and optionally post it to Slack."""

import argparse
import importlib.util
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from shlex import join as shell_join

SCRIPT_DIR = Path(__file__).resolve().parent
VALIDATOR_PATH = SCRIPT_DIR / "validate-analytics-docs.py"
MAX_BLOCKS = 50
MAX_RULE_GROUPS = 2
MAX_EXAMPLES_PER_GROUP = 2
MAX_EXAMPLE_CHARS = 240
REQUIRED_SUMMARY_KEYS = {
    "product",
    "exit_code",
    "rule_count",
    "error_count",
    "warning_count",
    "suppressed_warning_count",
    "errors",
    "warnings",
}


@dataclass
class ValidationResult:
    product: str
    command: list[str]
    returncode: int
    summary: dict
    stderr: str


def load_validator_module():
    spec = importlib.util.spec_from_file_location(
        "analytics_docs_validator",
        VALIDATOR_PATH,
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load validator from {VALIDATOR_PATH}")

    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def discover_products():
    module = load_validator_module()
    return module._discovered_products()


def run_validator(product):
    command = [
        sys.executable,
        str(VALIDATOR_PATH),
        "--product",
        product,
        "--json-summary",
    ]
    completed = subprocess.run(
        command,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.stderr:
        emit_validator_log(product, command, completed.returncode, completed.stderr)
    summary = parse_summary(product, completed.stdout)
    if summary["exit_code"] != completed.returncode:
        raise RuntimeError(
            f"{product} validator summary exit_code {summary['exit_code']} "
            f"did not match subprocess return code {completed.returncode}"
        )
    return ValidationResult(
        product=product,
        command=command,
        returncode=completed.returncode,
        summary=summary,
        stderr=completed.stderr,
    )


def automation_error_summary(product, message):
    return {
        "product": product,
        "exit_code": 2,
        "rule_count": 0,
        "error_count": 1,
        "warning_count": 0,
        "suppressed_warning_count": 0,
        "errors": [
            {
                "rule_id": "automation",
                "rule_name": "Validator automation",
                "count": 1,
                "items": [message],
            }
        ],
        "warnings": [],
    }


def run_validator_with_fallback(product):
    try:
        return run_validator(product).summary
    except Exception as exc:
        print(f"::error::{product} validator failed before producing a usable summary: {exc}", file=sys.stderr)
        return automation_error_summary(product, str(exc))


def github_run_url():
    server_url = os.environ.get("GITHUB_SERVER_URL")
    repository = os.environ.get("GITHUB_REPOSITORY")
    run_id = os.environ.get("GITHUB_RUN_ID")
    if not all((server_url, repository, run_id)):
        return None
    return f"{server_url}/{repository}/actions/runs/{run_id}"


def emit_validator_log(product, command, returncode, stderr):
    print(f"::group::{product} validator output", file=sys.stderr)
    print(f"Command: {shell_join(command)}", file=sys.stderr)
    print(f"Exit code: {returncode}", file=sys.stderr)
    print(stderr.rstrip(), file=sys.stderr)
    print("::endgroup::", file=sys.stderr)


def parse_summary(product, stdout):
    try:
        summary = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{product} validator stdout was not valid JSON: {exc}") from exc

    missing = sorted(REQUIRED_SUMMARY_KEYS - set(summary))
    if missing:
        raise RuntimeError(
            f"{product} validator summary missing required keys: {', '.join(missing)}"
        )
    return summary


def slack_escape(value):
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def truncate(value, limit=MAX_EXAMPLE_CHARS):
    text = " ".join(str(value).split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "..."


def display_product(product):
    return str(product).replace("-", " ").title()


def product_status(summary):
    if summary["exit_code"] == 2:
        return "Config Issue"
    if summary["error_count"] > 0:
        return "Needs Attention"
    if summary["warning_count"] > 0:
        return "Warnings Only"
    return "Clean"


def is_skipped_clean(summary):
    return summary.get("exit_code") == 0 and summary["error_count"] == 0 and summary["warning_count"] == 0 and summary.get("rule_count", 1) == 0


def overall_status(summaries):
    if any(summary["exit_code"] == 2 for summary in summaries):
        return "Config Issue"
    if any(summary["error_count"] > 0 for summary in summaries):
        return "Needs Attention"
    if any(summary["warning_count"] > 0 for summary in summaries):
        return "Warnings Only"
    return "Clean"


def section(text, fields=None):
    block = {
        "type": "section",
        "text": {"type": "mrkdwn", "text": text},
    }
    if fields:
        block["fields"] = [{"type": "mrkdwn", "text": field} for field in fields]
    return block


def render_group_section(title, groups):
    if not groups:
        return []

    lines = [f"*{title}:*"]
    sorted_groups = sorted(
        groups,
        key=lambda group: (-group["count"], str(group["rule_id"])),
    )
    for group in sorted_groups[:MAX_RULE_GROUPS]:
        label = f"Rule {group['rule_id']}: {group['rule_name']}"
        lines.append(f"- *{slack_escape(label)}* ({group['count']})")
        for item in group["items"][:MAX_EXAMPLES_PER_GROUP]:
            lines.append(f"  - {slack_escape(truncate(item))}")
    return lines


def findings_text(summary):
    if not summary["errors"] and not summary["warnings"]:
        return f"All {summary['rule_count']} validation rules passed."

    lines = []
    lines.extend(render_group_section("Top errors", summary["errors"]))
    if summary["errors"] and summary["warnings"]:
        lines.append("")
    lines.extend(render_group_section("Top warnings", summary["warnings"]))
    return "\n".join(lines)


def fallback_text(summaries):
    parts = [
        f"{summary['product']}: {product_status(summary)} "
        f"({summary['error_count']} errors, {summary['warning_count']} warnings)"
        for summary in summaries
    ]
    return f"Analytics Docs Check - {overall_status(summaries)} - " + "; ".join(parts)


def summary_table(summaries):
    header = f"{'Product':<12}{'Status':<20}{'Errors':>6}  {'Warnings':>8}"
    separator = "\u2500" * len(header)
    rows = []
    for s in summaries:
        rows.append(
            f"{display_product(s['product']):<12}{product_status(s):<20}{s['error_count']:>6}  {s['warning_count']:>8}"
        )
    return "```\n" + header + "\n" + separator + "\n" + "\n".join(rows) + "\n```"


def full_findings_markdown(summary):
    if not summary["errors"] and not summary["warnings"]:
        return f"All {summary['rule_count']} validation rules passed."

    lines = []
    for label, groups in (("Errors", summary["errors"]), ("Warnings", summary["warnings"])):
        if not groups:
            continue
        if lines:
            lines.append("")
        lines.append(f"### {label}")
        for group in groups:
            count = group.get("count", len(group.get("items", [])))
            lines.append(f"- Rule {group['rule_id']}: {group['rule_name']} ({count})")
            for item in group.get("items", []):
                lines.append(f"  - {item}")
    return "\n".join(lines)


def github_step_summary(summaries):
    lines = [
        "## Analytics Docs Check",
        "",
        f"**Overall:** {overall_status(summaries)}",
        "",
        summary_table(summaries),
    ]
    for summary in summaries:
        lines.extend(
            [
                "",
                f"## {display_product(summary['product'])}",
                "",
                f"**Status:** {product_status(summary)}",
                "",
                full_findings_markdown(summary),
            ]
        )
    return "\n".join(lines) + "\n"


def write_github_step_summary(summaries):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path:
        return
    try:
        with open(path, "a", encoding="utf-8") as summary_file:
            summary_file.write(github_step_summary(summaries))
    except OSError as exc:
        print(f"warning: GitHub step summary write failed (non-fatal): {exc}", file=sys.stderr)


def build_blocks(summaries):
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    blocks = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": "Analytics Docs Check",
                "emoji": False,
            },
        }
    ]

    run_url = github_run_url()
    context = f"*Run time:* {timestamp}"
    if run_url:
        context += f"  |  <{run_url}|View GitHub run>"
    blocks.append(
        {
            "type": "context",
            "elements": [{"type": "mrkdwn", "text": context}],
        }
    )

    blocks.append(section(f"*Overall:*  {overall_status(summaries)}"))
    blocks.append(section(summary_table(summaries)))
    blocks.append({"type": "divider"})

    for summary in summaries:
        if not summary["errors"] and not summary["warnings"]:
            continue
        if len(blocks) > MAX_BLOCKS - 4:
            blocks.append(section("_Additional products omitted. See the GitHub run for full details._"))
            break
        blocks.append(section(f"*{display_product(summary['product'])}*\n\n{findings_text(summary)}"))

    blocks.append({"type": "divider"})
    blocks.append({
        "type": "context",
        "elements": [{"type": "mrkdwn", "text": "_This is a summary. Full findings are in the GitHub run summary._"}],
    })
    return blocks[:MAX_BLOCKS]


def build_payload(summaries):
    return {
        "text": fallback_text(summaries),
        "blocks": build_blocks(summaries),
    }


def post_to_slack(webhook_url, payload):
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        webhook_url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            response.read()
            if response.status < 200 or response.status >= 300:
                raise RuntimeError(f"Slack webhook returned HTTP {response.status}")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Slack webhook returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Slack webhook request failed: {exc.reason}") from exc


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description=(
            "Run analytics validation for every product. Posts a digest to Slack "
            "when SLACK_WEBHOOK_URL is set; otherwise prints the findings."
        ),
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the Slack JSON payload and skip posting.",
    )
    parser.add_argument(
        "--fail-on-errors",
        action="store_true",
        help="Exit 1 when any product has validation errors or a config issue.",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)

    webhook_url = os.environ.get("SLACK_WEBHOOK_URL")
    products = discover_products()
    if not products:
        print("No products found under docs/. Nothing to validate yet.")
        return 0

    summaries = [run_validator_with_fallback(product) for product in products]
    write_github_step_summary(summaries)
    payload = build_payload(summaries)

    if args.dry_run:
        print(json.dumps(payload, indent=2))
    elif webhook_url:
        post_to_slack(webhook_url, payload)
    else:
        print(github_step_summary(summaries))

    if args.fail_on_errors and any(summary["exit_code"] != 0 for summary in summaries):
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
