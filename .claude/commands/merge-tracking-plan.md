Merge a reviewed tracking plan into the product's source-of-truth docs.

Gates and policy: see `AGENTS.md`.

Syntax:

```text
/merge-tracking-plan [--product PRODUCT] [feature-or-plan]
```

Resolve the product as `AGENTS.md` describes: use the only product when there is one, ask when there are several.

---

## Step 1: Identify the Tracking Plan

- If the user specified a feature name or plan path, resolve it under `tracking-plans/<product>/`.
- Otherwise check `tracking-plans/<product>/INDEX.md` for `Reviewed` plans. If there is exactly one, use it and say which. If there are several, list them and ask which one to merge.
- If the chosen plan is still `Draft`, ask once: "This plan isn't marked reviewed. Have you reviewed it? If yes, I'll mark it and continue." Mark it `Reviewed` only on a yes, and record the change in the four places `AGENTS.md` lists.
- If no plan is ready, tell the user and stop.
- Read the tracking plan file before editing anything.
- If earlier Workflow steps are unchecked, ask before continuing, as `AGENTS.md` describes. A plan whose report-back was never absorbed may not match the code.
- If `**Code fixes requested:**` in the plan's Report-Back lists any fix still `open`, ask once: "These code fixes are still open: [list]. Merge anyway?" Stop on a no.

## Step 2: Run Required Gates

Before editing any file, follow the merge gates in `AGENTS.md`.

Tracking-plan validation:

```bash
python3 scripts/validate-analytics-docs.py --product PRODUCT TRACKING_PLAN
```

Removal-safety validation, only when the plan removes Standard Objects:

```bash
python3 scripts/validate-analytics-docs.py --product PRODUCT --check-removal-safety TRACKING_PLAN
```

If tracking-plan validation exits with errors, report the output and stop without editing files. Warnings do not block the merge, but include them in the final summary.

For removal-safety output:

- Exit `0`: removals are safe; continue.
- Non-zero exit with stdout lines in the form `<object> blocks: <event_name>`: stop without editing files, then report each object and blocking catalog event.
- Non-zero exit with empty stdout: stop without editing files, then report stderr.

## Step 3: Apply the Reviewed Plan

- Read the product source-of-truth docs listed in `AGENTS.md`.
- Treat structured tracking-plan sections as authoritative for that plan's events and properties.
- If `## Catalog Updates` conflicts with detailed tracking-plan sections, stop and ask which source is correct.
- Apply changes in this order:
  1. Standard Object additions and removals.
  2. Event renames.
  3. Removed Events.
  4. New Events Summary plus matching Event Specifications.
  5. Existing Event Updates.
  6. Property Details and person properties.
  7. Schema result-pattern updates.
  8. A new group type's rule in the schema frontmatter.
- Use `AGENTS.md` Merge Mechanics for the row-level handling in each step. It says what "Used In" holds for a property that no event carries.
- Keep Property Dictionary `Used In` references synchronized with added, renamed, removed, and updated events.

## Step 4: Archive and Validate

- Tick the plan's `## Catalog Updates` checkboxes and "Merged to catalog" in its Workflow checklist, set its status to `Merged`, and add the Status History row.
- Move the plan to `tracking-plans/<product>/archived/`.
- Update `tracking-plans/<product>/INDEX.md`: set status to `Merged` and point the Tracking Plan link at `./archived/<plan-file>.md`.
- Run product catalog validation:

```bash
python3 scripts/validate-analytics-docs.py --product PRODUCT
```

If post-merge validation fails, report the validator output, say that the pre-merge checks did not catch the issue, and offer to fix the product docs. Do not roll back earlier edits unless the user explicitly asks.

## Step 5: Report

Summarize events added, updated, renamed, removed, or skipped; properties changed; Standard Objects changed; schema updates; archived tracking-plan path; warnings; and final validation result. List any events merged as `Not Started` or `Dev` with the reason, and say that their Status moves forward in the catalog when the user confirms the event was implemented, released, or fixed. If any merged event is `Live`, mention that `/check-live-events` can now compare the catalog with production data.
