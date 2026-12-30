import contextlib
import email.message
import email.utils
import http.client
import importlib.util
import io
import json
import os
import socket
import ssl
import tempfile
import types
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = REPO_ROOT / "scripts" / "run-posthog-catalog-validation.py"

spec = importlib.util.spec_from_file_location("run_posthog_catalog_validation", SCRIPT_PATH)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

VALIDATOR_PATH = REPO_ROOT / "scripts" / "validate-analytics-docs.py"
validator_spec = importlib.util.spec_from_file_location("validate_analytics_docs", VALIDATOR_PATH)
validator = importlib.util.module_from_spec(validator_spec)
validator_spec.loader.exec_module(validator)


class FakeResponse:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, _exc_type, _exc, _tb):
        return False

    def read(self):
        if isinstance(self.payload, bytes):
            return self.payload
        return json.dumps(self.payload).encode("utf-8")


class PropertyQualifierTests(unittest.TestCase):
    def test_parse_properties_cell_preserves_optional_and_scope_qualifiers(self):
        specs, enums = runner.parse_properties_cell(
            validator,
            "`target_team_name` (optional), `is_team_specific` (boolean), "
            "`entry_point` (login page only), `action`: `click` | `submit`",
        )
        by_name = {spec.name: spec for spec in specs}

        self.assertTrue(by_name["target_team_name"].optional)
        self.assertEqual(by_name["target_team_name"].optional_reason, "optional")
        self.assertFalse(by_name["is_team_specific"].optional)
        self.assertTrue(by_name["entry_point"].optional)
        self.assertEqual(by_name["entry_point"].optional_reason, "scope")
        self.assertFalse(by_name["action"].optional)
        self.assertEqual(enums["action"], ["click", "submit"])

    def test_expected_catalog_event_filtering(self):
        events = {
            "Live Event": runner.RuntimeEvent("Live Event", "", "", "", [], {}, "", "Live", ""),
            "Legacy Event": runner.RuntimeEvent("Legacy Event", "", "", "", [], {}, "", "Live (legacy)", ""),
            "Dev Event": runner.RuntimeEvent("Dev Event", "", "", "", [], {}, "", "Dev", ""),
            "Not Started": runner.RuntimeEvent("Not Started", "", "", "", [], {}, "", "Not Started", ""),
        }

        self.assertEqual(
            set(runner.expected_catalog_events(events)),
            {"Live Event", "Legacy Event"},
        )


class RuntimeValidationTests(unittest.TestCase):
    def test_required_key_presence_allows_blank_but_flags_missing(self):
        summary = runner.ProductRuntimeSummary(product="acme")
        event = runner.RuntimeEvent(
            name="Login Started Button Clicked",
            area="Account",
            event_type="Interaction",
            source="Frontend",
            properties=[
                runner.PropertySpec("action"),
                runner.PropertySpec("action_value"),
                runner.PropertySpec("entry_point", "login page only", optional=True, optional_reason="scope"),
            ],
            inline_enums={},
            group="",
            status="Live",
            section="Login",
        )
        prop_dict = {
            "action": [{"type": "enum", "allowed_values": ["click"], "used_in": []}],
            "action_value": [{"type": "string", "allowed_values": [], "used_in": []}],
        }
        schema_event_props = {
            "action": {"when": "All `user_action` events"},
            "action_value": {"when": "All `user_action` events"},
            "component": {"when": "All `user_action` events"},
        }

        runner.validate_samples(
            summary,
            event,
            [{"properties": {"action": "", "action_value": ""}}],
            prop_dict,
            schema_event_props,
        )

        messages = [finding.message for finding in summary.errors]
        self.assertFalse(any("`action`" in message for message in messages))
        self.assertFalse(any("`action_value`" in message for message in messages))
        self.assertTrue(any("`component`" in message for message in messages))
        self.assertFalse(any("`entry_point`" in message for message in messages))

    def test_declared_type_validation_uses_catalog_buckets_only(self):
        summary = runner.ProductRuntimeSummary(product="acme")
        event = runner.RuntimeEvent(
            name="Survey Response Started",
            area="Member",
            event_type="Started",
            source="Frontend",
            properties=[
                runner.PropertySpec("input_mode"),
                runner.PropertySpec("questions_count"),
                runner.PropertySpec("has_attachment"),
                runner.PropertySpec("link_types"),
                runner.PropertySpec("job_id"),
                runner.PropertySpec("current_page_context"),
            ],
            inline_enums={},
            group="job",
            status="Live",
            section="Survey",
        )
        prop_dict = {
            "input_mode": [{"type": "enum", "allowed_values": ["text", "voice"], "used_in": []}],
            "questions_count": [{"type": "number", "allowed_values": [], "used_in": []}],
            "has_attachment": [{"type": "boolean", "allowed_values": [], "used_in": []}],
            "link_types": [{"type": "array", "allowed_values": [], "used_in": []}],
            "job_id": [{"type": "UUID", "allowed_values": [], "used_in": []}],
            "current_page_context": [{"type": "string", "allowed_values": [], "used_in": []}],
        }

        runner.validate_samples(
            summary,
            event,
            [
                {
                    "properties": {
                        "input_mode": "video",
                        "questions_count": "3",
                        "has_attachment": "true",
                        "link_types": "github",
                        "job_id": "not-a-uuid",
                        "current_page_context": "foo_at",
                    }
                }
            ],
            prop_dict,
            {},
        )

        encoded = "\n".join(finding.message for finding in summary.errors)
        self.assertIn("input_mode", encoded)
        self.assertIn("questions_count", encoded)
        self.assertIn("has_attachment", encoded)
        self.assertIn("link_types", encoded)
        self.assertIn("job_id", encoded)
        self.assertNotIn("current_page_context", encoded)

    def test_sample_findings_are_aggregated_instead_of_per_row(self):
        summary = runner.ProductRuntimeSummary(product="acme")
        event = runner.RuntimeEvent(
            name="Create Job Button Clicked",
            area="Admin",
            event_type="Interaction",
            source="Frontend",
            properties=[runner.PropertySpec("action")],
            inline_enums={},
            group="",
            status="Live",
            section="Admin",
        )

        runner.validate_samples(
            summary,
            event,
            [{"properties": {"action": "click"}}, {"properties": {"action": "click"}}],
            {"action": [{"type": "enum", "allowed_values": ["click"], "used_in": []}]},
            {"component": {"when": "All `user_action` events"}},
        )

        self.assertEqual(summary.error_count, 1)
        self.assertIn("`component`", summary.errors[0].message)
        self.assertIn("2/2 sampled rows", summary.errors[0].message)

    def test_inline_enum_allowlists_are_validated_without_dictionary_entry(self):
        summary = runner.ProductRuntimeSummary(product="acme")
        event = runner.RuntimeEvent(
            name="Inline Enum Event",
            area="Test",
            event_type="Interaction",
            source="Frontend",
            properties=[runner.PropertySpec("action")],
            inline_enums={"action": ["click"]},
            group="",
            status="Live",
            section="Test",
        )

        runner.validate_samples(
            summary,
            event,
            [{"properties": {"action": "submit"}}, {"properties": {"action": "submit"}}],
            {},
            {},
        )

        self.assertEqual(summary.error_count, 1)
        self.assertEqual(summary.errors[0].rule_id, "enum_drift")
        self.assertIn("2/2 sampled rows", summary.errors[0].message)

    def test_uncataloged_event_drift_reports_truncation(self):
        summary = runner.ProductRuntimeSummary(product="acme")
        now = datetime(2026, 7, 8, tzinfo=timezone.utc)
        event_defs = {
            f"Unexpected Event {i}": {"last_seen_at": "2026-07-08T00:00:00Z"}
            for i in range(22)
        }

        runner.collect_event_drift(summary, {}, event_defs, set(), now, 7)

        messages = [finding.message for finding in summary.warnings]
        self.assertEqual(len(summary.warnings), 21)
        self.assertTrue(any("additional recent uncataloged events" in msg for msg in messages))


