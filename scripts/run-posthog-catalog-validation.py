#!/usr/bin/env python3
"""Validate product catalogs against recent PostHog runtime data."""

import argparse
import email.utils
import http.client
import importlib.util
import json
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from pathlib import Path
from difflib import get_close_matches

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
VALIDATOR_PATH = SCRIPT_DIR / "validate-analytics-docs.py"
DEFAULT_CONFIG_PATH = REPO_ROOT / "config" / "posthog-projects.json"
DEFAULT_ENV_PATH = REPO_ROOT / ".env"

EXPECTED_STATUSES = {"Live", "Live (legacy)"}
DEV_STATUSES = {"Dev", "Dev only"}
TYPE_HINT_QUALIFIERS = {"array", "boolean", "bool", "enum", "number", "numeric", "string", "uuid"}
SYSTEM_EVENT_PREFIXES = ("$", "survey ")
MAX_BLOCKS = 50
MAX_FINDING_GROUPS = 2
MAX_FINDINGS_PER_GROUP = 2
MAX_TEXT_CHARS = 280
# Slack section text limit is 3000 characters; keep headroom for the truncation marker.
MAX_SECTION_CHARS = 2900

# PostHog request resilience. Transient failures are retried with backoff; the
# whole run shares a soft time budget so partial results still get reported
# before the workflow's job timeout.
RETRYABLE_HTTP_STATUSES = {429, 500, 502, 503, 504}
MAX_ATTEMPTS = 4
BASE_BACKOFF_SECONDS = 2
MAX_BACKOFF_SECONDS = 60
MAX_RETRY_AFTER_SECONDS = 60
ERROR_PREVIEW_BYTES = 2048
TIME_BUDGET_SECONDS = 1200
# Cumulative per-product sample-query failures (after retries) before sampling stops.
MAX_SAMPLE_FAILURES = 5


@dataclass
class PropertySpec:
    name: str
    qualifier: str = ""
    optional: bool = False
    optional_reason: str = ""


@dataclass
class RuntimeEvent:
    name: str
    area: str
    event_type: str
    source: str
    properties: list[PropertySpec]
    inline_enums: dict
    group: str
    status: str
    section: str


@dataclass
class ProductConfig:
    product: str
    host: str
    project_id: str
    api_key_env: str


@dataclass
class Finding:
    severity: str
    rule_id: str
    rule_name: str
    message: str


@dataclass
class ProductRuntimeSummary:
    product: str
    exit_code: int = 0
    expected_event_count: int = 0
    sampled_event_count: int = 0
    skipped: bool = False
    skip_reason: str = ""
    posthog_unavailable: bool = False
    fresh_event_count: int = 0
    sample_failed_count: int = 0
    sample_unattempted_count: int = 0
    sampling_stop_reason: str = ""
    sampling_incomplete: bool = False
    errors: list[Finding] = field(default_factory=list)
    warnings: list[Finding] = field(default_factory=list)

    @property
    def error_count(self):
        return len(self.errors)

    @property
    def warning_count(self):
        return len(self.warnings)


class AutomationError(RuntimeError):
    pass


class TransientPostHogError(AutomationError):
    """A PostHog failure that may clear on its own (capacity, timeouts, resets).

    Raised only after retries are exhausted, when a server-requested cooldown
    cannot be honoured, or when the run's time budget is spent. ``stop_sampling``
    tells the caller not to send further queries for this product.
    ``request_sent`` is False when the budget ran out before any request was made.
    """

    def __init__(self, message, stop_sampling=False, reason="retries exhausted", request_sent=True):
        super().__init__(message)
        self.stop_sampling = stop_sampling
        self.reason = reason
        self.request_sent = request_sent


