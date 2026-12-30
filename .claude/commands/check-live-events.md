Compare a product's event catalog with the events actually arriving in PostHog, and optionally set that up to run every day on GitHub.

Gates and policy: see `AGENTS.md`. Setup details: see `platforms/posthog/live-events-check.md`.

Syntax:

```text
/check-live-events [--product PRODUCT]
```

Resolve the product as `AGENTS.md` describes: use the only product when there is one, ask when there are several.

This check reads from PostHog. It never writes to PostHog. The only catalog edit it makes is moving a Status to `Live` after the user confirms a release.

---

## Step 1: Check Setup

If the catalog has no `Live` events yet, ask whether any of its `Dev` events have been released. Change the Status of the events the user names to `Live` and continue. If none are released, say there is nothing to compare yet, and stop.

Read `config/posthog-projects.json` and look for a row for this product with a `project_id`. If the row is missing, walk the user through "Setup" in `platforms/posthog/live-events-check.md`: ask for the PostHog host and the numeric ID of the production project, which are not secret, and add the row yourself. For the API key, tell the user to create it and put it in `.env` themselves. Never ask them to paste a key into the conversation.

Then check that the environment variable named in the row's `api_key_env` is set, in the environment or in a local `.env` file. Test only that it exists and is not empty, with a command that prints nothing from the file, such as `grep -q '^POSTHOG_PERSONAL_API_KEY=.' .env`. Never print or echo the value.

## Step 2: Run the Check

```bash
python3 scripts/run-posthog-catalog-validation.py --product PRODUCT --no-slack
```

`--no-slack` prints the findings here even when a Slack webhook is configured, so a run you start by hand posts nothing. Add `--window-days N` to change how far back it looks; the default is 7.

## Step 3: Report Results

Lead with the product's status, then the findings, errors before warnings. Explain each kind of finding in plain words and say what to do about it:

| Finding | Meaning | Usual fix |
|---|---|---|
| Event definition coverage | A `Live` catalog event has never reached PostHog | If a near match is listed, the code uses a different name: fix the code. Otherwise the event is not implemented or not released |
| Event freshness | A `Live` event has not fired within the window | Check whether the feature is unused or the tracking broke |
| Uncataloged PostHog event | An event is firing that the catalog does not list | Add it through a tracking plan, or remove it from the code |
| Removed event still firing | An event in the Removed Events table is still arriving | Remove the old call from the code |
| Dev event seen in production | An event marked `Dev` is arriving under its catalog name | If it was released, ask the user to confirm, then change its Status to `Live` |
| Required key presence | Sampled events are missing a required property | Fix the code to send the key, with `null` when there is no value |
| Declared type validation, Enum drift | Sampled values do not match the Property Dictionary | Fix the code, or update the dictionary through a tracking plan if the new value is intended |
| Property definition pre-filter | A catalog property is unknown to PostHog | Usually the property has never been sent |

- A misspelled or re-cased event name shows up twice: as a missing event with a near match, and as an uncataloged event. Report it once, as a code fix.
- In the summary table, Expected is the number of `Live` catalog events and Sampled is how many of them had recent occurrences to inspect. A missing or stale event is not sampled, so its properties were not checked.
- A `Skipped` status is not a failure. Report the reason the script gives.

If the script exits with an error instead of findings, report the message. `HTTP 401` or `403` means the key is wrong or lacks a read scope; a missing environment variable means the key is not in `.env`.

## Step 4: Offer Next Steps

- Code fixes go to whoever maintains the product's tracking code. Offer to write them up as a short list.
- Catalog changes go through a tracking plan. Do not edit the catalog to make a finding disappear.
- The one direct edit allowed is moving a Status forward after the user confirms it, as `AGENTS.md` describes. After changing a Status to `Live`, run the check again so that event is checked too.

## Step 5: Offer the Daily Run on GitHub

After a run that finished, ask once: "Want this to run every day on GitHub?" If the answer is no, stop here.

If yes, follow "Run It Daily on GitHub" in `platforms/posthog/live-events-check.md`. Do the parts you can, and hand the user the parts only they can do:

1. Check that this folder is a git repository with a GitHub remote (`git remote -v`) and that the `gh` CLI is installed and signed in (`gh auth status`). If any of these is missing, tell the user exactly what is missing and what to do, then stop. Do not create a repository, commit, or push unless the user asks.
2. Check that GitHub can reach the PostHog host in the config row. A host on this machine or on a private network works only locally: say so, and stop until the row holds an address GitHub's runners can reach.
3. Check that `config/posthog-projects.json` with this product's row is committed and pushed. If it is not, say so. Commit or push only when the user asks.
4. The secret is the user's step. Its name is the row's `api_key_env`. Ask them to run `gh secret set NAME` in their own terminal and paste the key when prompted. Never read the key from `.env`, never put a key on a command line, and never ask for it in the conversation.
5. Confirm the secret exists with `gh secret list`, which shows names only.
6. Mention that a `SLACK_WEBHOOK_URL` secret, set the same way, makes the daily run post its result to Slack. It is optional.
7. With the user's go-ahead, start a run with `gh workflow run posthog-live-events-check.yml`, wait for it to finish, and report its result from the run summary.
8. If GitHub reports the workflow as disabled, which is the default in a fork, tell the user to enable it on the repository's Actions tab.