class ApiShapeTests(unittest.TestCase):
    def test_normalize_query_results_supports_rows_with_columns(self):
        rows = runner.normalize_query_results(
            {
                "columns": ["event", "timestamp", "properties"],
                "results": [["Page Viewed", "2026-07-08T00:00:00Z", {"foo": "bar"}]],
            }
        )

        self.assertEqual(rows[0]["event"], "Page Viewed")
        self.assertEqual(rows[0]["properties"], {"foo": "bar"})

    def test_load_config_indexes_products(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
            json.dump(
                {
                    "products": [
                        {
                            "product": "acme",
                            "host": "https://us.posthog.com",
                            "project_id": "123",
                            "api_key_env": "POSTHOG_ACME_PERSONAL_API_KEY",
                        }
                    ]
                },
                tmp,
            )
            tmp_path = Path(tmp.name)
        self.addCleanup(tmp_path.unlink)

        config = runner.load_posthog_config(tmp_path)

        self.assertEqual(config["acme"].project_id, "123")
        self.assertEqual(config["acme"].host, "https://us.posthog.com")

    def test_freshness_splits_old_and_missing_timestamps(self):
        now = datetime(2026, 7, 8, tzinfo=timezone.utc)
        self.assertFalse(runner.is_fresh(None, now, 7))
        self.assertFalse(runner.is_fresh("2026-06-01T00:00:00Z", now, 7))
        self.assertTrue(runner.is_fresh("2026-07-07T00:00:00Z", now, 7))

    def test_posthog_client_paginates_and_sends_auth_header(self):
        client = runner.PostHogClient("https://us.posthog.com", "123", "secret")
        requests = []
        responses = [
            FakeResponse({"results": [{"name": "one"}], "next": "https://next.example/page"}),
            FakeResponse({"results": [{"name": "two"}], "next": None}),
        ]

        def fake_urlopen(request, timeout):
            requests.append((request, timeout))
            return responses.pop(0)

        with mock.patch.object(runner.urllib.request, "urlopen", side_effect=fake_urlopen):
            rows = client.get_paginated("event_definitions/", {"limit": 1})

        self.assertEqual([row["name"] for row in rows], ["one", "two"])
        self.assertEqual(requests[0][0].headers["Authorization"], "Bearer secret")
        self.assertEqual(requests[0][1], 30)

    def test_posthog_client_rejects_malformed_json(self):
        client = runner.PostHogClient("https://us.posthog.com", "123", "secret")

        with mock.patch.object(
            runner.urllib.request,
            "urlopen",
            return_value=FakeResponse(b"not-json"),
        ):
            with self.assertRaisesRegex(runner.AutomationError, "invalid JSON"):
                client.get_paginated("event_definitions/")

    def test_posthog_client_wraps_http_and_url_errors(self):
        # unittest's enterContext needs Python 3.11; this form also runs on 3.9.
        quiet = contextlib.redirect_stderr(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)
        sleeps = []
        client = runner.PostHogClient("https://us.posthog.com", "123", "secret", sleep=sleeps.append)
        http_error = urllib.error.HTTPError(
            "https://us.posthog.com",
            403,
            "Forbidden",
            {},
            io.BytesIO(b"missing scope"),
        )

        with mock.patch.object(runner.urllib.request, "urlopen", side_effect=http_error) as urlopen:
            with self.assertRaisesRegex(runner.AutomationError, "HTTP 403") as ctx:
                client.get_paginated("event_definitions/")
        self.assertNotIsInstance(ctx.exception, runner.TransientPostHogError)
        self.assertEqual(urlopen.call_count, 1)

        url_error = urllib.error.URLError(TimeoutError("timed out"))
        with mock.patch.object(runner.urllib.request, "urlopen", side_effect=url_error) as urlopen:
            with self.assertRaisesRegex(runner.TransientPostHogError, "request failed"):
                client.get_paginated("event_definitions/")
        self.assertEqual(urlopen.call_count, runner.MAX_ATTEMPTS)
        self.assertEqual(sleeps, [2, 4, 8])

    def test_posthog_client_config_validation(self):
        with self.assertRaisesRegex(runner.AutomationError, "personal API key"):
            runner.PostHogClient("https://us.posthog.com", "123", "")


# ---------------------------------------------------------------------------
# Retry / resilience helpers
# ---------------------------------------------------------------------------

WALL_NOW = datetime(2026, 11, 16, 16, 0, 0, tzinfo=timezone.utc)
OK_PAGE = {"results": [{"name": "ok"}], "next": None}


class FakeErrorBody:
    def __init__(self, data=b"", read_exc=None):
        self.data = data
        self.read_exc = read_exc
        self.closed = False
        self.read_sizes = []

    def read(self, size=-1):
        self.read_sizes.append(size)
        if self.read_exc is not None:
            raise self.read_exc
        if size is None or size < 0:
            return self.data
        return self.data[:size]

    def close(self):
        self.closed = True


class FlakyResponse(FakeResponse):
    """A 200 response whose body read fails."""

    def __init__(self, read_exc):
        super().__init__({})
        self.read_exc = read_exc

    def read(self):
        raise self.read_exc


def make_http_error(code, body=b"busy", retry_after=None, read_exc=None):
    headers = email.message.Message()
    if retry_after is not None:
        headers["Retry-After"] = retry_after
    fp = FakeErrorBody(body, read_exc)
    return urllib.error.HTTPError("https://us.posthog.com/api/projects/123/query/", code, "err", headers, fp), fp


class FakeClock:
    def __init__(self, now=0.0):
        self.now = now

    def __call__(self):
        return self.now


class QuietStderrMixin:
    """Retry warnings go to stderr by design; keep test output readable."""

    def setUp(self):
        super().setUp()
        self.stderr = io.StringIO()
        redirect = contextlib.redirect_stderr(self.stderr)
        redirect.__enter__()
        self.addCleanup(redirect.__exit__, None, None, None)


class RetryClientTests(QuietStderrMixin, unittest.TestCase):
    def test_retry_warning_is_logged_to_stderr(self):
        client, _sleeps = self.make_client()
        error, _fp = make_http_error(503)
        with self.urlopen_sequence(error, FakeResponse(OK_PAGE)):
            client.get_paginated("event_definitions/")
        self.assertIn("HTTP 503: busy on GET event_definitions/ (attempt 1/4); retrying in 2s", self.stderr.getvalue())

    def make_client(self, deadline=None, clock_start=0.0, max_attempts=runner.MAX_ATTEMPTS):
        clock = FakeClock(clock_start)
        sleeps = []

        def sleep(seconds):
            sleeps.append(seconds)
            clock.now += seconds

        client = runner.PostHogClient(
            "https://us.posthog.com",
            "123",
            "secret",
            max_attempts=max_attempts,
            sleep=sleep,
            clock=clock,
            wall_clock=lambda: WALL_NOW,
            deadline=deadline,
        )
        return client, sleeps

    def urlopen_sequence(self, *outcomes):
        """side_effect yielding a fresh outcome per call; exceptions are raised."""
        queue = list(outcomes)

        def fake_urlopen(_request, timeout):
            item = queue.pop(0)
            if isinstance(item, BaseException):
                raise item
            return item

        return mock.patch.object(runner.urllib.request, "urlopen", side_effect=fake_urlopen)

    def test_permanent_url_errors_fail_fast(self):
        permanent = [
            urllib.error.URLError(ssl.SSLCertVerificationError(1, "certificate verify failed")),
            urllib.error.URLError(ssl.SSLError(1, "wrong version number")),
            urllib.error.URLError("unknown url type: x"),
            urllib.error.URLError(socket.gaierror(socket.EAI_NONAME, "Name or service not known")),
        ]
        for error in permanent:
            with self.subTest(reason=repr(error.reason)):
                client, sleeps = self.make_client()
                with self.urlopen_sequence(error) as urlopen:
                    with self.assertRaises(runner.AutomationError) as ctx:
                        client.get_paginated("event_definitions/")
                self.assertNotIsInstance(ctx.exception, runner.TransientPostHogError)
                self.assertEqual(urlopen.call_count, 1)
                self.assertEqual(sleeps, [])

    def test_transient_url_errors_and_connection_errors_retry(self):
        transient = [
            urllib.error.URLError(socket.gaierror(socket.EAI_AGAIN, "Temporary failure in name resolution")),
            urllib.error.URLError(ConnectionRefusedError(61, "refused")),
            ConnectionResetError(54, "reset"),
            http.client.RemoteDisconnected("closed"),
        ]
        for error in transient:
            with self.subTest(error=repr(error)):
                client, sleeps = self.make_client()
                with self.urlopen_sequence(error, FakeResponse(OK_PAGE)) as urlopen:
                    rows = client.get_paginated("event_definitions/")
                self.assertEqual(rows, [{"name": "ok"}])
                self.assertEqual(urlopen.call_count, 2)
                self.assertEqual(sleeps, [2])

    def test_503_then_success(self):
        client, sleeps = self.make_client()
        error, _fp = make_http_error(503)
        with self.urlopen_sequence(error, FakeResponse(OK_PAGE)) as urlopen:
            rows = client.get_paginated("event_definitions/")
        self.assertEqual(rows, [{"name": "ok"}])
        self.assertEqual(urlopen.call_count, 2)
        self.assertEqual(sleeps, [2])

    def test_parse_retry_after(self):
        self.assertEqual(runner.parse_retry_after("7", WALL_NOW), 7.0)
        self.assertEqual(runner.parse_retry_after("0", WALL_NOW), 0.0)
        http_date = email.utils.format_datetime(WALL_NOW + timedelta(seconds=5), usegmt=True)
        self.assertEqual(runner.parse_retry_after(http_date, WALL_NOW), 5.0)
        past_date = email.utils.format_datetime(WALL_NOW - timedelta(seconds=30), usegmt=True)
        self.assertEqual(runner.parse_retry_after(past_date, WALL_NOW), 0.0)
        for bad in (None, "", "abc", "-3", "1.5", "²", "٣"):
            with self.subTest(value=bad):
                self.assertIsNone(runner.parse_retry_after(bad, WALL_NOW))
        self.assertEqual(runner.parse_retry_after("9" * 309, WALL_NOW), float("inf"))
        self.assertEqual(runner.parse_retry_after("0000000007", WALL_NOW), 7.0)
        self.assertEqual(runner.parse_retry_after("000", WALL_NOW), 0.0)
        for overflowing in (
            "Mon, 16 Nov 99999999999 16:00:00 GMT",
            "Mon, 16 Nov 2026 16:00:00 +99999999",
        ):
            with self.subTest(value=overflowing):
                self.assertIsNone(runner.parse_retry_after(overflowing, WALL_NOW))

    def test_huge_or_non_ascii_retry_after_stays_transient(self):
        # Huge cooldown -> stop sampling (not honoured); non-ASCII digit -> treated as absent (backoff).
        client, sleeps = self.make_client()
        error, _fp = make_http_error(503, retry_after="9" * 309)
        with self.urlopen_sequence(error) as urlopen:
            with self.assertRaises(runner.TransientPostHogError) as ctx:
                client.get_paginated("event_definitions/")
        self.assertTrue(ctx.exception.stop_sampling)
        self.assertEqual(urlopen.call_count, 1)
        self.assertEqual(sleeps, [])

        client, sleeps = self.make_client()
        error, _fp = make_http_error(503, retry_after="²")
        with self.urlopen_sequence(error, FakeResponse(OK_PAGE)):
            self.assertEqual(client.get_paginated("event_definitions/"), [{"name": "ok"}])
        self.assertEqual(sleeps, [2])

    def test_retry_after_controls_delay(self):
        http_date = email.utils.format_datetime(WALL_NOW + timedelta(seconds=5), usegmt=True)
        cases = [("7", [7.0]), (http_date, [5.0]), ("0", [0.0]), ("abc", [2]), ("-3", [2]), (None, [2])]
        for header, expected in cases:
            with self.subTest(header=header):
                client, sleeps = self.make_client()
                error, _fp = make_http_error(503, retry_after=header)
                with self.urlopen_sequence(error, FakeResponse(OK_PAGE)):
                    client.get_paginated("event_definitions/")
                self.assertEqual(sleeps, expected)

    def test_unhonourable_retry_after_stops_without_retrying(self):
        cases = [
            ("over cap", dict(), "999"),
            ("over budget", dict(deadline=5.0), "7"),
            ("final attempt", dict(max_attempts=1), "2"),
        ]
        for label, kwargs, header in cases:
            with self.subTest(case=label):
                client, sleeps = self.make_client(**kwargs)
                error, _fp = make_http_error(429, retry_after=header)
                with self.urlopen_sequence(error) as urlopen:
                    with self.assertRaises(runner.TransientPostHogError) as ctx:
                        client.get_paginated("event_definitions/")
                self.assertTrue(ctx.exception.stop_sampling)
                self.assertEqual(ctx.exception.reason, "PostHog cooldown not honoured")
                self.assertIn("HTTP 429", str(ctx.exception))
                self.assertEqual(urlopen.call_count, 1)
                self.assertEqual(sleeps, [])

    def test_backoff_crossing_deadline_stops(self):
        client, sleeps = self.make_client(deadline=1.0)
        error, _fp = make_http_error(503)
        with self.urlopen_sequence(error) as urlopen:
            with self.assertRaises(runner.TransientPostHogError) as ctx:
                client.get_paginated("event_definitions/")
        self.assertTrue(ctx.exception.stop_sampling)
        self.assertEqual(ctx.exception.reason, "time budget exhausted")
        self.assertTrue(ctx.exception.request_sent)
        self.assertEqual(urlopen.call_count, 1)
        self.assertEqual(sleeps, [])

    def test_timeout_is_clamped_to_remaining_budget(self):
        client, _sleeps = self.make_client(deadline=10.0)
        timeouts = []

        def fake_urlopen(_request, timeout):
            timeouts.append(timeout)
            return FakeResponse(OK_PAGE)

        with mock.patch.object(runner.urllib.request, "urlopen", side_effect=fake_urlopen):
            client.get_paginated("event_definitions/")
        self.assertEqual(timeouts, [10.0])

    def test_expired_deadline_sends_no_request(self):
        client, sleeps = self.make_client(deadline=10.0, clock_start=11.0)
        with self.urlopen_sequence() as urlopen:
            with self.assertRaises(runner.TransientPostHogError) as ctx:
                client.get_paginated("event_definitions/")
        self.assertTrue(ctx.exception.stop_sampling)
        self.assertFalse(ctx.exception.request_sent)
        self.assertEqual(urlopen.call_count, 0)
        self.assertEqual(sleeps, [])

    def test_read_failures_reopen_the_request(self):
        for read_exc in (TimeoutError("The read operation timed out"), http.client.IncompleteRead(b"")):
            with self.subTest(error=type(read_exc).__name__):
                client, sleeps = self.make_client()
                with self.urlopen_sequence(FlakyResponse(read_exc), FakeResponse(OK_PAGE)) as urlopen:
                    rows = client.get_paginated("event_definitions/")
                self.assertEqual(rows, [{"name": "ok"}])
                self.assertEqual(urlopen.call_count, 2)
                self.assertEqual(sleeps, [2])

    def test_error_body_read_failure_preserves_status_and_closes(self):
        client, _sleeps = self.make_client(max_attempts=1)
        error, fp = make_http_error(503, read_exc=TimeoutError("body read timed out"))
        with self.urlopen_sequence(error):
            with self.assertRaises(runner.TransientPostHogError) as ctx:
                client.get_paginated("event_definitions/")
        self.assertIn("HTTP 503", str(ctx.exception))
        self.assertTrue(fp.closed)

        client, sleeps = self.make_client()
        error, fp = make_http_error(503, read_exc=TimeoutError("body read timed out"))
        with self.urlopen_sequence(error, FakeResponse(OK_PAGE)):
            self.assertEqual(client.get_paginated("event_definitions/"), [{"name": "ok"}])
        self.assertEqual(sleeps, [2])
        self.assertTrue(fp.closed)

    def test_error_body_preview_is_bounded(self):
        client, _sleeps = self.make_client(max_attempts=1)
        error, fp = make_http_error(503, body=b"x" * 100_000)
        with self.urlopen_sequence(error):
            with self.assertRaises(runner.TransientPostHogError) as ctx:
                client.get_paginated("event_definitions/")
        self.assertEqual(fp.read_sizes, [runner.ERROR_PREVIEW_BYTES])
        self.assertEqual(runner.ERROR_PREVIEW_BYTES, 2048)
        self.assertLess(len(str(ctx.exception)), 600)

    def test_gives_up_after_max_attempts_without_final_sleep(self):
        client, sleeps = self.make_client()
        errors = [make_http_error(503)[0] for _ in range(runner.MAX_ATTEMPTS)]
        with self.urlopen_sequence(*errors) as urlopen:
            with self.assertRaises(runner.TransientPostHogError) as ctx:
                client.get_paginated("event_definitions/")
        self.assertFalse(ctx.exception.stop_sampling)
        self.assertEqual(ctx.exception.reason, "retries exhausted")
        self.assertIn("HTTP 503", str(ctx.exception))
        self.assertEqual(urlopen.call_count, runner.MAX_ATTEMPTS)
        self.assertEqual(sleeps, [2, 4, 8])

    def test_query_requires_results_list(self):
        client, _sleeps = self.make_client()
        with self.urlopen_sequence(FakeResponse({"results": []})):
            self.assertEqual(client.query("select 1", "t")["results"], [])
        for payload in ({}, None, {"results": None}, {"error": "x"}, {"results": {"a": 1}}):
            with self.subTest(payload=payload):
                with self.urlopen_sequence(FakeResponse(payload)):
                    with self.assertRaisesRegex(runner.AutomationError, "missing results list") as ctx:
                        client.query("select 1", "t")
                self.assertNotIsInstance(ctx.exception, runner.TransientPostHogError)

    def test_paginated_requires_results_list(self):
        client, _sleeps = self.make_client()
        with self.urlopen_sequence(FakeResponse({"results": None, "next": None})):
            with self.assertRaisesRegex(runner.AutomationError, "missing results list"):
                client.get_paginated("event_definitions/")


# ---------------------------------------------------------------------------
# validate_product sampling isolation
# ---------------------------------------------------------------------------


def make_event(name, props=()):
    return runner.RuntimeEvent(
        name=name,
        area="Area",
        event_type="View",
        source="Backend",
        properties=[runner.PropertySpec(p) for p in props],
        inline_enums={},
        group="",
        status="Live",
        section="Section",
    )


OK_ROWS = [{"properties": {"action": "click"}}]


def transient(stop=False, reason="retries exhausted", request_sent=True):
    return runner.TransientPostHogError(
        "PostHog API returned HTTP 503: busy", stop_sampling=stop, reason=reason, request_sent=request_sent
    )


class ValidateProductSamplingTests(unittest.TestCase):
    def run_product(self, events, outcomes):
        """outcomes: event name -> rows list or exception instance."""
        catalog = {event.name: event for event in events}
        fake_validator = types.SimpleNamespace(
            product_paths=lambda _product: types.SimpleNamespace(
                catalog_path=Path("catalog.md"),
                schema_path=Path("schema.md"),
                shared_event_types_path=Path("types.md"),
                config=types.SimpleNamespace(allow_empty_catalog=False),
            ),
            parse_catalog=lambda _path: ({}, {}, []),
            parse_schema=lambda *_args: ({}, {}, {}, {}, [], {}),
        )
        config = runner.ProductConfig("acme", "https://us.posthog.com", "123", "POSTHOG_TEST_KEY")
        args = types.SimpleNamespace(window_days=7, sample_limit=20)
        now = datetime(2026, 11, 16, tzinfo=timezone.utc)
        definitions = {name: {"last_seen_at": "2026-11-15T00:00:00Z"} for name in catalog}

        def fake_query(_client, name, _window, _limit):
            outcome = outcomes[name]
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

        query = mock.Mock(side_effect=fake_query)
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.dict(os.environ, {"POSTHOG_TEST_KEY": "secret"}))
            stack.enter_context(mock.patch.object(runner, "parse_runtime_catalog", return_value=catalog))
            stack.enter_context(mock.patch.object(runner, "parse_removed_events", return_value=set()))
            stack.enter_context(mock.patch.object(runner, "event_definitions_by_name", return_value=definitions))
            stack.enter_context(
                mock.patch.object(runner, "property_definition_names", return_value=runner.catalog_property_names(catalog))
            )
            stack.enter_context(mock.patch.object(runner, "query_event_samples", query))
            stack.enter_context(mock.patch.object(runner, "PostHogClient"))
            summary = runner.validate_product("acme", fake_validator, config, args, now)
        return summary, query

    def rule_ids(self, findings):
        return [finding.rule_id for finding in findings]

    def test_isolated_transient_failure_becomes_warning_and_keeps_findings(self):
        events = [make_event("E1", ["action"]), make_event("E2"), make_event("E3")]
        summary, query = self.run_product(
            events,
            {"E1": [{"properties": {}}], "E2": transient(), "E3": OK_ROWS},
        )
        self.assertEqual(query.call_count, 3)
        self.assertEqual(summary.fresh_event_count, 3)
        self.assertEqual(summary.sampled_event_count, 2)
        self.assertEqual(summary.sample_failed_count, 1)
        self.assertEqual(summary.sample_unattempted_count, 0)
        self.assertFalse(summary.sampling_incomplete)
        self.assertIn("sample_query_failed", self.rule_ids(summary.warnings))
        self.assertIn("property_presence", self.rule_ids(summary.errors))
        self.assertEqual(runner.product_status(summary), "Needs Attention")

    def test_permanent_sample_failure_propagates(self):
        events = [make_event("E1"), make_event("E2")]
        with self.assertRaisesRegex(runner.AutomationError, "HTTP 403"):
            self.run_product(events, {"E1": runner.AutomationError("PostHog API returned HTTP 403: no"), "E2": OK_ROWS})

    def test_cumulative_failure_limit_with_interleaved_successes(self):
        names = [f"E{i}" for i in range(1, 10)]
        outcomes = {name: (transient() if i % 2 == 0 else OK_ROWS) for i, name in enumerate(names)}
        summary, query = self.run_product([make_event(n) for n in names], outcomes)
        self.assertEqual(query.call_count, 9)
        self.assertEqual(summary.sample_failed_count, 5)
        self.assertEqual(summary.sample_unattempted_count, 0)
        self.assertTrue(summary.sampling_incomplete)
        self.assertIn("failure limit", summary.sampling_stop_reason)
        self.assertEqual(runner.product_status(summary), "Sampling Incomplete")

    def test_failure_limit_stops_remaining_queries(self):
        names = [f"E{i}" for i in range(1, 9)]
        summary, query = self.run_product([make_event(n) for n in names], {n: transient() for n in names})
        self.assertEqual(query.call_count, 5)
        self.assertEqual(summary.sample_failed_count, 5)
        self.assertEqual(summary.sample_unattempted_count, 3)
        self.assertTrue(summary.sampling_incomplete)
        self.assertEqual(self.rule_ids(summary.warnings).count("sampling_stopped"), 1)

    def test_all_attempted_failed_under_limit_is_incomplete(self):
        summary, _query = self.run_product(
            [make_event("E1"), make_event("E2")], {"E1": transient(), "E2": transient()}
        )
        self.assertEqual(summary.sample_failed_count, 2)
        self.assertEqual(summary.sampling_stop_reason, "")
        self.assertTrue(summary.sampling_incomplete)

    def test_empty_result_counts_as_attempted_success(self):
        summary, _query = self.run_product([make_event("E1"), make_event("E2")], {"E1": [], "E2": transient()})
        self.assertIn("sample_mismatch", self.rule_ids(summary.warnings))
        self.assertEqual(summary.sample_failed_count, 1)
        self.assertFalse(summary.sampling_incomplete)

    def test_stop_sampling_sends_no_further_queries(self):
        summary, query = self.run_product(
            [make_event("E1"), make_event("E2")],
            {"E1": transient(stop=True, reason="PostHog cooldown not honoured"), "E2": OK_ROWS},
        )
        self.assertEqual(query.call_count, 1)
        self.assertEqual(summary.sample_failed_count, 1)
        self.assertEqual(summary.sample_unattempted_count, 1)
        self.assertEqual(summary.sampling_stop_reason, "PostHog cooldown not honoured")
        self.assertTrue(summary.sampling_incomplete)

    def test_budget_exhausted_before_request_counts_as_unattempted(self):
        summary, query = self.run_product(
            [make_event("E1"), make_event("E2"), make_event("E3")],
            {
                "E1": OK_ROWS,
                "E2": transient(stop=True, reason="time budget exhausted", request_sent=False),
                "E3": OK_ROWS,
            },
        )
        self.assertEqual(query.call_count, 2)
        self.assertEqual(summary.sample_failed_count, 0)
        self.assertEqual(summary.sample_unattempted_count, 2)
        self.assertTrue(summary.sampling_incomplete)
        self.assertIn("1/3 fresh events sampled", runner.sampling_coverage_text(summary))