def load_validator_module():
    spec = importlib.util.spec_from_file_location("analytics_docs_validator", VALIDATOR_PATH)
    if spec is None or spec.loader is None:
        raise AutomationError(f"Unable to load validator from {VALIDATOR_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def load_env_file(path=DEFAULT_ENV_PATH):
    """Load KEY=VALUE lines from a local .env file without overriding the environment."""
    path = Path(path)
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ('"', "'"):
            value = value[1:-1]
        if key and value:
            os.environ.setdefault(key, value)


def load_posthog_config(path=DEFAULT_CONFIG_PATH):
    if not Path(path).exists():
        return {}
    try:
        data = json.loads(Path(path).read_text())
    except json.JSONDecodeError as exc:
        raise AutomationError(f"PostHog config is not valid JSON: {exc}") from exc
    products = {}
    for row in data.get("products", []):
        product = str(row.get("product", "")).strip()
        if not product:
            raise AutomationError("PostHog config has a product row without product")
        products[product] = ProductConfig(
            product=product,
            host=str(row.get("host", "")).strip().rstrip("/"),
            project_id=str(row.get("project_id", "")).strip(),
            api_key_env=str(row.get("api_key_env", "")).strip(),
        )
    return products


def parse_iso_datetime(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def is_fresh(last_seen_at, now, window_days):
    parsed = parse_iso_datetime(last_seen_at)
    if parsed is None:
        return False
    return parsed >= now - timedelta(days=window_days)


def _qualifier_policy(qualifier):
    q = qualifier.strip().lower()
    if not q:
        return False, ""
    if "optional" in q:
        return True, "optional"
    if q in TYPE_HINT_QUALIFIERS:
        return False, ""
    if " only" in q or q.endswith("only"):
        return True, "scope"
    return False, ""


def parse_properties_cell(validator, cell):
    names, inline_enums = validator.extract_props(cell)
    specs = []
    for name in names:
        qualifier = ""
        pattern = r"`" + re.escape(name) + r"`\s*(?:\(([^)]*)\))?"
        match = re.search(pattern, cell)
        if match:
            qualifier = (match.group(1) or "").strip()
        optional, reason = _qualifier_policy(qualifier)
        specs.append(
            PropertySpec(
                name=name,
                qualifier=qualifier,
                optional=optional,
                optional_reason=reason,
            )
        )
    return specs, inline_enums


def _catalog_event_section(validator, text):
    if hasattr(validator, "_catalog_event_section"):
        return validator._catalog_event_section(text)
    match = re.search(r"^##\s+Event Catalog\s*$", text, flags=re.MULTILINE)
    if not match:
        return ""
    next_h2 = re.search(r"^##\s+", text[match.end() :], flags=re.MULTILINE)
    if next_h2:
        return text[match.start() : match.end() + next_h2.start()]
    return text[match.start() :]


def parse_runtime_catalog(validator, catalog_path):
    text = validator.strip_frontmatter(catalog_path.read_text())
    event_tables = validator.parse_tables(_catalog_event_section(validator, text))
    events = {}
    for heading, _header, rows in event_tables:
        for row in rows:
            if len(row) < 9:
                continue
            name = row[0].strip()
            if not name or name.startswith("["):
                continue
            properties, inline_enums = parse_properties_cell(validator, row[5])
            events[name] = RuntimeEvent(
                name=name,
                area=row[1].strip(),
                event_type=row[2].strip(),
                source=row[4].strip(),
                properties=properties,
                inline_enums=inline_enums,
                group=row[6].strip().strip("`"),
                status=row[8].strip(),
                section=heading,
            )
    return events


def parse_removed_events(validator, catalog_path):
    text = validator.strip_frontmatter(catalog_path.read_text())
    tables = validator.parse_tables(text)
    removed = set()
    _header, rows = validator._find_table(tables, "Removed Events")
    if rows:
        for row in rows:
            if not row:
                continue
            name = row[0].strip().strip("`")
            if not name or name.startswith("[") or name.startswith("_("):
                continue
            removed.add(name)
    return removed


def expected_catalog_events(events):
    return {name: event for name, event in events.items() if event.status in EXPECTED_STATUSES}


def slack_escape(value):
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def truncate(value, limit=MAX_TEXT_CHARS):
    text = " ".join(str(value).split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "..."


_PARTIAL_ENTITY_RE = re.compile(r"&[a-z]{0,3}$")


def escape_and_truncate(value, limit=MAX_TEXT_CHARS):
    """Escape for Slack mrkdwn first, then truncate, so escaping can't grow the text past the limit."""
    text = slack_escape(" ".join(str(value).split()))
    if len(text) <= limit:
        return text
    cut = _PARTIAL_ENTITY_RE.sub("", text[: limit - 3]).rstrip()
    return cut + "..."


def cap_section_text(text, limit=MAX_SECTION_CHARS):
    """Hard cap for an already-escaped Slack section body."""
    if len(text) <= limit:
        return text
    marker = "\n_… truncated; full findings are in the GitHub run summary._"
    cut = _PARTIAL_ENTITY_RE.sub("", text[: limit - len(marker)]).rstrip()
    return cut + marker


def display_product(product):
    return str(product).replace("-", " ").title()


def sampling_coverage_text(summary):
    """One-line sampling coverage, shown only when some fresh events were not sampled."""
    if not (summary.sample_failed_count or summary.sample_unattempted_count):
        return ""
    text = (
        f"{summary.sampled_event_count}/{summary.fresh_event_count} fresh events sampled; "
        f"{summary.sample_failed_count} failed after retries; "
        f"{summary.sample_unattempted_count} not attempted"
    )
    if summary.sampling_stop_reason:
        text += f" ({summary.sampling_stop_reason})"
    return text + "."


def product_status(summary):
    if summary.exit_code == 2:
        return "Config Issue"
    if summary.posthog_unavailable:
        return "PostHog Unavailable"
    if summary.sampling_incomplete:
        return "Sampling Incomplete"
    if summary.skipped:
        return "Skipped"
    if summary.error_count:
        return "Needs Attention"
    if summary.warning_count:
        return "Warnings Only"
    return "Clean"


def is_skipped_clean(summary):
    return summary.skipped and not summary.error_count and not summary.warning_count


def overall_status(summaries):
    active = [s for s in summaries if not is_skipped_clean(s)]
    if any(s.exit_code == 2 for s in active):
        return "Config Issue"
    if any(s.posthog_unavailable for s in active):
        return "PostHog Unavailable"
    if any(s.sampling_incomplete for s in active):
        return "Sampling Incomplete"
    if any(s.error_count for s in active):
        return "Needs Attention"
    if any(s.warning_count for s in active):
        return "Warnings Only"
    return "Clean"


def finding(severity, rule_id, rule_name, message):
    return Finding(severity=severity, rule_id=rule_id, rule_name=rule_name, message=message)


def add_finding(summary, severity, rule_id, rule_name, message):
    target = summary.errors if severity == "error" else summary.warnings
    target.append(finding(severity, rule_id, rule_name, message))


def grouped_findings(findings):
    groups = {}
    for item in findings:
        key = (item.rule_id, item.rule_name)
        groups.setdefault(key, []).append(item.message)
    return sorted(groups.items(), key=lambda entry: (-len(entry[1]), entry[0][0]))


def findings_text(summary):
    if summary.skipped:
        return summary.skip_reason
    if not summary.errors and not summary.warnings:
        return "All configured runtime checks passed."

    lines = []
    for label, findings in (("Top errors", summary.errors), ("Top warnings", summary.warnings)):
        groups = grouped_findings(findings)
        if not groups:
            continue
        if lines:
            lines.append("")
        lines.append(f"*{label}:*")
        for (rule_id, rule_name), messages in groups[:MAX_FINDING_GROUPS]:
            lines.append(f"- *{slack_escape(rule_id)}: {slack_escape(rule_name)}* ({len(messages)})")
            for message in messages[:MAX_FINDINGS_PER_GROUP]:
                lines.append(f"  - {escape_and_truncate(message)}")
    return "\n".join(lines)


def section(text, fields=None):
    block = {
        "type": "section",
        "text": {"type": "mrkdwn", "text": text},
    }
    if fields:
        block["fields"] = [{"type": "mrkdwn", "text": field} for field in fields]
    return block


def github_run_url():
    server_url = os.environ.get("GITHUB_SERVER_URL")
    repository = os.environ.get("GITHUB_REPOSITORY")
    run_id = os.environ.get("GITHUB_RUN_ID")
    if not all((server_url, repository, run_id)):
        return None
    return f"{server_url}/{repository}/actions/runs/{run_id}"


def summary_table(summaries):
    header = f"{'Product':<12}{'Status':<20}{'Expected':>8}  {'Sampled':>7}  {'Errors':>6}  {'Warnings':>8}"
    separator = "\u2500" * len(header)
    rows = []
    for s in summaries:
        rows.append(
            f"{display_product(s.product):<12}{product_status(s):<20}{s.expected_event_count:>8}  {s.sampled_event_count:>7}  {s.error_count:>6}  {s.warning_count:>8}"
        )
    return "```\n" + header + "\n" + separator + "\n" + "\n".join(rows) + "\n```"


def full_findings_markdown(summary):
    if summary.skipped:
        return summary.skip_reason
    if not summary.errors and not summary.warnings:
        return "All configured runtime checks passed."

    lines = []
    for label, findings in (("Errors", summary.errors), ("Warnings", summary.warnings)):
        groups = grouped_findings(findings)
        if not groups:
            continue
        if lines:
            lines.append("")
        lines.append(f"### {label}")
        for (rule_id, rule_name), messages in groups:
            lines.append(f"- {rule_id}: {rule_name} ({len(messages)})")
            for message in messages:
                lines.append(f"  - {message}")
    return "\n".join(lines)


def github_step_summary(summaries):
    lines = [
        "## PostHog Live Events Check",
        "",
        f"**Overall:** {overall_status(summaries)}",
        "",
        summary_table(summaries),
    ]
    for summary in summaries:
        lines.extend(
            [
                "",
                f"## {display_product(summary.product)}",
                "",
                f"**Status:** {product_status(summary)}",
                "",
            ]
        )
        coverage = sampling_coverage_text(summary)
        if coverage:
            lines.extend([f"**Sampling:** {coverage}", ""])
        lines.append(full_findings_markdown(summary))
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
                "text": "PostHog Live Events Check",
                "emoji": False,
            },
        }
    ]
    context = f"*Run time:* {timestamp}"
    run_url = github_run_url()
    if run_url:
        context += f"  |  <{run_url}|View GitHub run>"
    blocks.append({"type": "context", "elements": [{"type": "mrkdwn", "text": context}]})

    blocks.append(section(f"*Overall:*  {overall_status(summaries)}"))
    blocks.append(section(summary_table(summaries)))
    blocks.append({"type": "divider"})

    for summary in summaries:
        coverage = sampling_coverage_text(summary)
        has_findings = not summary.skipped and (summary.errors or summary.warnings)
        if not has_findings and not coverage:
            continue
        # Room for this product's (up to) 2 sections plus the omitted note,
        # trailing divider and context block.
        if len(blocks) + 5 > MAX_BLOCKS:
            blocks.append(section("_Additional products omitted. See the GitHub run for full details._"))
            break
        product_name = display_product(summary.product)
        if has_findings:
            blocks.append(section(cap_section_text(f"*{product_name}*\n\n{findings_text(summary)}")))
        if coverage:
            blocks.append(section(cap_section_text(f"*{product_name} sampling:* {slack_escape(coverage)}")))

    blocks.append({"type": "divider"})
    blocks.append({
        "type": "context",
        "elements": [{"type": "mrkdwn", "text": "_This is a summary. Full findings are in the GitHub run summary._"}],
    })
    return blocks[:MAX_BLOCKS]


