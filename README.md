# Product Analytics OS — Product Analytics Operating System Template

An open-source repository template for running your product's analytics with AI agents. Decide what to track, hand a tracking plan to whoever writes the code, check what was actually built, and keep an event catalog that stays true to production.

It is built for someone starting from zero: no existing tracking, and no analytics account needed to begin.

## What This Is

Product Analytics OS gives you a workspace with four parts:

1. **Naming rules** — one way to name events and properties, in [`docs/shared/naming-and-event-types.md`](./docs/shared/naming-and-event-types.md).
2. **Tracking plans** — one per feature. A plan says what to track and why, and it is also the handoff: the same file goes to the engineer or coding agent who implements it.
3. **Event catalog and schema** — the source of truth for every event and property your product sends. It changes only when a tracking plan is merged.
4. **Checks** — a validator that works offline and catches naming and consistency problems, and a live events check that compares the catalog with the events arriving in PostHog.

The core is vendor-neutral. PostHog is the first supported platform.

## Prerequisites

- Claude Code, or another coding agent that reads `AGENTS.md`.
- Python 3.9 or newer. The scripts use only the standard library, so there is nothing to install.
- A PostHog project, only when you reach the live events check.

## Quickstart

```bash
git clone <your-copy-url> product-analytics
cd product-analytics
```

Open the repository in Claude Code and run:

**`/setup-analytics-os`** — Starts from your product, not from a tool. It reads your product's website or description, drafts a one-page product context for you to confirm, creates the empty event schema and catalog, then writes a first tracking plan of 6 to 10 events covering sign-up, activation, the core action, and returning use. It validates the plan and tells you how to hand it over. It never asks for analytics credentials.

## The Loop

Every feature follows the same loop:

```
/create-tracking-plan ─▶ implement in your product ─▶ /absorb-implementation ─▶ review ─▶ /merge-tracking-plan ─▶ /check-live-events
```

1. **`/create-tracking-plan`** — Writes a tracking plan for a feature: events, properties, triggers, funnels, and the metrics each event supports. Checks it against the naming rules and the existing catalog.
2. **Implement** — Give the plan file to whoever writes the tracking code. This happens in your product's repository, not here.
3. **`/absorb-implementation`** — Takes the implementer's report-back and updates the plan to match what was actually built. Differences that break the naming rules go back as code fixes.
4. **Review** — Read the plan and say it is reviewed. You are the reviewer.
5. **`/merge-tracking-plan`** — Adds the plan's events and properties to the catalog and schema, archives the plan, and validates the result. It runs only when you ask.
6. **`/check-live-events`** — Once events are in production, compares the catalog with recent PostHog data and reports what drifted.

## The Plan Is the Handoff

A tracking plan is written to be handed over as one file. Its **Implementation** section holds the rules for the implementer, the platform notes, and acceptance scenarios: each one a user action and the exact events it must produce. Its **Report-Back** section is filled in by the implementer and comes back to this repository.

The implementer never needs access to this repository. Everything required is in the plan.

## Commands Reference

Run inside Claude Code (`/<command-name>`). The operating rules for agents are in [`AGENTS.md`](./AGENTS.md).

| Command | What it does |
|---------|--------------|
| `/setup-analytics-os` | Product-first setup: product context, empty schema and catalog, and a first tracking plan |
| `/create-tracking-plan` | Write and validate a tracking plan for a feature |
| `/validate-analytics` | Run the validator on a product's docs or on one tracking plan |
| `/absorb-implementation` | Update a plan from the implementer's report-back and re-validate it |
| `/merge-tracking-plan` | Merge a reviewed plan into the catalog and schema, then archive it |
| `/check-live-events` | Compare the catalog with the events arriving in PostHog |

With one product in the repository, commands use it automatically. With several, pass `--product NAME`.

## Checks

**The validator** runs offline:

```bash
python3 scripts/validate-analytics-docs.py --product my-product                    # catalog and schema
python3 scripts/validate-analytics-docs.py --product my-product path/to/plan.md    # one tracking plan
```

It checks naming, event types, result events, object and property coverage, duplicates, and that the catalog, schema, and Property Dictionary agree with each other. Warnings are never suppressed for you; you choose which ones to accept as Known Warnings.

**The live events check** needs PostHog access:

```bash
python3 scripts/run-posthog-catalog-validation.py --product my-product
```

It finds catalogued events that never arrive, events firing that are not catalogued, missing property keys, and values that do not match the declared type or allowed values. Setup is in [`platforms/posthog/live-events-check.md`](./platforms/posthog/live-events-check.md).

**GitHub Actions** run both for you:

- `analytics-docs-check.yml` runs the tests and the validator for every product on pushes to `main`, on pull requests, and once a day.
- `posthog-live-events-check.yml` runs the live events check once a day.

The docs check needs no setup beyond Actions being enabled. The live events check needs one secret, your PostHog key: `/check-live-events` offers to set up the daily run and walks you through it, and the steps are also in [`platforms/posthog/live-events-check.md`](./platforms/posthog/live-events-check.md#run-it-daily-on-github). If you forked this repository, GitHub keeps workflows off until you enable them on the Actions tab.

Both post a digest to Slack when a `SLACK_WEBHOOK_URL` secret is set. Both pass on a fresh copy of the repository, before any product or PostHog project exists.

## Repository Structure

```
├── AGENTS.md                    # Operating rules for AI agents working in this repo
├── docs/
│   ├── shared/
│   │   └── naming-and-event-types.md   # Naming rules and the event-type enum
│   └── <product>/               # Created by /setup-analytics-os
│       ├── event-schema.md      # Standard objects, person properties, validator config
│       └── event-catalog.md     # Every event and property the product sends
│
├── context/
│   └── <product>/               # What the product does and which decisions need data
│
├── tracking-plans/
│   └── <product>/
│       ├── INDEX.md             # Every plan and its status
│       └── archived/            # Merged plans
│
├── templates/
│   ├── tracking-plan.md         # The plan, including its Implementation and Report-Back sections
│   └── product/                 # Blank schema, catalog, and index for a new product
│
├── platforms/
│   └── posthog/                 # How a plan maps onto PostHog, and the live events check setup
│
├── scripts/                     # Validator, docs check, and live events check (standard library only)
├── tests/                       # Unit tests for the scripts
├── config/
│   └── posthog-projects.json    # Which PostHog project each product uses
├── logs/
│   └── <product>/               # Validator run history and Known Warnings
├── .github/workflows/           # Docs check and daily live events check
└── .claude/commands/            # The slash commands
```

## Using Another Analytics Platform

Naming rules, tracking plans, the catalog, and the validator do not depend on PostHog. To use another platform, add `platforms/<platform>/implementation.md` with a "Platform notes" block, and set `analytics_platform` in your product's schema. The live events check is PostHog-only today.

## Development

```bash
python3 -m unittest discover -s tests -t .
```

Tests run in a temporary workspace and never touch your product docs. Read [`scripts/AGENTS.md`](./scripts/AGENTS.md) before changing a script.

## Learn More

- [`AGENTS.md`](./AGENTS.md) — Lifecycle, gates, and merge rules.
- [`docs/shared/naming-and-event-types.md`](./docs/shared/naming-and-event-types.md) — The naming rules.
- [`templates/tracking-plan.md`](./templates/tracking-plan.md) — What a tracking plan contains.
- [`platforms/posthog/implementation.md`](./platforms/posthog/implementation.md) — How a plan maps onto PostHog.
- [`platforms/posthog/live-events-check.md`](./platforms/posthog/live-events-check.md) — Setting up and reading the live events check.
- [`scripts/AGENTS.md`](./scripts/AGENTS.md) — Validator rules, product config keys, and tests.

## License

MIT. See [`LICENSE`](./LICENSE).