# ---------------------------------------------------------------------------
# Status, exit code, Slack payload and telemetry
# ---------------------------------------------------------------------------


class ReportingTests(unittest.TestCase):
    def run_main(self, outcomes):
        """outcomes: product -> ProductRuntimeSummary or exception."""

        def fake_validate(product, *_args, **_kwargs):
            outcome = outcomes[product]
            if isinstance(outcome, BaseException):
                raise outcome
            return outcome

        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.object(runner, "load_env_file"))
            stack.enter_context(mock.patch.object(runner, "load_validator_module", return_value=object()))
            stack.enter_context(mock.patch.object(runner, "discover_products", return_value=list(outcomes)))
            stack.enter_context(mock.patch.object(runner, "load_posthog_config", return_value={}))
            stack.enter_context(mock.patch.object(runner, "validate_product", side_effect=fake_validate))
            stack.enter_context(mock.patch.object(runner, "write_github_step_summary"))
            stack.enter_context(contextlib.redirect_stdout(stdout))
            stack.enter_context(contextlib.redirect_stderr(stderr))
            code = runner.main(["--dry-run"])
        return code, json.loads(stdout.getvalue()), stderr.getvalue()

    def incomplete_summary(self):
        summary = runner.ProductRuntimeSummary(
            product="acme",
            expected_event_count=10,
            fresh_event_count=8,
            sampled_event_count=3,
            sample_failed_count=5,
            sampling_stop_reason="failure limit of 5 reached",
            sampling_incomplete=True,
        )
        runner.add_finding(summary, "warning", "sample_query_failed", "Runtime sample query failed", '"E1" failed')
        return summary

    def test_transient_exception_is_posthog_unavailable(self):
        code, payload, stderr = self.run_main({"acme": runner.TransientPostHogError("HTTP 503 busy")})
        self.assertEqual(code, 1)
        self.assertIn("PostHog Unavailable", payload["text"])
        self.assertIn("error: acme: HTTP 503 busy", stderr)

    def test_permanent_exception_is_config_issue(self):
        code, payload, stderr = self.run_main({"acme": runner.AutomationError("HTTP 403 forbidden")})
        self.assertEqual(code, 1)
        self.assertIn("Config Issue", payload["text"])
        self.assertIn("error: acme: HTTP 403 forbidden", stderr)

    def test_config_issue_outranks_posthog_unavailable(self):
        code, payload, _stderr = self.run_main(
            {"acme": runner.TransientPostHogError("busy"), "blank": runner.AutomationError("bad key")}
        )
        self.assertEqual(code, 1)
        self.assertTrue(payload["text"].startswith("PostHog Live Events Check - Config Issue"))
        self.assertIn("acme: PostHog Unavailable", payload["text"])
        self.assertIn("blank: Config Issue", payload["text"])

    def test_sampling_incomplete_fails_job_with_coverage(self):
        code, payload, stderr = self.run_main({"acme": self.incomplete_summary()})
        self.assertEqual(code, 1)
        self.assertIn("Sampling Incomplete", payload["text"])
        encoded = json.dumps(payload)
        self.assertIn("Acme sampling:", encoded)
        self.assertIn("3/8 fresh events sampled; 5 failed after retries; 0 not attempted", encoded)
        self.assertIn("error: acme: sampling incomplete", stderr)

    def test_isolated_failure_only_exits_zero_with_coverage(self):
        summary = runner.ProductRuntimeSummary(
            product="acme", expected_event_count=3, fresh_event_count=3, sampled_event_count=2, sample_failed_count=1
        )
        runner.add_finding(summary, "warning", "sample_query_failed", "Runtime sample query failed", '"E2" failed')
        code, payload, stderr = self.run_main({"acme": summary})
        self.assertEqual(code, 0)
        self.assertIn("Warnings Only", payload["text"])
        self.assertIn("2/3 fresh events sampled", json.dumps(payload))
        self.assertEqual(stderr, "")

    def test_status_precedence_across_renderers(self):
        unavailable = runner.automation_summary("acme", "busy", transient=True)
        config = runner.automation_summary("acme", "bad key")
        incomplete = self.incomplete_summary()
        self.assertEqual(unavailable.exit_code, 1)
        self.assertEqual(config.exit_code, 2)
        self.assertEqual(runner.product_status(unavailable), "PostHog Unavailable")
        self.assertEqual(runner.product_status(config), "Config Issue")
        self.assertEqual(runner.product_status(incomplete), "Sampling Incomplete")
        self.assertEqual(runner.overall_status([incomplete, unavailable]), "PostHog Unavailable")
        self.assertEqual(runner.overall_status([incomplete, unavailable, config]), "Config Issue")
        skipped = runner.ProductRuntimeSummary(product="blank", skipped=True, skip_reason="none")
        self.assertEqual(runner.overall_status([skipped]), "Clean")
        self.assertEqual(runner.product_status(skipped), "Skipped")

    def test_slack_sections_stay_under_limit_after_escaping(self):
        summary = runner.ProductRuntimeSummary(
            product="acme", fresh_event_count=5, sampled_event_count=1, sample_failed_count=4
        )
        nasty = "<&>" * 700
        for rule in ("r1", "r2", "r3"):
            for _ in range(3):
                runner.add_finding(summary, "error", rule, f"Rule {rule} <&>", nasty)
                runner.add_finding(summary, "warning", rule, f"Rule {rule} <&>", nasty)
        blocks = runner.build_blocks([summary])
        sections = [block for block in blocks if block["type"] == "section"]
        for block in sections:
            self.assertLessEqual(len(block["text"]["text"]), 3000)
        self.assertTrue(any(block["text"]["text"].startswith("*Acme sampling:*") for block in sections))
        findings_section = next(b for b in sections if b["text"]["text"].startswith("*Acme*"))
        self.assertNotRegex(findings_section["text"]["text"], r"&[a-z]{0,3}\.\.\.")

    def test_cap_section_text(self):
        self.assertEqual(runner.cap_section_text("short"), "short")
        capped = runner.cap_section_text("&amp;" * 1000)
        self.assertLessEqual(len(capped), runner.MAX_SECTION_CHARS)
        self.assertIn("truncated", capped)

    def test_block_count_bounded_with_many_products(self):
        summaries = []
        for i in range(40):
            summary = runner.ProductRuntimeSummary(
                product=f"p{i}", fresh_event_count=2, sampled_event_count=1, sample_failed_count=1
            )
            runner.add_finding(summary, "warning", "sample_query_failed", "Runtime sample query failed", "x")
            summaries.append(summary)
        blocks = runner.build_blocks(summaries)
        self.assertLessEqual(len(blocks), runner.MAX_BLOCKS)
        self.assertEqual(blocks[-1]["type"], "context")
        self.assertIn("Additional products omitted", json.dumps(blocks))

    def test_step_summary_includes_coverage(self):
        text = runner.github_step_summary([self.incomplete_summary()])
        self.assertIn("**Status:** Sampling Incomplete", text)
        self.assertIn("**Sampling:** 3/8 fresh events sampled", text)


