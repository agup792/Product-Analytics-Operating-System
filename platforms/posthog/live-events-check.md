# PostHog: Live Events Check

The live events check compares each product's event catalog with the events actually arriving in PostHog. It is how you find out that tracking has drifted from the plan: an event was renamed in code, a property stopped being sent, or something is firing that nobody catalogued.

It only reads from PostHog. Set it up once events are in production and marked `Live` in the catalog. Before that there is nothing to compare.

Run it from Claude Code with `/check-live-events`, or directly:

```bash
python3 scripts/run-posthog-catalog-validation.py --product my-product --no-slack
```

## What It Checks

For every catalog event with Status `Live`:

- The event exists in PostHog. A missing event is an error, with near-matching names listed when there are any.
- The event fired within the window, 7 days by default. A stale event is a warning.
- Up to 20 recent occurrences are sampled. Every required property key must be present, and values must match the type and allowed values in the Property Dictionary. Misses are errors.

Across the whole project:

- An event that is firing but is not in the catalog is a warning. PostHog's own `$` events are ignored.
- An event listed under Removed Events that is still firing is a warning.
- An event marked `Dev` that is firing is a warning.
- A catalog property PostHog has never seen is a warning.

Which properties are required comes from the catalog and schema: every property in the event's Properties cell without an `(optional)` or scope qualifier, the Standard Event Properties whose "When to Include" matches, and the product's `group_property_rules`. See `scripts/AGENTS.md` for the config keys.

## Setup

### 1. Map the product to a PostHog project

Add a row to `config/posthog-projects.json`:

```json
{
  "products": [
    {
      "product": "my-product",
      "host": "https://us.posthog.com",
      "project_id": "12345",
      "api_key_env": "POSTHOG_PERSONAL_API_KEY"
    }
  ]
}
```

- `product` is the folder name under `docs/`.
- `host` is `https://us.posthog.com`, `https://eu.posthog.com`, or the address of a self-hosted instance.
- `project_id` is the numeric ID of the production project. It is not a secret.
- `api_key_env` is the name of the environment variable that holds the key. Use a different name per product when products need different keys.

A product with no row, or with an empty `project_id`, is skipped with a warning.

### 2. Create a personal API key

In PostHog, create a personal API key that can read event definitions, property definitions, and queries for that project (scopes `event_definition:read`, `property_definition:read`, and `query:read`). The check never writes, so grant nothing else.

### 3. Make the key available

- **Locally:** copy `.env.example` to `.env` and fill in `POSTHOG_PERSONAL_API_KEY`. The script reads `.env` itself. `.env` is gitignored; never commit it.
- **GitHub Actions:** see "Run It Daily on GitHub" below.

### 4. Optional: Slack

Set `SLACK_WEBHOOK_URL`, locally or as a repository secret, to have the result posted to a Slack channel. Without it the script prints the findings and, in GitHub Actions, writes them to the run summary.

## Run It Daily on GitHub

The workflow `.github/workflows/posthog-live-events-check.yml` runs the check once a day and whenever you start it by hand. It needs the repository on GitHub and one secret. `/check-live-events` walks you through these steps.

1. **Put the repository on GitHub.** A private repository works. GitHub's runners must be able to reach the PostHog host in your config row. PostHog Cloud always is; a self-hosted instance on your own machine or a private network is not.
2. **Make sure Actions is on.** If you forked this repository, GitHub keeps every workflow off until you open the Actions tab and enable them. Scheduled workflows in a fork are off separately: enable `PostHog Live Events Check` on the same tab.
3. **Commit and push the config row** in `config/posthog-projects.json`. It holds no secret.
4. **Add the key as a secret.** In a terminal inside the repository, run `gh secret set POSTHOG_PERSONAL_API_KEY` and paste the key when asked. Or, on GitHub, go to Settings, then Secrets and variables, then Actions, then New repository secret. If your config uses another `api_key_env` name, use that name for the secret and add it to the workflow's `env` block.
5. **Optional: Slack.** Add `SLACK_WEBHOOK_URL` the same way.
6. **Run it once by hand.** Run `gh workflow run posthog-live-events-check.yml`, or press Run workflow on the Actions tab. The findings appear in the run's summary.
7. **Change the time** by editing the `cron` line in the workflow. It is in UTC.

GitHub turns scheduled workflows off in a public repository after 60 days without activity. Turn it back on from the Actions tab.

The docs check, `.github/workflows/analytics-docs-check.yml`, needs no secrets. Once Actions is on, it runs on pushes to `main`, on pull requests, and once a day.

## Options

- `--product NAME` checks one product. Repeat it for several. The default is every product under `docs/`.
- `--window-days N` sets how far back "recent" reaches. Default 7.
- `--sample-limit N` sets how many occurrences are sampled per event. Default 20.
- `--no-slack` prints the findings even when a Slack webhook is set. Use it for runs you start by hand.
- `--dry-run` prints the Slack payload instead of posting.

## Reading the Result

Each product gets one status: Clean, Warnings Only, Needs Attention, Skipped, Sampling Incomplete, PostHog Unavailable, or Config Issue.

In the summary table, Expected is the number of `Live` catalog events. Sampled is how many of them had recent occurrences to inspect. An event that is missing or stale is not sampled, so its properties were not checked.

A misspelled event name appears twice: as a missing event with a near match, and as an uncataloged event. It is one code fix.

The script exits non-zero only when the check itself could not finish: a bad key, an unreachable PostHog, or sampling that stopped partway. Findings about your tracking are reported, not treated as a failed run, so the daily job stays green while it tells you what drifted.

`/check-live-events` explains each kind of finding and the usual fix.
