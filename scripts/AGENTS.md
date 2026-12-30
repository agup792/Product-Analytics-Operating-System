# Scripts Agent Guide

Read root `AGENTS.md` first. This file owns validator implementation notes, rule-number maintenance, product config keys, and automation blast radius for `scripts/`.

All scripts use the Python standard library only. Do not add third-party dependencies.

## Script Map

- `validate-analytics-docs.py` - product catalog, tracking-plan, and removal-safety validator. Works offline.
- `run-daily-validation.py` - runs the validator for every product and reports the result. Used by the docs check workflow.
- `run-posthog-catalog-validation.py` - the live events check: compares each product's catalog with recent PostHog data.
- `config/posthog-projects.json` - product-to-PostHog project mapping used by the live events check.

## Rule Maintenance

- Catalog rule names live in `RULE_NAMES` in `validate-analytics-docs.py`.
- Tracking-plan rule names live in `TP_RULE_NAMES` in `validate-analytics-docs.py`.
- Rule counts are derived from those maps at runtime. Do not hardcode counts in Markdown.
- When adding, removing, or renumbering rules, update the relevant rule map, validator execution list, JSON summary behavior if needed, and tests that assert rule IDs or summary shape.
- Keep rule IDs stable unless the behavior itself is being intentionally migrated; docs and Known Warnings may refer to those IDs.

## Product Config

Each product configures the validator in the frontmatter of `docs/<product>/event-schema.md`. Unknown fields inside a rule are an error.

- `analytics_platform` - the platform folder under `platforms/` that this product uses.
- `allow_empty_catalog: true` - lets a product with no events pass validation. Remove it once the first events are merged.
- `group_property_rules` - a list of `group`, `property`, and optionally `catalog_warning_types` and `tracking_plan_severity`. Every event whose Group is `group` must carry `property`. `catalog_warning_types` lists event Types for which a miss is only a warning in catalog validation. `tracking_plan_severity: warning` makes a miss a warning in tracking-plan validation. The live events check requires the property on every event in the group.
- `area_property_rules` - a list of `area_contains`, `property`, and optionally `severity`. Every event whose Area contains the text must carry `property`. `severity: warning` downgrades the finding.
- `persona_rules` - a list of `section_contains`, `property`, and optionally `applies_if_in_schema`. Every event in a catalog section whose heading contains the text must carry `property`. With `applies_if_in_schema: true` the rule only applies when the property is listed under Standard Event Properties. Events named after `except` in that property's "When to Include" cell are exempt.

The live events check also reads the "When to Include" cell of Standard Event Properties. `All frontend events` requires the property on events whose Source contains Frontend. `All interaction events` requires it on events of Type Interaction.

## Test Pairing

- `tests/test_validate_analytics_docs.py` covers validator parsing, CLI behavior, summaries, product config, and removal-safety behavior.
- `tests/test_object_action.py` covers Object-Action parsing, event types, result terminals, and tracking-plan extraction helpers.
- `tests/test_run_daily_validation.py` covers the docs check: Slack payloads, exit codes, and running without Slack.
- `tests/test_run_posthog_catalog_validation.py` covers the live events check: runtime validation, API and error handling, product filtering, and reporting.
- `tests/support.py` builds the throwaway workspace the CLI tests run in. `tests/fixtures/acme/` is a small valid product used only by tests.

Run the suite with `python3 -m unittest discover -s tests -t .`. Tests never read or write the repository's own `docs/` or `logs/`; keep it that way by using `support.build_workspace()` for anything that runs a script.

## Automation Blast Radius

- `.github/workflows/analytics-docs-check.yml` runs the unit tests and `python3 scripts/run-daily-validation.py --fail-on-errors` on pushes to `main`, on pull requests, daily, and on manual dispatch.
- `.github/workflows/posthog-live-events-check.yml` runs `python3 scripts/run-posthog-catalog-validation.py` daily and on manual dispatch.
- Both scripts post a Slack digest when `SLACK_WEBHOOK_URL` is set. Without it they print the findings and write the GitHub run summary.
- Both scripts exit cleanly when no product exists yet, so a fresh copy of the repository does not fail its checks.
- The live events check depends on `config/posthog-projects.json` and the API-key environment variable each product names there. A product with no `project_id` is skipped with a warning.

## Log Hazard

`validate-analytics-docs.py` writes run history to `logs/<product>/conflicts-log.md`. Manual validation creates tracked log diffs. Do not include unrelated `logs/` churn in script or context changes unless the task owns those log updates.