class ProductNeutralBehaviourTests(unittest.TestCase):
    def event(self, group="", event_type="Success", source="Backend"):
        return runner.RuntimeEvent(
            name="Project Create Succeeded",
            area="Project",
            event_type=event_type,
            source=source,
            properties=[runner.PropertySpec("plan")],
            inline_enums={},
            group=group,
            status="Live",
            section="Project Events",
        )

    def test_group_requirement_comes_from_product_config(self):
        rules = [{"group": "project", "property": "project_id"}]
        grouped = self.event(group="project")
        self.assertEqual(runner.required_property_names({}, grouped), {"plan"})
        self.assertEqual(runner.required_property_names({}, grouped, rules), {"plan", "project_id"})
        self.assertEqual(runner.required_property_names({}, self.event(), rules), {"plan"})
        self.assertEqual(runner.required_property_names({}, self.event(group="team"), rules), {"plan"})

    def test_no_group_is_required_without_config(self):
        self.assertEqual(runner.schema_required_properties({}, self.event(group="job")), set())

    def test_group_rule_reaches_sample_validation(self):
        summary = runner.ProductRuntimeSummary(product="acme")
        runner.validate_samples(
            summary,
            self.event(group="project"),
            [{"properties": {"plan": "pro"}}],
            {},
            {},
            [{"group": "project", "property": "project_id"}],
        )
        messages = [finding.message for finding in summary.errors]
        self.assertTrue(any("`project_id`" in message for message in messages))

    def test_standard_property_phrases(self):
        schema = {
            "current_page_context": {"when": "All frontend events"},
            "component": {"when": "All interaction events"},
            "action": {"when": "All `user_action` events"},
        }
        click = self.event(event_type="Interaction", source="Frontend")
        self.assertEqual(
            runner.schema_required_properties(schema, click),
            {"current_page_context", "component", "action"},
        )
        self.assertEqual(runner.schema_required_properties(schema, self.event()), set())

    def test_env_file_fills_gaps_without_overriding(self):
        with tempfile.TemporaryDirectory() as tmp:
            env_path = Path(tmp) / ".env"
            env_path.write_text(
                "# comment\n"
                "POSTHOG_TEST_FROM_FILE='from-file'\n"
                "POSTHOG_TEST_ALREADY_SET=from-file\n"
                "POSTHOG_TEST_EMPTY=\n"
                "not a setting\n"
            )
            with mock.patch.dict(os.environ, {"POSTHOG_TEST_ALREADY_SET": "from-env"}):
                os.environ.pop("POSTHOG_TEST_FROM_FILE", None)
                os.environ.pop("POSTHOG_TEST_EMPTY", None)
                runner.load_env_file(env_path)
                self.assertEqual(os.environ["POSTHOG_TEST_FROM_FILE"], "from-file")
                self.assertEqual(os.environ["POSTHOG_TEST_ALREADY_SET"], "from-env")
                self.assertNotIn("POSTHOG_TEST_EMPTY", os.environ)
            runner.load_env_file(Path(tmp) / "missing.env")