def fallback_text(summaries):
    parts = [
        f"{summary.product}: {product_status(summary)} "
        f"({summary.error_count} errors, {summary.warning_count} warnings)"
        for summary in summaries
    ]
    return f"PostHog Live Events Check - {overall_status(summaries)} - " + "; ".join(parts)


def build_payload(summaries):
    return {"text": fallback_text(summaries), "blocks": build_blocks(summaries)}


# Mirrors the small Slack webhook helper in run-daily-validation.py; keep in sync.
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
                raise AutomationError(f"Slack webhook returned HTTP {response.status}")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise AutomationError(f"Slack webhook returned HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise AutomationError(f"Slack webhook request failed: {exc.reason}") from exc


def parse_retry_after(value, now):
    """Return the Retry-After delay in seconds, or None when absent or malformed.

    Accepts non-negative integer seconds or an HTTP-date (RFC 9110 §10.2.3).
    ``now`` is an aware UTC datetime used to resolve HTTP-dates.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    # ASCII digits only: str.isdigit() also accepts e.g. "²", which int() rejects.
    if re.fullmatch(r"[0-9]+", text):
        significant = text.lstrip("0") or "0"
        # Anything this long is far beyond MAX_RETRY_AFTER_SECONDS; avoid float overflow.
        if len(significant) > 9:
            return float("inf")
        return float(int(significant))
    try:
        when = email.utils.parsedate_to_datetime(text)
        if when is None:
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        return max(0.0, (when - now).total_seconds())
    except (TypeError, ValueError, IndexError, OverflowError):
        return None


def is_transient_url_error_reason(reason):
    """Allowlist of URLError reasons worth retrying; everything else is permanent."""
    if isinstance(reason, socket.gaierror):
        return reason.errno == socket.EAI_AGAIN
    return isinstance(reason, (TimeoutError, ConnectionError))


def read_error_preview(exc):
    """Read a bounded diagnostic preview from an HTTPError body without letting body I/O escape."""
    try:
        raw = exc.read(ERROR_PREVIEW_BYTES)
    except (OSError, http.client.HTTPException, ValueError):
        raw = b""
    finally:
        try:
            exc.close()
        except (OSError, http.client.HTTPException, ValueError):
            pass
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace")
    return str(raw or "")


class PostHogClient:
    def __init__(
        self,
        host,
        project_id,
        api_key,
        timeout=30,
        max_attempts=MAX_ATTEMPTS,
        sleep=time.sleep,
        clock=time.monotonic,
        wall_clock=None,
        deadline=None,
    ):
        if not host:
            raise AutomationError("PostHog host is required")
        if not project_id:
            raise AutomationError("PostHog project_id is required")
        if not api_key:
            raise AutomationError("PostHog personal API key is required")
        if max_attempts < 1:
            raise AutomationError("max_attempts must be at least 1")
        self.host = host.rstrip("/")
        self.project_id = project_id
        self.api_key = api_key
        self.timeout = timeout
        self.max_attempts = max_attempts
        self.sleep = sleep
        self.clock = clock
        self.wall_clock = wall_clock or (lambda: datetime.now(timezone.utc))
        # Soft budget: a monotonic ``clock`` value after which no new attempt or sleep starts.
        self.deadline = deadline

    def _remaining(self):
        if self.deadline is None:
            return float("inf")
        return self.deadline - self.clock()

    def _path_label(self, url):
        path = urllib.parse.urlsplit(url).path
        prefix = f"/api/projects/{self.project_id}/"
        return path[len(prefix):] if path.startswith(prefix) else path

    def _request_json(self, method, url, payload=None):
        data = None
        headers = {"Authorization": f"Bearer {self.api_key}"}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        label = f"{method} {self._path_label(url)}"

        for attempt in range(1, self.max_attempts + 1):
            remaining = self._remaining()
            if remaining <= 0:
                raise TransientPostHogError(
                    f"PostHog time budget exhausted before {label}",
                    stop_sampling=True,
                    reason="time budget exhausted",
                    request_sent=attempt > 1,
                )
            request = urllib.request.Request(url, data=data, headers=headers, method=method)
            retry_after = None
            try:
                with urllib.request.urlopen(request, timeout=min(self.timeout, remaining)) as response:
                    body = response.read().decode("utf-8")
            except urllib.error.HTTPError as exc:
                # Classify from status/headers before touching the body.
                status = exc.code
                retry_after_header = (exc.headers or {}).get("Retry-After")
                preview = read_error_preview(exc)
                failure = f"PostHog API returned HTTP {status}: {preview[:300]}"
                if status not in RETRYABLE_HTTP_STATUSES:
                    raise AutomationError(failure) from exc
                retry_after = parse_retry_after(retry_after_header, self.wall_clock())
            except urllib.error.URLError as exc:
                failure = f"PostHog API request failed: {exc.reason}"
                if not is_transient_url_error_reason(exc.reason):
                    raise AutomationError(failure) from exc
            except (TimeoutError, ConnectionError, http.client.IncompleteRead) as exc:
                failure = f"PostHog API request failed: {type(exc).__name__}: {exc}"
            else:
                try:
                    return json.loads(body) if body else {}
                except json.JSONDecodeError as exc:
                    raise AutomationError(f"PostHog API returned invalid JSON: {exc}") from exc

            self._wait_before_retry(attempt, label, failure, retry_after)

        raise AssertionError("unreachable: retry loop always returns or raises")

    def _wait_before_retry(self, attempt, label, failure, retry_after):
        """Sleep before the next attempt, or raise TransientPostHogError if we must give up."""
        final = attempt >= self.max_attempts
        if retry_after is not None:
            if final or retry_after > MAX_RETRY_AFTER_SECONDS or retry_after > self._remaining():
                raise TransientPostHogError(
                    f"{failure} (PostHog asked to retry after {retry_after:g}s on {label}; "
                    f"not honoured at attempt {attempt}/{self.max_attempts})",
                    stop_sampling=True,
                    reason="PostHog cooldown not honoured",
                )
            delay = retry_after
        else:
            if final:
                raise TransientPostHogError(
                    f"{failure} (on {label} after {attempt} attempts)",
                    stop_sampling=False,
                    reason="retries exhausted",
                )
            delay = min(BASE_BACKOFF_SECONDS * 2 ** (attempt - 1), MAX_BACKOFF_SECONDS)
            if delay > self._remaining():
                raise TransientPostHogError(
                    f"{failure} (on {label}; time budget exhausted before retry {attempt + 1})",
                    stop_sampling=True,
                    reason="time budget exhausted",
                )
        print(
            f"warning: {truncate(failure, 200)} on {label} (attempt {attempt}/{self.max_attempts}); "
            f"retrying in {delay:g}s",
            file=sys.stderr,
        )
        self.sleep(delay)

    def project_url(self, path, params=None):
        url = f"{self.host}/api/projects/{urllib.parse.quote(str(self.project_id))}/{path.lstrip('/')}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        return url

    def get_paginated(self, path, params=None):
        url = self.project_url(path, params or {})
        results = []
        while url:
            page = self._request_json("GET", url)
            if not isinstance(page, dict) or not isinstance(page.get("results"), list):
                raise AutomationError(f"PostHog paginated response missing results list for {path}")
            results.extend(page["results"])
            url = page.get("next")
        return results

    def query(self, hogql, name):
        payload = {"query": {"kind": "HogQLQuery", "query": hogql}, "name": name}
        response = self._request_json("POST", self.project_url("query/"), payload)
        # An empty list is a valid "no rows" answer; anything else is a malformed
        # response and must not be mistaken for an empty sample.
        if not isinstance(response, dict) or not isinstance(response.get("results"), list):
            raise AutomationError("PostHog query response missing results list")
        return response


def quote_hogql_string(value):
    return "'" + str(value).replace("\\", "\\\\").replace("'", "\\'") + "'"


def query_event_samples(client, event_name, window_days, sample_limit):
    hogql = (
        "select event, timestamp, properties "
        "from events "
        f"where event = {quote_hogql_string(event_name)} "
        f"and timestamp >= now() - interval {int(window_days)} day "
        "order by timestamp desc "
        f"limit {int(sample_limit)}"
    )
    response = client.query(hogql, f"daily catalog sample: {event_name}")
    return normalize_query_results(response)


def normalize_query_results(response):
    rows = response.get("results") if isinstance(response, dict) else None
    if not rows:
        return []
    if isinstance(rows[0], dict):
        return rows
    columns = response.get("columns") or response.get("types") or []
    normalized_columns = []
    for column in columns:
        if isinstance(column, dict):
            normalized_columns.append(column.get("name") or column.get("key"))
        else:
            normalized_columns.append(str(column))
    if not normalized_columns:
        normalized_columns = ["event", "timestamp", "properties"]
    out = []
    for row in rows:
        if isinstance(row, (list, tuple)):
            out.append({normalized_columns[i]: value for i, value in enumerate(row) if i < len(normalized_columns)})
    return out


def property_definition_names(client):
    rows = client.get_paginated(
        "property_definitions/",
        {"type": "event", "exclude_core_properties": "true", "limit": 500},
    )
    return {row.get("name") for row in rows if row.get("name")}


def event_definitions_by_name(client):
    rows = client.get_paginated(
        "event_definitions/",
        {"exclude_hidden": "false", "exclude_stale": "false", "limit": 500},
    )
    return {row.get("name"): row for row in rows if row.get("name")}


def is_system_event(name):
    lower = str(name).lower()
    return lower.startswith(SYSTEM_EVENT_PREFIXES)


def is_blank(value):
    return value is None or value == ""


def safe_sample_value(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value)
    if len(text) <= 40 and re.match(r"^[A-Za-z0-9_. -]+$", text) and "@" not in text and "://" not in text:
        return text
    return f"<redacted {type(value).__name__}>"


def prop_dictionary_entry(prop_dict, name):
    entries = prop_dict.get(name) or []
    if not entries:
        return None, set()
    types = {entry.get("type", "").strip().lower() for entry in entries}
    allowed = set()
    for entry in entries:
        allowed.update(value for value in entry.get("allowed_values", []) if value)
    if "enum" in types:
        return "enum", allowed
    if "boolean" in types:
        return "boolean", allowed
    if "number" in types or "numeric" in types:
        return "number", allowed
    if "array" in types:
        return "array", allowed
    if "uuid" in types:
        return "uuid", allowed
    if "string" in types:
        return "string", allowed
    return next(iter(types), ""), allowed


def validate_value(prop_name, value, prop_type, allowed_values):
    if is_blank(value) or not prop_type:
        return None
    if prop_type == "enum":
        if str(value) not in allowed_values:
            return f"`{prop_name}` value {safe_sample_value(value)} is not in allowed values"
        return None
    if prop_type == "boolean" and not isinstance(value, bool):
        return f"`{prop_name}` expected boolean, saw {type(value).__name__}"
    if prop_type == "number" and (not isinstance(value, (int, float)) or isinstance(value, bool)):
        return f"`{prop_name}` expected number, saw {type(value).__name__}"
    if prop_type == "array" and not isinstance(value, list):
        return f"`{prop_name}` expected array, saw {type(value).__name__}"
    if prop_type == "uuid":
        try:
            uuid.UUID(str(value))
        except (ValueError, TypeError, AttributeError):
            return f"`{prop_name}` expected UUID-shape value, saw {safe_sample_value(value)}"
    return None


def property_validation_rule(event, prop_dict, prop_name):
    if prop_name in event.inline_enums:
        return "enum", set(event.inline_enums[prop_name])
    return prop_dictionary_entry(prop_dict, prop_name)


def schema_required_properties(schema_event_props, event, group_rules=None):
    """Properties an event must carry beyond its own catalog row.

    Two sources: the schema's Standard Event Properties table ("When to Include"
    phrases) and the product's ``group_property_rules`` from schema frontmatter.
    """
    required = set()
    source = event.source.lower()
    event_type = event.event_type
    for prop, info in schema_event_props.items():
        when = info.get("when", "").lower()
        if "all frontend events" in when and "frontend" in source:
            required.add(prop)
        # `user_action` is the older name for the Interaction event type.
        if event_type == "Interaction" and (
            "all interaction events" in when or "all `user_action` events" in when
        ):
            required.add(prop)
    for rule in group_rules or ():
        group = str(rule.get("group", "")).strip()
        prop = str(rule.get("property", "")).strip()
        if group and prop and event.group == group:
            required.add(prop)
    return required


def required_property_names(schema_event_props, event, group_rules=None):
    names = {spec.name for spec in event.properties if not spec.optional}
    names.update(schema_required_properties(schema_event_props, event, group_rules))
    return names


def catalog_property_names(events):
    names = set()
    for event in events.values():
        names.update(spec.name for spec in event.properties)
    return names


def collect_event_drift(summary, catalog_events, event_defs, removed_events, now, window_days):
    catalog_names = set(catalog_events)
    expected_names = set(expected_catalog_events(catalog_events))

    for name in sorted(expected_names - set(event_defs)):
        matches = get_close_matches(name, event_defs.keys(), n=2, cutoff=0.82)
        suffix = f" Near matches: {', '.join(matches)}." if matches else ""
        add_finding(summary, "error", "event_definition", "Event definition coverage", f'"{name}" is missing from PostHog event definitions.{suffix}')

    for name, event in expected_catalog_events(catalog_events).items():
        definition = event_defs.get(name)
        if not definition:
            continue
        last_seen_at = definition.get("last_seen_at")
        if not last_seen_at:
            add_finding(summary, "error", "event_definition", "Event definition coverage", f'"{name}" has no last_seen_at in PostHog')
        elif not is_fresh(last_seen_at, now, window_days):
            add_finding(summary, "warning", "event_freshness", "Event freshness", f'"{name}" last seen at {last_seen_at}, outside the {window_days}-day window')

    unexpected = []
    for name, definition in event_defs.items():
        if name in catalog_names or is_system_event(name):
            continue
        if is_fresh(definition.get("last_seen_at"), now, window_days):
            unexpected.append(name)
    unexpected = sorted(unexpected)
    for name in unexpected[:20]:
        add_finding(summary, "warning", "event_drift", "Uncataloged PostHog event", f'"{name}" is recent in PostHog but not in the catalog')
    if len(unexpected) > 20:
        add_finding(
            summary,
            "warning",
            "event_drift",
            "Uncataloged PostHog event",
            f"{len(unexpected) - 20} additional recent uncataloged events omitted from Slack",
        )

    for name in sorted(removed_events):
        definition = event_defs.get(name)
        if definition and is_fresh(definition.get("last_seen_at"), now, window_days):
            add_finding(summary, "warning", "removed_event", "Removed event still firing", f'"{name}" is listed as removed but was recently seen')

    for name, event in catalog_events.items():
        if event.status not in DEV_STATUSES:
            continue
        definition = event_defs.get(name)
        if definition and is_fresh(definition.get("last_seen_at"), now, window_days):
            add_finding(summary, "warning", "dev_event", "Dev event seen in production", f'"{name}" has status {event.status} but was recently seen')


def fresh_expected_events(expected_events, event_defs, now, window_days):
    out = {}
    for name, event in expected_events.items():
        definition = event_defs.get(name)
        if definition and is_fresh(definition.get("last_seen_at"), now, window_days):
            out[name] = event
    return out


def validate_samples(summary, event, samples, prop_dict, schema_event_props, group_rules=None):
    required = required_property_names(schema_event_props, event, group_rules)
    catalog_props = {spec.name for spec in event.properties}
    props_to_validate = catalog_props | required
    sample_properties = []
    for row in samples:
        properties = row.get("properties")
        if isinstance(properties, str):
            try:
                properties = json.loads(properties)
            except json.JSONDecodeError:
                properties = {}
        if not isinstance(properties, dict):
            properties = {}
        sample_properties.append(properties)

    sample_count = len(sample_properties)
    missing_counts = {prop: 0 for prop in required}
    value_errors = {}

    for properties in sample_properties:
        for prop in required:
            if prop not in properties:
                missing_counts[prop] += 1

        for prop in props_to_validate:
            if prop not in properties:
                continue
            prop_type, allowed = property_validation_rule(event, prop_dict, prop)
            error = validate_value(prop, properties.get(prop), prop_type, allowed)
            if error:
                rule = "enum_drift" if prop_type == "enum" else "value_type"
                name = "Enum drift" if prop_type == "enum" else "Declared type validation"
                key = (rule, name, error)
                value_errors[key] = value_errors.get(key, 0) + 1

    for prop, count in sorted(missing_counts.items()):
        if count:
            add_finding(
                summary,
                "error",
                "property_presence",
                "Required key presence",
                f'"{event.name}" missing required key `{prop}` on {count}/{sample_count} sampled rows',
            )

    for (rule, name, error), count in sorted(value_errors.items()):
        add_finding(
            summary,
            "error",
            rule,
            name,
            f'"{event.name}": {error} on {count}/{sample_count} sampled rows',
        )


def sample_fresh_events(summary, client, fresh_events, args, prop_dict, schema_event_props, group_rules=None):
    """Query and validate samples per fresh event, isolating transient PostHog failures.

    A TransientPostHogError for one event becomes a warning and sampling continues,
    unless the error asks to stop (cooldown/budget) or the cumulative failure limit
    is reached. Plain AutomationError (auth, bad query, malformed response) propagates.
    """
    ordered = sorted(fresh_events.items())
    summary.fresh_event_count = len(ordered)
    attempted = 0
    for index, (name, event) in enumerate(ordered):
        try:
            samples = query_event_samples(client, name, args.window_days, args.sample_limit)
        except TransientPostHogError as exc:
            if exc.request_sent:
                attempted += 1
                summary.sample_failed_count += 1
                add_finding(
                    summary,
                    "warning",
                    "sample_query_failed",
                    "Runtime sample query failed",
                    f'"{name}" sample query failed after retries: {truncate(exc)}',
                )
                not_attempted = len(ordered) - index - 1
            else:
                not_attempted = len(ordered) - index
            stop_reason = ""
            if exc.stop_sampling:
                stop_reason = exc.reason
            elif summary.sample_failed_count >= MAX_SAMPLE_FAILURES:
                stop_reason = f"failure limit of {MAX_SAMPLE_FAILURES} reached"
            if stop_reason:
                summary.sample_unattempted_count = not_attempted
                summary.sampling_stop_reason = stop_reason
                add_finding(
                    summary,
                    "warning",
                    "sampling_stopped",
                    "Runtime sampling stopped",
                    f"Sampling stopped ({stop_reason}) after {attempted} of {len(ordered)} fresh events; "
                    f"{summary.sample_failed_count} failed, {not_attempted} not attempted",
                )
                break
            continue
        attempted += 1
        if not samples:
            add_finding(summary, "warning", "sample_mismatch", "Runtime sampling consistency", f'"{name}" is fresh by event definition but HogQL returned zero sample rows')
            continue
        summary.sampled_event_count += 1
        validate_samples(summary, event, samples, prop_dict, schema_event_props, group_rules)

    summary.sampling_incomplete = bool(
        summary.sampling_stop_reason
        or summary.sample_failed_count >= MAX_SAMPLE_FAILURES
        or (attempted and summary.sample_failed_count == attempted)
    )


def validate_product(product, validator, config, args, now, deadline=None):
    paths = validator.product_paths(product)
    catalog_events = parse_runtime_catalog(validator, paths.catalog_path)
    _catalog_events, prop_dict, _duplicates = validator.parse_catalog(paths.catalog_path)
    removed_events = parse_removed_events(validator, paths.catalog_path)
    (
        _std_objects,
        _person_props,
        schema_event_props,
        _result_pattern,
        _result_pattern_errors,
        _event_types,
    ) = validator.parse_schema(paths.schema_path, paths.shared_event_types_path)

    expected = expected_catalog_events(catalog_events)
    summary = ProductRuntimeSummary(product=product, expected_event_count=len(expected))
    if not catalog_events and paths.config.allow_empty_catalog:
        summary.skipped = True
        summary.skip_reason = "Catalog is intentionally empty for this product."
        return summary
    if not expected:
        summary.skipped = True
        summary.skip_reason = "No Live catalog events to check."
        return summary
    if config is None or not config.project_id:
        summary.skipped = True
        summary.skip_reason = "No PostHog project_id configured for this product."
        add_finding(summary, "warning", "config", "PostHog config", summary.skip_reason)
        return summary
    if not config.host:
        raise AutomationError(f"{product}: PostHog host is required when project_id is configured")
    if not config.api_key_env:
        raise AutomationError(f"{product}: api_key_env is required when project_id is configured")
    api_key = os.environ.get(config.api_key_env)
    if not api_key:
        raise AutomationError(f"{product}: environment variable {config.api_key_env} is required")

    client = PostHogClient(config.host, config.project_id, api_key, deadline=deadline)
    event_defs = event_definitions_by_name(client)
    collect_event_drift(summary, catalog_events, event_defs, removed_events, now, args.window_days)

    property_defs = property_definition_names(client)
    for prop in sorted(catalog_property_names(expected)):
        if prop.startswith("$"):
            continue
        if prop not in property_defs:
            add_finding(summary, "warning", "property_definition", "Property definition pre-filter", f"`{prop}` is used by expected catalog events but is not in PostHog event property definitions")

    fresh_events = fresh_expected_events(expected, event_defs, now, args.window_days)
    group_rules = getattr(paths.config, "group_property_rules", None)
    sample_fresh_events(summary, client, fresh_events, args, prop_dict, schema_event_props, group_rules)
    return summary


def automation_summary(product, message, transient=False):
    """Summary for a product whose run aborted.

    Transient PostHog failures (capacity, timeouts) use exit_code 1 and render as
    "PostHog Unavailable"; permanent/configuration failures keep exit_code 2
    ("Config Issue").
    """
    rule_name = "PostHog unavailable" if transient else "Validator automation"
    return ProductRuntimeSummary(
        product=product,
        exit_code=1 if transient else 2,
        expected_event_count=0,
        posthog_unavailable=transient,
        errors=[
            finding("error", "automation", rule_name, message),
        ],
    )


def discover_products(validator):
    return validator._discovered_products()


def parse_args(argv):
    parser = argparse.ArgumentParser(
        description=(
            "Validate product catalogs against recent PostHog runtime data. Posts a digest "
            "to Slack when SLACK_WEBHOOK_URL is set; otherwise prints the findings."
        ),
    )
    parser.add_argument("--dry-run", action="store_true", help="Print Slack JSON and skip posting.")
    parser.add_argument(
        "--no-slack",
        action="store_true",
        help="Print the findings even when SLACK_WEBHOOK_URL is set. Use for runs started by hand.",
    )
    parser.add_argument(
        "--product",
        action="append",
        default=[],
        help="Check only this product. Repeat for several. Default: every product under docs/.",
    )
    parser.add_argument("--config", default=str(DEFAULT_CONFIG_PATH), help="Path to PostHog project config JSON.")
    parser.add_argument("--window-days", type=int, default=7, help="Freshness and sampling window in days.")
    parser.add_argument("--sample-limit", type=int, default=20, help="Maximum HogQL sample rows per event.")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.window_days <= 0:
        raise AutomationError("--window-days must be positive")
    if args.sample_limit <= 0:
        raise AutomationError("--sample-limit must be positive")

    load_env_file()
    webhook_url = os.environ.get("SLACK_WEBHOOK_URL")

    validator = load_validator_module()
    products = discover_products(validator)
    if args.product:
        unknown = sorted(set(args.product) - set(products))
        if unknown:
            listing = ", ".join(products) if products else "(none)"
            raise AutomationError(
                f"Unknown product(s): {', '.join(unknown)}. Discovered products: {listing}"
            )
        products = [product for product in products if product in set(args.product)]
    if not products:
        print("No products found under docs/. Nothing to check yet.")
        return 0

    configs = load_posthog_config(args.config)
    now = datetime.now(timezone.utc)
    deadline = time.monotonic() + TIME_BUDGET_SECONDS

    summaries = []
    automation_failed = False
    for product in products:
        try:
            summary = validate_product(product, validator, configs.get(product), args, now, deadline=deadline)
        except Exception as exc:
            automation_failed = True
            print(f"error: {product}: {exc}", file=sys.stderr)
            summary = automation_summary(product, str(exc), transient=isinstance(exc, TransientPostHogError))
        else:
            if summary.sampling_incomplete:
                automation_failed = True
                print(
                    f"error: {product}: sampling incomplete - {sampling_coverage_text(summary)}",
                    file=sys.stderr,
                )
        summaries.append(summary)

    write_github_step_summary(summaries)
    payload = build_payload(summaries)
    if args.dry_run:
        print(json.dumps(payload, indent=2))
    elif webhook_url and not args.no_slack:
        post_to_slack(webhook_url, payload)
    else:
        print(github_step_summary(summaries))
    return 1 if automation_failed else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        sys.exit(1)
