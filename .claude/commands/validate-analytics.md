Run the analytics validator on a product's docs or on one tracking plan.

Gates and policy: see `AGENTS.md`.

Syntax:

```text
/validate-analytics [--product PRODUCT] [tracking-plan]
```

Resolve the product as `AGENTS.md` describes: use the only product when there is one, ask when there are several.

## Step 1: Validate Arguments

- The optional positional argument is a tracking-plan path, basename, or file under `tracking-plans/<product>/`.
- With no tracking plan, validate the product's catalog and schema.

## Step 2: Run the Validator

Catalog mode:

```bash
python3 scripts/validate-analytics-docs.py --product PRODUCT
```

Tracking-plan mode:

```bash
python3 scripts/validate-analytics-docs.py --product PRODUCT TRACKING_PLAN
```

## Step 3: Report Results

- Exit `0`: say validation passed and mention that `logs/<product>/conflicts-log.md` was updated.
- Exit `1`: show the terminal output, explain the meaningful errors, and mention the log file has the full record.
- Exit `2`: show the error message and suggest checking the relevant product docs or the tracking-plan template.

## Step 4: Handle Warnings

If there are new warnings not already in Known Warnings:

1. List each warning with a number.
2. Ask: "Want to add any of these to Known Warnings? (numbers, 'all', or 'none')"
3. Wait for explicit user approval. Never auto-suppress warnings.
4. For approved warnings, append entries to `## Known Warnings` in `logs/<product>/conflicts-log.md`:

```text
- [RULE_NUMBER] EXACT_WARNING_MESSAGE
  Reason: USER_REASON | Approved: YYYY-MM-DD
```

The first line must match the script's warning text exactly.

## Step 5: Offer Next Steps

If there were errors, ask whether the user wants fixes in the relevant product docs or tracking plan. After fixing, run the validator again and repeat until it passes. If all clear, say the product analytics docs or tracking plan are valid.