class MainEntryTests(unittest.TestCase):
    def run_main(self, argv, products, webhook=None):
        clean = {product: runner.ProductRuntimeSummary(product=product, skipped=True, skip_reason="skipped") for product in products}
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(mock.patch.dict(os.environ, {}))
            os.environ.pop("SLACK_WEBHOOK_URL", None)
            if webhook:
                os.environ["SLACK_WEBHOOK_URL"] = webhook
            stack.enter_context(mock.patch.object(runner, "load_env_file"))
            stack.enter_context(mock.patch.object(runner, "load_validator_module", return_value=object()))
            stack.enter_context(mock.patch.object(runner, "discover_products", return_value=list(products)))
            stack.enter_context(mock.patch.object(runner, "load_posthog_config", return_value={}))
            validate = stack.enter_context(
                mock.patch.object(runner, "validate_product", side_effect=lambda product, *_a, **_k: clean[product])
            )
            stack.enter_context(mock.patch.object(runner, "write_github_step_summary"))
            post = stack.enter_context(mock.patch.object(runner, "post_to_slack"))
            stack.enter_context(contextlib.redirect_stdout(stdout))
            stack.enter_context(contextlib.redirect_stderr(stderr))
            code = runner.main(argv)
        return code, stdout.getvalue(), validate, post

    def test_no_products_is_a_clean_exit(self):
        code, out, validate, post = self.run_main([], [])
        self.assertEqual(code, 0)
        self.assertIn("No products found", out)
        validate.assert_not_called()
        post.assert_not_called()

    def test_without_webhook_findings_are_printed_instead_of_posted(self):
        code, out, _validate, post = self.run_main([], ["acme"])
        self.assertEqual(code, 0)
        self.assertIn("## PostHog Live Events Check", out)
        self.assertIn("**Status:** Skipped", out)
        post.assert_not_called()

    def test_with_webhook_digest_is_posted(self):
        code, _out, _validate, post = self.run_main([], ["acme"], webhook="https://hooks.example.test/x")
        self.assertEqual(code, 0)
        post.assert_called_once()

    def test_no_slack_flag_prints_even_when_a_webhook_is_set(self):
        code, out, _validate, post = self.run_main(
            ["--no-slack"], ["acme"], webhook="https://hooks.example.test/x"
        )
        self.assertEqual(code, 0)
        self.assertIn("## PostHog Live Events Check", out)
        post.assert_not_called()

    def test_product_filter_limits_the_run(self):
        code, _out, validate, _post = self.run_main(["--product", "blank"], ["acme", "blank"])
        self.assertEqual(code, 0)
        self.assertEqual([call.args[0] for call in validate.call_args_list], ["blank"])

    def test_unknown_product_filter_is_an_error(self):
        with self.assertRaisesRegex(runner.AutomationError, "Unknown product"):
            self.run_main(["--product", "nope"], ["acme"])


class ShippedConfigTests(unittest.TestCase):
    def test_shipped_config_has_no_products(self):
        self.assertEqual(runner.load_posthog_config(runner.DEFAULT_CONFIG_PATH), {})


if __name__ == "__main__":
    unittest.main()
